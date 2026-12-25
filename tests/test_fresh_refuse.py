"""A refused --fresh order must leave the old session as it stood. Fake sessions only."""
import os
import unittest

from helpers import ProTestCase


class FreshRefuse(ProTestCase):
    def session(self, name="alpha"):
        alive = [s for s in self.sessions_alive() if s.startswith("pro-" + name)]
        return alive[0] if alive else None

    def sid(self, session):
        return open(os.path.join(self.fakedir, session + ".sid")).read().strip()

    def test_fresh_refused_at_the_summon_limit_leaves_the_old_session(self):
        self.config({"summon_budget_per_hour": 1})
        self.summon("alpha")
        old = self.session()
        self.assertTrue(old, self.sessions_alive())
        old_sid = self.sid(old)
        sent = self.pro("send", "alpha", "ECHO later", "--fresh", "--task", "t-fresh")
        self.assertNotEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertIn("budget", sent.stderr)
        self.assertEqual(self.session(), old, self.sessions_alive())
        self.assertEqual(self.sid(old), old_sid)
        stored = [m for m in self.msgs() if m.get("task") == "t-fresh"]
        self.assertFalse(stored, stored)

    def test_ask_fresh_refused_at_the_summon_limit_leaves_the_old_session(self):
        self.config({"summon_budget_per_hour": 1})
        self.summon("alpha")
        old = self.session()
        old_sid = self.sid(old)
        asked = self.pro("ask", "alpha", "ECHO later", "--fresh", "--wait", "5")
        self.assertNotEqual(asked.returncode, 0, asked.stdout + asked.stderr)
        self.assertIn("budget", asked.stderr)
        self.assertEqual(self.session(), old, self.sessions_alive())
        self.assertEqual(self.sid(old), old_sid)

    def test_fresh_refused_at_the_message_cap_leaves_the_old_session(self):
        self.config({"task_msg_cap": 1})
        self.summon("alpha")
        self.ok("send", "alpha", "ECHO one", "--task", "t-cap")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-cap" and m["kind"] == "task"][0]["state"] == "answered",
                        20, "t-cap answered")
        old = self.session()
        old_sid = self.sid(old)
        sent = self.pro("send", "alpha", "ECHO two", "--fresh", "--task", "t-cap")
        self.assertNotEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertIn("cap", sent.stderr)
        self.assertEqual(self.session(), old, self.sessions_alive())
        self.assertEqual(self.sid(old), old_sid)


if __name__ == "__main__":
    unittest.main()
