"""Candidate 4: a late answer from a person, the task id when ask cannot start, one asker with two questions."""
import os
import subprocess
import time
import unittest

from helpers import ProTestCase


class LatePersonAnswer(ProTestCase):
    def question(self, task):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["to"] == "user"]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def notes(self, task):
        return [m["body"] for m in self.msgs() if m["task"] == task and m["kind"] == "note"]

    def ask_person(self, task, show):
        self.config({"queue_max_age_s": 3, "deliver_deadline_s": 2})
        self.summon("alpha")
        asked = self.pro("send", "user", "Blue or red?", "--task", task, as_pro="alpha")
        self.assertEqual(asked.returncode, 0, asked.stdout + asked.stderr)
        if show:
            shown = self.pro("hook", "userpromptsubmit", input="{}")
            self.assertEqual(shown.returncode, 0, shown.stdout + shown.stderr)
            self.assertIn("Blue or red?", shown.stdout)
        time.sleep(4)
        self.ok("pump")

    def answer_and_wait(self, task):
        sent = self.pro("reply", task, "BLUE")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        replies = [m for m in self.msgs() if m["task"] == task and m["kind"] == "reply" and m["to"] == "alpha"]
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("BLUE", replies[0]["body"])
        waited = self.pro("wait", task, "--timeout", "5", as_pro="alpha")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("BLUE", waited.stdout)

    def test_a_shown_question_still_takes_the_answer_after_the_queue_age(self):
        self.ask_person("t-shown", True)
        row = self.question("t-shown")
        self.assertEqual(row["state"], "queued", row)
        self.assertFalse([n for n in self.notes("t-shown") if n.startswith("dropped:")], self.notes("t-shown"))
        self.assertFalse([n for n in self.notes("t-shown") if "not delivered yet" in n], self.notes("t-shown"))
        self.answer_and_wait("t-shown")

    def test_an_unseen_question_still_takes_the_answer_after_the_queue_age(self):
        self.ask_person("t-unseen", False)
        self.answer_and_wait("t-unseen")


class AskNamesTheTask(ProTestCase):
    def test_a_failed_start_prints_the_task_id_to_wait_for(self):
        self.ok("enable", "alpha")
        r = self.pro("ask", "alpha", "ECHO hi", "--task", "t-start", "--wait", "5", env={"FAKE_FIRSTRUN": "1"})
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, out)
        self.assertIn("kept queued", out)
        self.assertIn("pros wait t-start", out)
        self.assertNotIn("pros wait m-", out)


class OneAskerTwoQuestions(ProTestCase):
    def task(self, task, body):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and body in m["body"]]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def test_a_crash_does_not_mark_the_second_question_answered(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 3\nNOREPLY\nfirst question", "--task", "t-pair")
        self.wait_until(lambda: self.task("t-pair", "first question")["state"] == "injected", 20, "first delivered")
        self.ok("send", "alpha", "NOREPLY\nsecond question", "--task", "t-pair")
        self.assertEqual(self.task("t-pair", "second question")["state"], "queued", self.task("t-pair", "second question"))
        answered = self.pro("reply", "t-pair", "FIRST-DONE", as_pro="alpha")
        self.assertEqual(answered.returncode, 0, answered.stdout + answered.stderr)
        self.wait_until(lambda: self.pro("pump").returncode == 0 and self.task("t-pair", "second question")["state"] == "injected",
                        20, "second delivered")
        session = [s for s in self.sessions_alive() if s.startswith("pro-alpha")][0]
        subprocess.run(["tmux", "-L", self.sock, "kill-session", "-t", "=" + session], check=False)
        self.summon("alpha")
        self.pro("pump")
        second = self.task("t-pair", "second question")
        replies = [m for m in self.msgs() if m["task"] == "t-pair" and m["kind"] == "reply" and "SECOND" in m.get("body", "")]
        self.assertFalse(second["state"] == "answered" and not replies, second)
        self.assertNotEqual(second["state"], "answered", second)


if __name__ == "__main__":
    unittest.main()
