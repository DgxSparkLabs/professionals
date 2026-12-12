"""pros withdraw TASK: a task the caller no longer wants is taken back while it is still queued."""
import glob
import os
import time
import unittest

from helpers import ProTestCase


class WithdrawCase(ProTestCase):
    def task_msg(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "task"]

    def queued_files(self):
        return glob.glob(os.path.join(self.home, "run", "queue", "*", "*"))

    def busy_then_queued(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 30\nNOREPLY", "--task", "t-busy")
        self.wait_until(lambda: self.task_msg("t-busy")[0]["state"] == "injected", 20, "busy task injected")
        self.ok("send", "alpha", "ECHO second", "--task", "t-queued")
        self.assertEqual(self.task_msg("t-queued")[0]["state"], "queued")

    def test_queued_task_is_removed_from_the_queue(self):
        self.busy_then_queued()
        self.assertTrue(any(f.endswith(self.task_msg("t-queued")[0]["id"]) for f in self.queued_files()))
        t0 = time.time()
        r = self.pro("withdraw", "t-queued")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("withdrawn t-queued", r.stdout)
        self.assertLess(time.time() - t0, 10)
        m = self.task_msg("t-queued")[0]
        self.assertEqual(m["state"], "failed")
        self.assertIn("withdrawn", m["fail_reason"])
        self.assertFalse(any(f.endswith(m["id"]) for f in self.queued_files()))
        # the sender withdrew it itself: no note is posted to its own session or inbox
        self.assertEqual([n for n in self.msgs() if n["task"] == "t-queued" and n["kind"] == "note"], [])

    def test_a_professional_cannot_withdraw_the_users_task(self):
        self.busy_then_queued()
        r = self.pro("withdraw", "t-queued", env={"PRO_SELF": "alpha"})
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)  # a professional may not withdraw another's task

    def test_delivered_task_runs_on_and_the_session_stays(self):
        self.busy_then_queued()
        r = self.pro("withdraw", "t-busy")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("runs on", r.stdout)
        self.assertEqual(self.task_msg("t-busy")[0]["state"], "injected")
        self.assertEqual(len(self.sessions_alive()), 1)

    def test_unknown_or_finished_task_exits_1_with_a_reason(self):
        r = self.pro("withdraw", "t-nothing")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no task t-nothing", r.stderr)
        self.summon("alpha")
        r = self.pro("ask", "alpha", "ECHO hi", "--wait", "30", "--task", "t-done")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.pro("withdraw", "t-done")
        self.assertEqual(r.returncode, 1)
        self.assertIn("already finished", r.stderr)


if __name__ == "__main__":
    unittest.main()
