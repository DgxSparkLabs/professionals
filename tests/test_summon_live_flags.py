"""A live session is reused as it is.  `summon --fresh` or `summon --harness X` (X not the live harness) used to print
`ready ... reused=yes` and exit 0, so the caller believed a new session or another harness was running.  It now fails (exit 5)."""
import json
import os
import unittest

from test_v070 import PiCase


class SummonLiveFlags(PiCase):
    def setUp(self):
        super().setUp()
        d = self.make_folder("lv", agents="# lv\nAnswer briefly.\n")
        self.ok("add", d)
        self.summon("lv")

    def session_id(self):
        with open(os.path.join(self.home, "run", "sessions", "pro-lv.json")) as f:
            return json.load(f)["session_id"]

    def test_fresh_on_a_live_session_is_refused(self):
        sid = self.session_id()
        r = self.pro("summon", "lv", "--fresh")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertNotIn("ready:", r.stdout)
        self.assertIn("pros stop lv", r.stdout + r.stderr)
        self.assertEqual(self.session_id(), sid)

    def test_other_harness_on_a_live_session_is_refused(self):
        r = self.pro("summon", "lv", "--harness", "pi")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertNotIn("ready:", r.stdout)
        self.assertIn("running on claude", r.stdout + r.stderr)

    def test_plain_reuse_and_same_harness_stay(self):
        self.assertIn("reused=yes", self.summon("lv").stdout)
        self.assertIn("reused=yes", self.summon("lv", "--harness", "claude").stdout)

    def test_fresh_after_stop_still_starts_new(self):
        sid = self.session_id()
        self.ok("stop", "lv")
        self.summon("lv", "--fresh")
        self.assertNotEqual(self.session_id(), sid)


if __name__ == "__main__":
    unittest.main()
