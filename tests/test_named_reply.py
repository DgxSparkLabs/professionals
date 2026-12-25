"""A named reply stays with the asker it was written to. Fake sessions only."""
import time
import unittest

from helpers import ProTestCase


class NamedReply(ProTestCase):
    def task_from(self, task, frm):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["from"] == frm]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def wait_injected(self, task, frm):
        self.wait_until(lambda: self.task_from(task, frm)["state"] == "injected", 25, task + " from " + frm)

    def deliver_two(self, task):
        self.summon("alpha")
        self.summon("beta")
        self.summon("gamma")
        self.ok("send", "alpha", "SLEEP 2\nNOREPLY", "--task", task, as_pro="beta")
        self.wait_injected(task, "beta")
        self.ok("send", "alpha", "SLEEP 12\nNOREPLY", "--task", task, as_pro="gamma")
        self.wait_injected(task, "gamma")

    def replies_to(self, task, to):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "reply" and m["to"] == to]

    def additions_to(self, task, to):
        return [m for m in self.msgs() if m["task"] == task and m.get("addition") and m["to"] == to]

    def test_named_send_answers_that_askers_oldest_open_question(self):
        self.deliver_two("t-named1")
        sent = self.pro("send", "gamma", "FOR-GAMMA", "--kind", "reply", "--task", "t-named1", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertEqual(self.task_from("t-named1", "gamma")["state"], "answered", self.task_from("t-named1", "gamma"))
        self.assertEqual(self.task_from("t-named1", "beta")["state"], "injected", self.task_from("t-named1", "beta"))
        to_gamma = self.replies_to("t-named1", "gamma")
        self.assertEqual(len(to_gamma), 1, to_gamma)
        self.assertIn("FOR-GAMMA", to_gamma[0]["body"])
        self.assertFalse(self.replies_to("t-named1", "beta"), self.replies_to("t-named1", "beta"))

    def test_named_send_to_an_asker_with_none_open_is_an_addition_for_that_asker(self):
        self.deliver_two("t-named2")
        first = self.pro("send", "gamma", "GAMMA-ANSWER", "--kind", "reply", "--task", "t-named2", as_pro="alpha")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(self.task_from("t-named2", "gamma")["state"], "answered", self.task_from("t-named2", "gamma"))
        second = self.pro("send", "gamma", "GAMMA-MORE", "--kind", "reply", "--task", "t-named2", as_pro="alpha")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        adds = self.additions_to("t-named2", "gamma")
        self.assertEqual(len(adds), 1, adds)
        self.assertIn("GAMMA-MORE", adds[0]["body"])
        self.assertEqual(self.task_from("t-named2", "beta")["state"], "injected", self.task_from("t-named2", "beta"))
        self.assertFalse(self.replies_to("t-named2", "beta"), self.replies_to("t-named2", "beta"))
        self.assertFalse(self.additions_to("t-named2", "beta"), self.additions_to("t-named2", "beta"))
        leaked = [m for m in self.msgs() if m["task"] == "t-named2" and m["to"] == "beta"
                  and "GAMMA-MORE" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)

    def test_named_send_to_someone_who_never_asked_is_refused_and_sends_nothing(self):
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "SLEEP 10\nNOREPLY", "--task", "t-named3")
        self.wait_until(lambda: self.task_from("t-named3", "user")["state"] == "injected", 20, "t-named3 delivered")
        before = {(m["id"], m["to"], m["kind"], m.get("body")) for m in self.msgs()}
        sent = self.pro("send", "beta", "NOT-FOR-BETA", "--kind", "reply", "--task", "t-named3", as_pro="alpha")
        out = sent.stdout + sent.stderr
        self.assertNotEqual(sent.returncode, 0, out)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, out)
        self.assertIn("beta", lines[0])
        self.assertIn("t-named3", lines[0])
        after = {(m["id"], m["to"], m["kind"], m.get("body")) for m in self.msgs()}
        self.assertEqual(after, before, after - before)
        self.assertEqual(self.task_from("t-named3", "user")["state"], "injected", self.task_from("t-named3", "user"))
        leaked = [m for m in self.msgs() if "NOT-FOR-BETA" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)
        time.sleep(0.2)

    def fail_delivered(self, task):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 25\nNOREPLY", "--task", task, "--deadline", "4")
        self.wait_until(lambda: self.task_from(task, "user")["state"] == "injected", 20, task + " delivered")
        self.ok("stop", "alpha")
        self.wait_until(lambda: self.task_from(task, "user")["state"] == "failed", 10, task + " failed")

    def test_a_late_named_reply_after_failure_arrives_as_the_answer(self):
        self.fail_delivered("t-late-send")
        sent = self.pro("send", "user", "LATE-SEND", "--kind", "reply", "--task", "t-late-send", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        replies = self.replies_to("t-late-send", "user")
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("LATE-SEND", replies[0]["body"])
        self.assertFalse(self.additions_to("t-late-send", "user"), self.additions_to("t-late-send", "user"))
        waited = self.pro("wait", "t-late-send", "--timeout", "5")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("LATE-SEND", waited.stdout)
        self.assertIn("kind=reply", waited.stdout)
        read = self.pro("read", replies[0]["id"])
        self.assertEqual(read.returncode, 0, read.stdout + read.stderr)
        self.assertIn("LATE-SEND", read.stdout)
        self.assertIn("kind=reply", read.stdout)

    def test_a_late_pros_reply_after_failure_arrives_as_the_answer(self):
        self.fail_delivered("t-late-reply")
        sent = self.pro("reply", "t-late-reply", "LATE-REPLY", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        replies = self.replies_to("t-late-reply", "user")
        self.assertEqual(len(replies), 1, replies)
        self.assertIn("LATE-REPLY", replies[0]["body"])
        self.assertFalse(self.additions_to("t-late-reply", "user"), self.additions_to("t-late-reply", "user"))
        waited = self.pro("wait", "t-late-reply", "--timeout", "5")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("LATE-REPLY", waited.stdout)
        self.assertIn("kind=reply", waited.stdout)
        read = self.pro("read", replies[0]["id"])
        self.assertEqual(read.returncode, 0, read.stdout + read.stderr)
        self.assertIn("LATE-REPLY", read.stdout)
        self.assertIn("kind=reply", read.stdout)

    def test_named_send_while_the_question_is_queued_is_refused(self):
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "SLEEP 20\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_from("t-busy", "user")["state"] == "injected", 20, "t-busy delivered")
        self.ok("send", "alpha", "QUEUED-QUESTION", "--task", "t-queued", as_pro="beta")
        self.assertEqual(self.task_from("t-queued", "beta")["state"], "queued", self.task_from("t-queued", "beta"))
        before = {(m["id"], m["to"], m["kind"], m.get("body")) for m in self.msgs()}
        sent = self.pro("send", "beta", "TOO-EARLY", "--kind", "reply", "--task", "t-queued", as_pro="alpha")
        out = sent.stdout + sent.stderr
        self.assertNotEqual(sent.returncode, 0, out)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, out)
        self.assertIn("not delivered yet", lines[0])
        after = {(m["id"], m["to"], m["kind"], m.get("body")) for m in self.msgs()}
        self.assertEqual(after, before, after - before)
        self.assertEqual(self.task_from("t-queued", "beta")["state"], "queued", self.task_from("t-queued", "beta"))
        leaked = [m for m in self.msgs() if "TOO-EARLY" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)

    def attempts(self, task):
        return sorted([m for m in self.msgs() if m["task"] == task and m["kind"] == "task"],
                      key=lambda m: m.get("attempt") or 1)

    def fail_then_answer_retry(self, task):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 1\nCRASH", "--task", task)

        def retry_delivered():
            self.pro("pump")  # PRO_NO_AUTO: the crash and the re-run are noticed by the pump
            rows = self.attempts(task)
            return len(rows) >= 2 and rows[0]["state"] == "failed" and rows[-1]["state"] == "injected"

        self.wait_until(retry_delivered, 40, task + " retry delivered")
        answered = self.pro("reply", task, "RETRY-ANSWER", as_pro="alpha")
        self.assertEqual(answered.returncode, 0, answered.stdout + answered.stderr)
        self.assertEqual(self.attempts(task)[-1]["state"], "answered", self.attempts(task)[-1])

    def test_after_a_retry_answers_pros_reply_is_an_addition(self):
        self.fail_then_answer_retry("t-retry-reply")
        more = self.pro("reply", "t-retry-reply", "RETRY-MORE", as_pro="alpha")
        self.assertEqual(more.returncode, 0, more.stdout + more.stderr)
        self.assertNotIn("stored, not delivered", more.stdout + more.stderr)
        adds = self.additions_to("t-retry-reply", "user")
        self.assertEqual(len(adds), 1, adds)
        self.assertIn("RETRY-MORE", adds[0]["body"])
        replies = [m for m in self.replies_to("t-retry-reply", "user") if "RETRY-MORE" in (m.get("body") or "")]
        self.assertFalse(replies, replies)
        suppressed = [m for m in self.msgs() if m["task"] == "t-retry-reply" and m.get("suppressed")]
        self.assertFalse(suppressed, suppressed)

    def test_after_a_retry_answers_named_send_is_an_addition(self):
        self.fail_then_answer_retry("t-retry-send")
        more = self.pro("send", "user", "RETRY-MORE-SEND", "--kind", "reply", "--task", "t-retry-send", as_pro="alpha")
        self.assertEqual(more.returncode, 0, more.stdout + more.stderr)
        adds = self.additions_to("t-retry-send", "user")
        self.assertEqual(len(adds), 1, adds)
        self.assertIn("RETRY-MORE-SEND", adds[0]["body"])
        replies = [m for m in self.replies_to("t-retry-send", "user") if "RETRY-MORE-SEND" in (m.get("body") or "")]
        self.assertFalse(replies, replies)

    def test_after_a_newer_question_is_answered_the_addition_goes_to_that_asker(self):
        self.summon("alpha")
        self.summon("beta")
        self.summon("gamma")
        self.ok("send", "alpha", "SLEEP 20\nNOREPLY", "--task", "t-oldnew", as_pro="beta")
        self.wait_injected("t-oldnew", "beta")
        self.ok("stop", "alpha")
        self.wait_until(lambda: self.task_from("t-oldnew", "beta")["state"] == "failed", 10, "beta question failed")
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 12\nNOREPLY", "--task", "t-oldnew", as_pro="gamma")
        self.wait_injected("t-oldnew", "gamma")
        answered = self.pro("reply", "t-oldnew", "GAMMA-ANSWER", as_pro="alpha")
        self.assertEqual(answered.returncode, 0, answered.stdout + answered.stderr)
        more = self.pro("reply", "t-oldnew", "GAMMA-MORE", as_pro="alpha")
        self.assertEqual(more.returncode, 0, more.stdout + more.stderr)
        adds = self.additions_to("t-oldnew", "gamma")
        self.assertEqual(len(adds), 1, adds)
        self.assertIn("GAMMA-MORE", adds[0]["body"])
        self.assertFalse(self.additions_to("t-oldnew", "beta"), self.additions_to("t-oldnew", "beta"))
        leaked = [m for m in self.msgs() if m["task"] == "t-oldnew" and m["to"] == "beta"
                  and "GAMMA-MORE" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)


if __name__ == "__main__":
    unittest.main()
