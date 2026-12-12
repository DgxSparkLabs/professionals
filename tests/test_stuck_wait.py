"""Stuck waits: every task ends for its caller as done / failed / timeout / dropped, with a reason (docs/stuck_wait_map.md)."""
import glob
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import ProTestCase, HERE

FAKE_PI = os.path.join(HERE, "fake_pi.py")


class StuckCase(ProTestCase):
    def session_of(self, name):
        for p in glob.glob(os.path.join(self.home, "run", "sessions", "*.json")):
            with open(p) as f:
                rec = json.load(f)
            if rec.get("name") == name:
                return rec["session"]
        self.fail("no session for " + name)

    def kill(self, session):
        subprocess.run(["tmux", "-L", self.sock, "kill-session", "-t", "=" + session], capture_output=True)

    def task_msg(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "task"]

    def notes(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "note" and not m.get("progress")]

    def busy_then_queued(self, name="alpha"):
        """One long task in flight, one more queued behind it."""
        self.summon(name)
        self.ok("send", name, "SLEEP 30\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", name, "ECHO second", "--task", "t-queued")
        self.assertEqual(self.task_msg("t-queued")[0]["state"], "queued")


class PiTurnError(StuckCase):
    def setUp(self):
        super().setUp()
        self.config({"harnesses": {"pi": {"bin": "%s %s" % (sys.executable, FAKE_PI), "path_add": []}}})
        d = self.make_folder("err", agents="# err\nAnswer briefly.\n")
        self.ok("add", d, "--harness", "pi")
        self.summon("err")

    def test_error_turn_fails_the_wait_at_once_with_the_error_text(self):
        t0 = time.time()
        r = self.pro("ask", "err", "ERROR resource_exhausted: quota", "--wait", "60", "--task", "t-e")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertLess(time.time() - t0, 30)  # not held to the 600 s deadline
        self.assertIn("resource_exhausted: quota", r.stdout)
        self.assertIn("final: failed", r.stderr)
        t = self.task_msg("t-e")[0]
        self.assertEqual(t["state"], "failed")
        self.assertIn("resource_exhausted", t["fail_reason"])
        self.assertEqual(self.notes("t-e")[-1].get("outcome"), "failed")

    def test_error_turn_goes_to_the_fallback(self):
        self.summon("alpha")
        r = self.pro("ask", "err", "ERROR boom\nECHO from-fallback", "--fallback", "alpha", "--wait", "60", "--task", "t-f")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("final: done", r.stderr)
        runs = self.task_msg("t-f")
        self.assertEqual([m["to"] for m in runs], ["err", "alpha"])
        self.assertEqual(runs[0]["state"], "failed")
        self.assertIn("boom", runs[0]["fail_reason"])


    def test_denied_call_is_not_a_final_state(self):
        """Review 48f29f8: a denial note under the running task ended the wait (exit 5, final: failed) while the task went on."""
        guarded = os.path.join(self.fakehome, ".ssh", "id_ed25519")  # a path the pros guard always denies (as in test_v070)
        r = self.pro("ask", "err", "READ %s\nSLEEP 3\nECHO after-denial" % guarded, "--wait", "40", "--task", "t-den")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("after-denial", r.stdout)
        self.assertIn("final: done", r.stderr)


class DeadSession(StuckCase):
    def test_death_without_rerun_is_not_final_and_ends_with_one_final_note(self):
        """Review 48f29f8: the died note said failed while the task stayed open (resent on the next summon), and a second final
        note came at the deadline.  Now: the died note is progress; the deadline gives the one final note; no resend after it."""
        self.config({"failover": False})
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 30\nNOREPLY", "--task", "t-dead", "--deadline", "4")
        self.wait_until(lambda: self.task_msg("t-dead")[0]["state"] == "injected", 20, "injected")
        mid, s = self.task_msg("t-dead")[0]["id"], self.session_of("alpha")
        self.kill(s)
        self.ok("pump")
        self.assertEqual(self.task_msg("t-dead")[0]["state"], "injected")  # still open: a summon resends it
        self.assertEqual(self.notes("t-dead"), [])  # the died note is progress, not a final state
        self.assertTrue([m for m in self.msgs() if m["task"] == "t-dead" and m.get("progress") and "died" in m["body"]])
        time.sleep(5)
        self.ok("pump")
        self.summon("alpha")
        self.ok("pump")
        self.assertEqual(len([l for l in self.acts(s) if mid in l]), 1)  # delivered once, not resent after its final note
        self.assertEqual(self.task_msg("t-dead")[0]["state"], "failed")
        finals = self.notes("t-dead")
        self.assertEqual(len(finals), 1, [n["body"] for n in finals])
        self.assertEqual(finals[0].get("outcome"), "timeout")

    def test_queued_task_of_a_dead_session_is_dropped_with_a_note(self):
        self.config({"failover": False})
        self.busy_then_queued()
        self.kill(self.session_of("alpha"))
        self.ok("pump")
        q = self.task_msg("t-queued")[0]
        self.assertEqual(q["state"], "failed")
        n = self.notes("t-queued")
        self.assertTrue(n and n[-1]["body"].startswith("dropped:"), n)
        self.assertEqual(n[-1]["outcome"], "dropped")
        r = self.pro("wait", "t-queued", "--timeout", "5")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("final: dropped", r.stderr)

    def test_queued_task_of_a_dead_session_goes_to_the_fallback(self):
        self.summon("beta")
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 30\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", "alpha", "ECHO via-beta", "--task", "t-fb", "--fallback", "beta")
        self.kill(self.session_of("alpha"))
        r = self.pro("wait", "t-fb", "--timeout", "40")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("final: done", r.stderr)
        self.assertEqual([m["to"] for m in self.task_msg("t-fb")], ["alpha", "beta"])


class Restart(StuckCase):
    def orphan(self, task, deadline_past=False):
        """Move the queued task into a queue no live session reads (as a restart under another session name leaves it)."""
        m = self.task_msg(task)[0]
        old = self.session_of("alpha")
        for f in glob.glob(os.path.join(self.home, "run", "queue", old, "*-" + m["id"])):
            os.makedirs(os.path.join(self.home, "run", "queue", "pro-alpha-old"), exist_ok=True)
            os.rename(f, os.path.join(self.home, "run", "queue", "pro-alpha-old", os.path.basename(f)))
        p = os.path.join(self.home, "run", "msgs", m["id"] + ".json")
        m["session"] = "pro-alpha-old"
        if deadline_past:
            m["deadline"] = time.time() - 1
        with open(p, "w") as f:
            json.dump(m, f)

    def test_restart_delivers_a_task_from_an_orphaned_queue(self):
        self.busy_then_queued()
        self.orphan("t-queued")
        self.ok("stop", "alpha")
        self.summon("alpha")
        r = self.pro("wait", "t-queued", "--timeout", "40")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("second", r.stdout)

    def test_restart_delivers_an_orphaned_task_past_its_old_deadline(self):
        self.busy_then_queued()
        self.orphan("t-queued", deadline_past=True)
        self.ok("stop", "alpha")
        self.summon("alpha")
        r = self.pro("wait", "t-queued", "--timeout", "40")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("second", r.stdout)

    def test_restart_drops_an_orphaned_task_past_the_max_age(self):
        self.config({"queue_max_age_s": 3})
        self.busy_then_queued()
        self.orphan("t-queued")
        time.sleep(4)
        self.ok("stop", "alpha")
        self.summon("alpha")
        m = self.task_msg("t-queued")[0]
        self.assertEqual(m["state"], "failed", m)
        self.assertEqual(m["fail_reason"], "queued too long, never delivered")
        self.assertEqual(self.notes("t-queued")[-1]["outcome"], "dropped")


class DeadlineAndQueue(StuckCase):
    def test_deadline_flag_sets_the_task_deadline(self):
        self.summon("alpha")
        self.ok("send", "alpha", "ECHO hi", "--task", "t-d", "--deadline", "45")
        m = self.task_msg("t-d")[0]
        self.assertAlmostEqual(m["deadline"] - m["created"], 45, delta=2)
        self.assertEqual(m["deadline_s"], 45)
        r = self.pro("send", "alpha", "ECHO hi", "--deadline", "0")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_long_deadline_keeps_the_auto_reply(self):
        """Review 48f29f8: past deliver_deadline_s the final message was no longer the reply of a task with a longer --deadline."""
        self.config({"deliver_deadline_s": 3})
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 5\nFINAL late-but-in-time\nNOREPLY", "--task", "t-long", "--deadline", "60")
        r = self.pro("wait", "t-long", "--timeout", "30")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("late-but-in-time", r.stdout)

    def test_extended_deadline_does_not_end_the_wait_as_failed(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 30\nNOREPLY", "--task", "t-s", "--deadline", "2")
        time.sleep(3)
        self.ok("pump")
        self.assertTrue(self.task_msg("t-s")[0].get("extended"))  # still in its turn: the deadline moved
        r = self.pro("wait", "t-s", "--timeout", "2")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("final: open", r.stderr)
        self.assertIn("still open", r.stderr)

    def test_queued_task_past_a_short_deadline_stays_queued_and_is_delivered(self):
        """The deadline counts from delivery: a task waiting behind a long turn is not expired for waiting."""
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", "alpha", "ECHO late", "--task", "t-l", "--deadline", "2")
        time.sleep(3)  # past the old deadline, still behind the long turn
        self.ok("pump")
        m = self.task_msg("t-l")[0]
        self.assertEqual(m["state"], "queued", m)
        self.assertFalse(m.get("overdue"))
        progress = [n for n in self.msgs() if n["task"] == "t-l" and n["kind"] == "note" and n.get("progress")]
        self.assertTrue(progress and "not delivered yet" in progress[-1]["body"], progress)
        self.assertEqual([n for n in self.notes("t-l")], [])  # no final note: nothing was dropped
        r = self.pro("wait", "t-l", "--timeout", "40")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = self.task_msg("t-l")[0]
        self.assertGreater(m["deadline"], m["injected_at"])  # the clock started at delivery

    def test_queued_task_past_the_max_age_is_dropped_with_a_note(self):
        self.config({"queue_max_age_s": 3})
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 30\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", "alpha", "ECHO stale", "--task", "t-old", "--deadline", "1")
        time.sleep(5)
        self.ok("pump")
        m = self.task_msg("t-old")[0]
        self.assertEqual(m["state"], "failed", m)
        self.assertEqual(m["fail_reason"], "queued too long, never delivered")
        n = self.notes("t-old")
        self.assertEqual(n[-1]["outcome"], "dropped")
        self.assertIn("never delivered", n[-1]["body"])

    def test_queued_task_past_its_deadline_but_under_the_max_age_stays_queued(self):
        self.config({"queue_max_age_s": 600})
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", "alpha", "ECHO young", "--task", "t-y", "--deadline", "2")
        time.sleep(3)
        self.ok("pump")
        m = self.task_msg("t-y")[0]
        self.assertEqual(m["state"], "queued", m)
        progress = [x for x in self.msgs() if x["task"] == "t-y" and x["kind"] == "note" and x.get("progress")]
        self.assertTrue(progress and "not delivered yet" in progress[-1]["body"], progress)
        self.assertEqual(self.notes("t-y"), [])

    def test_full_queue_refuses_or_goes_to_the_fallback(self):
        self.config({"max_queue": 1})
        self.busy_then_queued()
        r = self.pro("send", "alpha", "ECHO third", "--task", "t-3")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("dropped: queue full", r.stderr)
        self.summon("beta")
        r = self.ok("send", "alpha", "ECHO third", "--task", "t-3", "--fallback", "beta")
        self.assertIn("to=beta", r.stdout)

    def test_no_queue_limit_by_default(self):
        self.busy_then_queued()
        self.ok("send", "alpha", "ECHO third", "--task", "t-3")

    def test_pending_wait_names_its_queue_place_and_final_state(self):
        self.busy_then_queued()
        self.ok("send", "alpha", "ECHO third", "--task", "t-3")
        r = self.pro("wait", "t-3", "--timeout", "1")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("1 queued ahead of it", r.stdout)
        self.assertIn("final: open", r.stderr)

    def test_answered_ask_says_done(self):
        self.summon("alpha")
        r = self.ok("ask", "alpha", "ECHO yes", "--wait", "30")
        self.assertIn("final: done", r.stderr)


if __name__ == "__main__":
    unittest.main()
