"""One check per row of the answer table, plus the decision order under it. Fake sessions only."""
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import PRO, ProTestCase

CLOSED = "%s is closed. Your final message is not sent. Something to add: pros reply %s again"
A_SID = "aaaaaaaa-1111-4111-8111-111111111111"
B_SID = "bbbbbbbb-2222-4222-8222-222222222222"


class ReplyContract(ProTestCase):
    def task_row(self, task, to="alpha"):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["to"] == to]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def injected(self, task, to="alpha"):
        self.wait_until(lambda: self.task_row(task, to)["state"] == "injected", 20, task + " delivered")

    def user(self, sid, *args, input=None):
        env = dict(self.env, CLAUDE_CODE_SESSION_ID=sid)
        env.pop("PRO_SELF", None)
        return subprocess.run([sys.executable, PRO, *args], capture_output=True, text=True, env=env,
                              cwd=self.proj, input=input, timeout=30)

    def hook(self, sid):
        payload = json.dumps({"session_id": sid, "prompt": "hi", "cwd": self.proj, "hook_event_name": "UserPromptSubmit"})
        return self.user(sid, "hook", "userpromptsubmit", input=payload)

    def test_row1_final_message_is_the_answer_when_the_turn_ends_with_no_reply(self):
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL the-final-answer", "--task", "t-r1")
        waited = self.pro("wait", "t-r1", "--timeout", "25")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("the-final-answer", waited.stdout)
        self.assertEqual(self.task_row("t-r1")["state"], "answered", self.task_row("t-r1"))

    def test_row2_both_reply_commands_close_the_task_and_say_so(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 12\nNOREPLY", "--task", "t-r2a")
        self.injected("t-r2a")
        one = self.pro("reply", "t-r2a", "answer-from-reply", as_pro="alpha")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.assertIn(CLOSED % ("t-r2a", "t-r2a"), one.stdout)
        waited = self.pro("wait", "t-r2a", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("answer-from-reply", waited.stdout)
        self.assertEqual(self.task_row("t-r2a")["state"], "answered", self.task_row("t-r2a"))

        self.ok("send", "alpha", "SLEEP 12\nNOREPLY", "--task", "t-r2b")
        self.injected("t-r2b")
        two = self.pro("send", "user", "answer-from-send", "--kind", "reply", "--task", "t-r2b", as_pro="alpha")
        self.assertEqual(two.returncode, 0, two.stdout + two.stderr)
        self.assertIn(CLOSED % ("t-r2b", "t-r2b"), two.stdout)
        waited = self.pro("wait", "t-r2b", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("answer-from-send", waited.stdout)
        self.assertEqual(self.task_row("t-r2b")["state"], "answered", self.task_row("t-r2b"))

    def test_row3_a_further_reply_is_an_addition_in_the_same_window(self):
        self.summon("alpha")
        sent = self.user(A_SID, "send", "alpha", "SLEEP 10\nNOREPLY", "--task", "t-r3")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.injected("t-r3")
        first = self.pro("reply", "t-r3", "FIRST-ANSWER", as_pro="alpha")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = self.pro("reply", "t-r3", "MORE-DETAIL", as_pro="alpha")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        additions = [m for m in self.msgs() if m["task"] == "t-r3" and "MORE-DETAIL" in (m.get("body") or "")]
        self.assertEqual(len(additions), 1, additions)
        self.assertEqual(additions[0]["kind"], "note", additions[0])
        self.assertEqual(additions[0].get("origin_session"), A_SID, additions[0])
        shown_b = self.hook(B_SID)
        self.assertNotIn("MORE-DETAIL", shown_b.stdout, shown_b.stdout)
        shown_a = self.hook(A_SID)
        self.assertIn("FIRST-ANSWER", shown_a.stdout, shown_a.stdout)
        self.assertIn("MORE-DETAIL", shown_a.stdout, shown_a.stdout)
        self.assertIn("addition to t-r3", shown_a.stdout)
        self.assertIn("No answer is expected.", shown_a.stdout)
        waited = self.pro("wait", "t-r3", "--timeout", "5")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("FIRST-ANSWER", waited.stdout)
        self.assertIn("MORE-DETAIL", waited.stdout)
        self.assertLess(waited.stdout.find("FIRST-ANSWER"), waited.stdout.find("MORE-DETAIL"))
        answer = [m for m in self.msgs() if m["task"] == "t-r3" and m["kind"] == "reply"][0]
        read = self.pro("read", answer["id"])
        self.assertEqual(read.returncode, 0, read.stdout + read.stderr)
        self.assertIn("FIRST-ANSWER", read.stdout)
        self.assertIn("MORE-DETAIL", read.stdout)
        self.assertLess(read.stdout.find("FIRST-ANSWER"), read.stdout.find("MORE-DETAIL"))
        before = len(self.msgs())
        time.sleep(2)
        back = [m for m in self.msgs()[before:] if m["from"] == "user" and m["to"] == "alpha"]
        self.assertFalse(back, back)

    def test_row4_a_note_while_open_is_progress_and_wait_keeps_waiting(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY\nFINAL the-real-answer", "--task", "t-r4", "--deadline", "25")
        self.injected("t-r4")
        deadline = self.task_row("t-r4")["deadline"]
        note = self.pro("send", "user", "PROGRESS half done", "--kind", "note", "--task", "t-r4", as_pro="alpha")
        self.assertEqual(note.returncode, 0, note.stdout + note.stderr)
        self.assertEqual(self.task_row("t-r4")["state"], "injected", self.task_row("t-r4"))
        self.assertEqual(self.task_row("t-r4")["deadline"], deadline, self.task_row("t-r4"))
        early = self.pro("wait", "t-r4", "--timeout", "3")
        self.assertEqual(early.returncode, 3, early.stdout + early.stderr)
        self.assertIn("PROGRESS half done", early.stderr)
        self.assertNotIn("PROGRESS half done", early.stdout)
        waited = self.pro("wait", "t-r4", "--timeout", "20")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("the-real-answer", waited.stdout)
        self.assertNotIn("PROGRESS half done", waited.stdout)
        self.assertEqual(self.task_row("t-r4")["state"], "answered", self.task_row("t-r4"))

    def test_row5_the_turn_end_after_a_reply_sends_nothing(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 6\nNOREPLY\nFINAL words-after-the-reply", "--task", "t-r5")
        self.injected("t-r5")
        sent = self.pro("reply", "t-r5", "the-kept-answer", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        waited = self.pro("wait", "t-r5", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("the-kept-answer", waited.stdout)
        time.sleep(8)
        leaked = [m for m in self.msgs() if m["from"] == "alpha" and "words-after-the-reply" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)
        self.assertIn("words-after-the-reply", open(self.transcript("alpha")).read())

    def test_row6_death_before_a_reply_retries_once_then_fails(self):
        self.summon("alpha")
        waited = self.pro("ask", "alpha", "SLEEP 1\nCRASH", "--task", "t-r6", "--wait", "40")
        self.assertNotEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("attempt 2 of 2 failed", waited.stdout + waited.stderr)
        rows = [m for m in self.msgs() if m["task"] == "t-r6" and m["kind"] == "task"]
        self.assertGreaterEqual(len(rows), 2, rows)
        self.assertTrue(all(m["state"] == "failed" for m in rows), rows)

    def test_a_reply_answers_the_oldest_delivered_question_and_never_a_queued_one(self):
        self.summon("alpha")
        self.summon("beta")
        self.summon("gamma")
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY", "--task", "t-same", as_pro="beta")
        self.injected("t-same")
        self.ok("send", "alpha", "NOREPLY\nFINAL for-gamma", "--task", "t-same", as_pro="gamma")
        queued = [m for m in self.msgs() if m["task"] == "t-same" and m["from"] == "gamma"][0]
        self.assertEqual(queued["state"], "queued", queued)
        sent = self.pro("reply", "t-same", "ANSWER-OLDEST", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        beta_q = [m for m in self.msgs() if m["task"] == "t-same" and m["from"] == "beta" and m["kind"] == "task"][0]
        gamma_q = [m for m in self.msgs() if m["task"] == "t-same" and m["from"] == "gamma" and m["kind"] == "task"][0]
        self.assertEqual(beta_q["state"], "answered", beta_q)
        self.assertEqual(gamma_q["state"], "queued", gamma_q)
        replies = [m for m in self.msgs() if m["task"] == "t-same" and m["kind"] == "reply"]
        self.assertEqual(len(replies), 1, replies)
        self.assertEqual(replies[0]["to"], "beta", replies[0])
        self.assertIn("ANSWER-OLDEST", replies[0]["body"])

    def transcript(self, name):
        hits = [x for x in self.sessions_alive() if x.startswith("pro-" + name)]
        self.assertTrue(hits, self.sessions_alive())
        sid = open(os.path.join(self.fakedir, hits[0] + ".sid")).read().strip()
        path = os.path.join(self.fakehome, ".claude", "projects", "-fake-" + hits[0], sid + ".jsonl")
        self.assertTrue(os.path.exists(path), path)
        return path


if __name__ == "__main__":
    unittest.main()
