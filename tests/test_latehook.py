"""A recovered status is not the answer, and old turn words never close a newer question."""
import glob
import json
import os
import subprocess
import time
import unittest

from helpers import ProTestCase


class LateHook(ProTestCase):
    def session(self, name="alpha"):
        for p in glob.glob(os.path.join(self.home, "run", "sessions", "*.json")):
            with open(p) as f:
                rec = json.load(f)
            if rec.get("name") == name:
                return rec["session"]
        self.fail("no session for " + name)

    def hook_state(self, session):
        with open(os.path.join(self.home, "run", "state", session + ".json")) as f:
            return json.load(f)

    def pane(self, session):
        return subprocess.run(["tmux", "-L", self.sock, "capture-pane", "-p", "-t", "=%s:" % session],
                              capture_output=True, text=True).stdout

    def kinds(self, task):
        return [m["kind"] for m in self.msgs() if m["task"] == task and m["kind"] != "task"]

    def task(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "task"][0]

    def stop(self, session, text):
        payload = json.dumps({"stop_hook_active": False, "last_assistant_message": text,
                              "transcript_path": self.hook_state(session).get("transcript_path")})
        return self.pro("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": session})

    def kill_bg(self):
        for p in [p for p in os.listdir("/proc") if p.isdigit()]:
            try:
                c = open("/proc/%s/cmdline" % p).read()
                if "snapshot-bash-fake" in c and self.fakedir in c:
                    os.kill(int(p), 9)
            except OSError:
                pass

    def test_an_ordinary_stop_hook_answers_at_once(self):
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL ordinary-answer", "--task", "t-ord")
        waited = self.pro("wait", "t-ord", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("ordinary-answer", waited.stdout)
        self.assertEqual(self.kinds("t-ord"), ["reply"])

    def test_a_quick_answer_right_after_the_question_is_not_held_back(self):
        self.summon("alpha")
        t0 = time.time()
        self.ok("send", "alpha", "NOREPLY\nFINAL quick-answer", "--task", "t-quick")
        waited = self.pro("wait", "t-quick", "--timeout", "6")
        took = time.time() - t0
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("quick-answer", waited.stdout)
        self.assertLess(took, 3, "quick answer waited %.2fs" % took)

    def answer_after(self, first, second, task_a, task_b):
        self.env["FAKE_LATE_RECORD"] = "1"
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL %s" % first, "--task", task_a)
        one = self.pro("wait", task_a, "--timeout", "8")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.ok("send", "alpha", "NOREPLY\nFINAL %s" % second, "--task", task_b)
        two = self.pro("wait", task_b, "--timeout", "20")  # a held same-words answer is recovered after the pane has been quiet
        self.assertEqual(two.returncode, 0, two.stdout + two.stderr)
        self.assertIn(second, two.stdout)
        self.assertEqual(self.task(task_b)["state"], "answered", self.task(task_b))

    def test_a_new_answer_that_shares_the_first_line_is_sent_when_the_record_is_late(self):
        self.answer_after("Done.\nA", "Done.\nB", "t-da", "t-db")

    def test_the_same_words_again_are_sent_when_the_record_is_late(self):
        self.answer_after("Done.", "Done.", "t-same1", "t-same2")

    def test_a_first_line_with_quotes_is_sent(self):
        self.summon("alpha")
        words = 'Say "yes"\nand go'
        self.ok("send", "alpha", "NOREPLY\nFINAL %s" % words, "--task", "t-quote")
        waited = self.pro("wait", "t-quote", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn('Say "yes"', waited.stdout)

    def test_a_recovered_status_does_not_swallow_the_later_answer(self):
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "BG 25\nNOREPLY\nFINAL waiting-words", "--task", "t-bg", "--deadline", "40")
        self.wait_until(lambda: "STOPKILLED" in self.fake_log(s) and "esc to interrupt" not in self.pane(s),
                        20, "turn ended with the Stop hook killed")

        def recovered_status():
            self.pro("pump")
            return self.kinds("t-bg") == ["status"]

        self.wait_until(recovered_status, 50, "one status after the lost Stop hook")
        self.assertEqual(self.task("t-bg")["state"], "injected", self.task("t-bg"))
        self.stop(s, "waiting-words")
        self.assertEqual(self.kinds("t-bg"), ["status"], self.kinds("t-bg"))
        self.kill_bg()
        self.stop(s, "the real answer")
        self.assertEqual(self.kinds("t-bg"), ["status", "reply"], self.kinds("t-bg"))
        waited = self.pro("wait", "t-bg", "--timeout", "5")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("the real answer", waited.stdout)

    def test_old_turn_words_do_not_close_the_question_running_now(self):
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "NOREPLY\nFINAL OLD-TURN-WORDS", "--task", "t-old")
        self.wait_until(lambda: "STOPKILLED" in self.fake_log(s), 20, "first Stop hook killed")

        def first_answered():
            self.pro("pump")
            return self.task("t-old")["state"] == "answered"

        self.wait_until(first_answered, 50, "first answer recovered")
        self.ok("send", "alpha", "SLEEP 12\nNOREPLY\nFINAL NEW-TURN-WORDS", "--task", "t-new")
        self.wait_until(lambda: self.task("t-new")["state"] == "injected", 20, "new task delivered")
        self.stop(s, "OLD-TURN-WORDS\n[ran a command]")
        self.pro("pump")
        self.assertEqual(self.task("t-new")["state"], "injected", self.task("t-new"))
        leaked = [m for m in self.msgs() if m["task"] == "t-new" and m["kind"] == "reply"
                  and "OLD-TURN-WORDS" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)

    def replies(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "reply"]

    def test_recovery_does_not_give_question_two_the_answer_to_question_one(self):
        self.env["FAKE_LATE"] = "14"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL ANSWER-ONE", "--task", "t-one")
        one = self.pro("wait", "t-one", "--timeout", "25")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.ok("send", "alpha", "NOREPLY\nFINAL ANSWER-TWO", "--task", "t-two")
        self.wait_until(lambda: self.task("t-two")["state"] == "injected", 20, "question two handed over")
        end = time.time() + 10
        while time.time() < end:
            self.pro("pump")
            time.sleep(0.4)
        self.assertEqual(self.replies("t-two"), [], self.replies("t-two"))
        self.assertEqual(self.task("t-two")["state"], "injected", self.task("t-two"))
        two = self.pro("wait", "t-two", "--timeout", "20")
        self.assertEqual(two.returncode, 0, two.stdout + two.stderr)
        self.assertIn("ANSWER-TWO", two.stdout)
        self.assertNotIn("ANSWER-ONE", two.stdout)
        self.assertEqual(len(self.replies("t-two")), 1, self.replies("t-two"))

    def test_a_held_same_words_answer_arrives_once_when_the_record_is_late(self):
        self.env["FAKE_RECORD_DELAY"] = "1"
        self.env["FAKE_PANE_WORKING"] = "1"  # this case holds the answer while the pane still shows working
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL Done.", "--task", "t-hold1")
        one = self.pro("wait", "t-hold1", "--timeout", "8")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.ok("send", "alpha", "NOREPLY\nFINAL Done.", "--task", "t-hold2")

        def handed():
            self.pro("pump")  # PRO_NO_AUTO: the first turn may still be finishing its delayed record
            return self.task("t-hold2")["state"] == "injected"

        self.wait_until(handed, 20, "second question handed over")
        time.sleep(2)
        self.pro("pump")
        self.assertEqual(self.replies("t-hold2"), [], "held answer must wait for the late record")

        def recovered():
            self.pro("pump")
            return len(self.replies("t-hold2")) == 1

        self.wait_until(recovered, 25, "held answer recovered once")
        self.assertEqual(len(self.replies("t-hold2")), 1, self.replies("t-hold2"))
        self.assertIn("Done.", self.replies("t-hold2")[0]["body"])
        self.assertEqual(self.task("t-hold2")["state"], "answered", self.task("t-hold2"))

    def test_a_note_after_a_recovered_turn_still_delivers_the_queued_task(self):
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "NOREPLY\nFINAL recovered-words", "--task", "t-rec")
        self.wait_until(lambda: "STOPKILLED" in self.fake_log(s), 20, "Stop hook killed")

        def recovered():
            self.pro("pump")
            return self.task("t-rec")["state"] == "answered"

        self.wait_until(recovered, 50, "turn recovered")
        open(os.path.join(self.fakedir, "stop-ok"), "w").close()
        self.ok("send", "alpha", "SLEEP 4\nNOREPLY\nFINAL note-done", "--kind", "note")
        self.wait_until(lambda: "esc to interrupt" in self.pane(s), 20, "note turn started")
        self.ok("send", "alpha", "NOREPLY\nFINAL queued-after-note", "--task", "t-queued")
        self.wait_until(lambda: self.task("t-queued")["state"] == "queued", 10, "task queued behind the note")
        self.wait_until(lambda: self.task("t-queued")["state"] in ("injected", "answered"), 20,
                        "queued task delivered at the end of the note turn")
        waited = self.pro("wait", "t-queued", "--timeout", "10")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("queued-after-note", waited.stdout)


if __name__ == "__main__":
    unittest.main()
