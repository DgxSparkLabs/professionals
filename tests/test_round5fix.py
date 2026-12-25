"""Round 5 repairs: waiting is not a timeout, a shown question stays open, two askers after a crash."""
import json
import os
import subprocess
import time
import unittest

from helpers import ProTestCase


class Round5Fix(ProTestCase):
    def kill_bg(self):
        for p in [p for p in os.listdir("/proc") if p.isdigit()]:
            try:
                if "snapshot-bash-fake" in open("/proc/%s/cmdline" % p).read() and self.fakedir in open("/proc/%s/cmdline" % p).read():
                    os.kill(int(p), 9)
            except OSError:
                pass

    def task(self, task, frm, to="alpha"):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["from"] == frm and m["to"] == to]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def test_a_waiting_professional_does_not_time_out_at_the_prompt(self):
        self.config({"default_mode": "dontAsk", "deliver_deadline_s": 3})
        self.summon("alpha")
        self.addCleanup(self.kill_bg)
        self.ok("send", "alpha", "BG 30\nNOREPLY\nFINAL Waiting for the test run.", "--task", "t-wait")
        self.wait_until(lambda: json.loads(self.ok("team", "--json").stdout)[0]["activity"] == "waiting", 20, "waiting")
        time.sleep(3.5)
        self.ok("pump")
        row = self.task("t-wait", "user")
        self.assertEqual(row["state"], "injected", row)
        self.assertFalse(row.get("overdue"), row)
        notes = [m["body"] for m in self.msgs() if m["task"] == "t-wait" and m["kind"] == "note"]
        self.assertFalse([n for n in notes if n.startswith("timeout:")], notes)
        waited = self.pro("wait", "t-wait", "--timeout", "2")
        self.assertNotIn("timeout", (waited.stdout + waited.stderr).lower(), waited.stdout + waited.stderr)

    def test_a_hook_shown_question_stays_open_until_the_person_answers(self):
        self.summon("alpha")
        asked = self.pro("send", "user", "Blue or red?", "--task", "t-hookq", as_pro="alpha")
        self.assertEqual(asked.returncode, 0, asked.stdout + asked.stderr)
        shown = self.pro("hook", "userpromptsubmit", input="{}")
        self.assertEqual(shown.returncode, 0, shown.stdout + shown.stderr)
        self.assertIn("Blue or red?", shown.stdout)
        row = self.task("t-hookq", "alpha", to="user")
        self.assertNotEqual(row["state"], "answered", row)
        sent = self.pro("reply", "t-hookq", "BLUE")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertNotIn("No answer is expected", sent.stdout + sent.stderr)
        replies = [m for m in self.msgs() if m["task"] == "t-hookq" and m["kind"] == "reply" and m["to"] == "alpha"]
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("BLUE", replies[0]["body"])
        self.assertFalse([m for m in self.msgs() if m["task"] == "t-hookq" and m.get("addition")], self.msgs())
        waited = self.pro("wait", "t-hookq", "--timeout", "5", as_pro="alpha")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("BLUE", waited.stdout)

    def test_after_a_crash_the_other_asker_is_not_marked_answered(self):
        self.summon("alpha")
        self.summon("beta")
        self.summon("gamma")
        self.ok("send", "alpha", "SLEEP 1\nNOREPLY", "--task", "t-two", as_pro="beta")
        self.wait_until(lambda: self.task("t-two", "beta")["state"] == "injected", 20, "beta delivered")
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY", "--task", "t-two", as_pro="gamma")
        self.wait_until(lambda: self.task("t-two", "gamma")["state"] == "injected", 20, "gamma delivered")
        answered = self.pro("send", "gamma", "FOR-GAMMA", "--kind", "reply", "--task", "t-two", as_pro="alpha")
        self.assertEqual(answered.returncode, 0, answered.stdout + answered.stderr)
        self.assertEqual(self.task("t-two", "gamma")["state"], "answered", self.task("t-two", "gamma"))
        self.assertEqual(self.task("t-two", "beta")["state"], "injected", self.task("t-two", "beta"))
        session = [s for s in self.sessions_alive() if s.startswith("pro-alpha")][0]
        subprocess.run(["tmux", "-L", self.sock, "kill-session", "-t", "=" + session], check=False)  # crash, not stop
        self.summon("alpha")
        self.pro("pump")
        beta = self.task("t-two", "beta")
        replies = [m for m in self.msgs() if m["task"] == "t-two" and m["kind"] == "reply" and m["to"] == "beta"]
        self.assertFalse(beta["state"] == "answered" and not replies, beta)
        self.assertNotEqual(beta["state"], "answered", beta)
        self.assertIn(beta["state"], ("queued", "injected", "failed"), beta)
        if beta["state"] == "failed":
            notes = [m for m in self.msgs() if m["task"] == "t-two" and m["to"] == "beta" and m["kind"] == "note"]
            self.assertTrue(notes, self.msgs())
