"""Round 5: a person answers, a hand-read queued task, one answer for add-ons, lost Stop, peers, failover."""
import os
import time
import unittest

from helpers import ProTestCase


class Round5(ProTestCase):
    def task_from(self, task, frm, to="alpha"):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["from"] == frm and m["to"] == to]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def test_a_person_answers_a_professionals_question_with_pros_reply(self):
        self.summon("alpha")
        asked = self.pro("send", "user", "Blue or red?", "--task", "t-q", as_pro="alpha")
        self.assertEqual(asked.returncode, 0, asked.stdout + asked.stderr)
        mid = [m for m in self.msgs() if m["to"] == "user" and m["task"] == "t-q"][0]["id"]
        self.pro("read", mid)
        sent = self.pro("reply", "t-q", "BLUE")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        replies = [m for m in self.msgs() if m["task"] == "t-q" and m["kind"] == "reply" and m["to"] == "alpha"]
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("BLUE", replies[0]["body"])

    def test_a_hand_read_queued_task_can_be_answered(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 10\nNOREPLY\nFINAL one", "--task", "t-1")
        self.wait_until(lambda: self.task_from("t-1", "user")["state"] == "injected", 20, "t-1 delivered")
        self.ok("send", "alpha", "NOREPLY\nFINAL silent", "--task", "t-2")
        queued = self.task_from("t-2", "user")
        self.assertEqual(queued["state"], "queued", queued)
        self.pro("inbox", as_pro="alpha")
        self.pro("read", queued["id"], as_pro="alpha")
        sent = self.pro("reply", "t-2", "ANSWER TWO", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertEqual(self.task_from("t-2", "user")["state"], "answered", self.task_from("t-2", "user"))
        replies = [m for m in self.msgs() if m["task"] == "t-2" and m["kind"] == "reply"]
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("ANSWER TWO", replies[0]["body"])

    def test_named_send_to_an_unread_queued_question_stays_refused(self):
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "SLEEP 20\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_from("t-busy", "user")["state"] == "injected", 20, "t-busy delivered")
        self.ok("send", "alpha", "QUEUED-QUESTION", "--task", "t-queued", as_pro="beta")
        self.assertEqual(self.task_from("t-queued", "beta")["state"], "queued", self.task_from("t-queued", "beta"))
        sent = self.pro("send", "beta", "TOO-EARLY", "--kind", "reply", "--task", "t-queued", as_pro="alpha")
        out = sent.stdout + sent.stderr
        self.assertNotEqual(sent.returncode, 0, out)
        self.assertIn("not delivered yet", out)
        self.assertEqual(self.task_from("t-queued", "beta")["state"], "queued", self.task_from("t-queued", "beta"))

    def test_one_reply_closes_every_delivered_add_on_of_the_same_asker(self):
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nthe work", "--task", "t-two")
        self.wait_until(lambda: self.task_from("t-two", "user")["state"] == "injected", 20, "first delivered")
        self.ok("send", "alpha", "SLEEP 4\nNOREPLY\nFINAL Done, I sent the answer.", "--task", "t-two")
        self.wait_until(lambda: len([m for m in self.msgs() if m["task"] == "t-two" and m["kind"] == "task"
                                     and m["state"] == "injected"]) == 2, 20, "add-on delivered")
        sent = self.pro("reply", "t-two", "THE FULL ANSWER to both", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        states = [m["state"] for m in self.msgs() if m["task"] == "t-two" and m["kind"] == "task"]
        self.assertEqual(states, ["answered", "answered"], states)
        waited = self.pro("wait", "t-two", "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("THE FULL ANSWER to both", waited.stdout)
        self.assertNotIn("Done, I sent the answer.", waited.stdout)
        self.assertNotIn("timeout", waited.stdout + waited.stderr)

    def test_a_mid_work_line_is_not_sent_as_the_answer(self):
        self.summon("alpha")
        self.ok("send", "alpha", "TEXTHOLD 12 I will now write the report.\nNOREPLY\nFINAL THE REAL REPORT", "--task", "t-w")
        self.wait_until(lambda: self.task_from("t-w", "user")["state"] == "injected", 20, "t-w delivered")
        early = self.pro("wait", "t-w", "--timeout", "4")
        self.assertNotIn("I will now write the report.", early.stdout)
        waited = self.pro("wait", "t-w", "--timeout", "25")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("THE REAL REPORT", waited.stdout)
        self.assertNotIn("I will now write the report.", waited.stdout)

    def test_thinking_end_turn_waits_for_the_text(self):
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.summon("alpha")
        self.ok("send", "alpha", "THINKEND 12 THE REAL REPORT\nNOREPLY\nFINAL THE REAL REPORT", "--task", "t-th")
        self.wait_until(lambda: self.task_from("t-th", "user")["state"] == "injected", 20, "t-th delivered")
        early = self.pro("wait", "t-th", "--timeout", "4")
        self.assertNotIn("THE REAL REPORT", early.stdout)
        self.assertEqual(self.task_from("t-th", "user")["state"], "injected", self.task_from("t-th", "user"))

    def test_no_stop_reason_without_agents_idle_sends_nothing(self):
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"
        self.env["FAKE_NO_STOP_REASON"] = "1"
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL lost-answer", "--task", "t-old", "--deadline", "6")
        self.wait_until(lambda: self.task_from("t-old", "user")["state"] == "injected", 20, "t-old delivered")
        time.sleep(10)
        self.pro("pump")
        replies = [m for m in self.msgs() if m["task"] == "t-old" and m["kind"] == "reply"]
        self.assertFalse(replies, replies)
        waited = self.pro("wait", "t-old", "--timeout", "8")
        self.assertNotEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("timeout", (waited.stdout + waited.stderr).lower())

    def test_question_two_does_not_get_the_answer_to_question_one(self):
        self.env["FAKE_LATE"] = "0.6"
        self.summon("alpha")
        self.ok("send", "alpha", "NOREPLY\nFINAL ANSWER TO ONE", "--task", "t-1")
        one = self.pro("wait", "t-1", "--timeout", "20")
        self.assertEqual(one.returncode, 0, one.stdout + one.stderr)
        self.assertIn("ANSWER TO ONE", one.stdout)
        time.sleep(3)
        two = self.pro("ask", "alpha", "SLEEP 3\nNOREPLY\nFINAL ANSWER TO TWO", "--task", "t-2", "--wait", "25")
        self.assertEqual(two.returncode, 0, two.stdout + two.stderr)
        self.assertIn("ANSWER TO TWO", two.stdout)
        self.assertNotIn("ANSWER TO ONE", two.stdout)

    def test_named_send_after_another_professional_answered_is_stored_not_delivered(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 25\nNOREPLY", "--task", "t-f", "--deadline", "4", "--fallback", "delta")
        self.wait_until(lambda: self.task_from("t-f", "user")["state"] == "injected", 20, "attempt 1 delivered")
        def delta_has():
            self.pro("pump")  # PRO_NO_AUTO: the deadline failover runs in the pump
            return [m for m in self.msgs() if m["to"] == "delta" and m["task"] == "t-f"
                    and m["kind"] == "task" and m["state"] == "injected"]

        self.wait_until(delta_has, 25, "delta has it")
        answered = self.pro("reply", "t-f", "DELTA", as_pro="delta")
        self.assertEqual(answered.returncode, 0, answered.stdout + answered.stderr)
        late = self.pro("send", "user", "ALPHAS LATE ANSWER", "--kind", "reply", "--task", "t-f", as_pro="alpha")
        out = late.stdout + late.stderr
        self.assertEqual(late.returncode, 0, out)
        self.assertIn("stored, not delivered", out)
        self.assertIn("already answered", out)
        self.assertNotIn("never asked", out)
        delivered = [m for m in self.msgs() if m["task"] == "t-f" and m["kind"] == "reply" and m["from"] == "alpha"
                     and not m.get("suppressed")]
        self.assertFalse(delivered, delivered)
        kept = [m for m in self.msgs() if m["task"] == "t-f" and "ALPHAS LATE ANSWER" in (m.get("body") or "")]
        self.assertEqual(len(kept), 1, kept)


class PeerAddition(unittest.TestCase):
    def setUp(self):
        import test_peers
        self.t = test_peers.Peers("test_list_summon_and_local_name_wins")
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.a, self.b = self.t.a, self.t.b

    def test_the_addition_mark_crosses_to_the_other_machine(self):
        sent = self.a.ok("send", "tester", "SLEEP 6\nNOREPLY")
        task = self.a.task_of(sent.stdout)
        self.b.wait_until(lambda: [m for m in self.b.msgs() if m["kind"] == "task" and m["state"] == "injected"], 40, "there")
        self.b.pro("reply", task, "THE ANSWER", as_pro="tester")
        self.b.pro("reply", task, "PS: a small addition", as_pro="tester")
        time.sleep(2)
        waited = self.a.pro("wait", task, "--timeout", "8")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("THE ANSWER", waited.stdout)
        self.assertIn("PS: a small addition", waited.stdout)
        self.assertLess(waited.stdout.find("THE ANSWER"), waited.stdout.find("PS: a small addition"))
        adds = [m for m in self.a.msgs() if m.get("addition")]
        self.assertTrue(adds, self.a.msgs())


if __name__ == "__main__":
    unittest.main()
