"""A Stop hook killed before it writes idle must not leave the queue or the answer stuck."""
import glob
import json
import os
import subprocess
import time
import unittest

from helpers import ProTestCase


class StopCut(ProTestCase):
    def setUp(self):
        super().setUp()
        # The hook is cut off, and claude agents does not confirm idle: the lagging-hook recovery cannot fire.
        self.env["FAKE_KILL_STOP"] = "1"
        self.env["FAKE_AGENTS_FAIL"] = "1"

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

    def task(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "task"][0]

    def replies(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "reply"]

    def test_a_killed_stop_hook_still_delivers_the_queue_and_the_answer(self):
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "NOREPLY\nFINAL lost-answer", "--task", "t-lost")
        self.wait_until(lambda: "STOPKILLED" in self.fake_log(s) and "esc to interrupt" not in self.pane(s),
                        20, "turn ended with the Stop hook killed")
        self.assertEqual(self.hook_state(s).get("state"), "busy", self.hook_state(s))
        self.assertEqual(self.replies("t-lost"), [])
        self.ok("send", "alpha", "NOREPLY\nFINAL second-answer", "--task", "t-second")

        def recovered():
            self.pro("pump")
            return (self.task("t-second")["state"] in ("injected", "answered")
                    and len(self.replies("t-lost")) == 1)

        self.wait_until(recovered, 50, "lost answer and queued message after the Stop hook was killed")
        self.assertEqual(len(self.replies("t-lost")), 1, self.replies("t-lost"))
        self.assertIn("lost-answer", self.replies("t-lost")[0]["body"])

    def test_a_permission_question_does_not_take_the_queue(self):
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "PERMIT 20\nNOREPLY\nFINAL perm-done", "--task", "t-perm")
        self.wait_until(lambda: "Do you want to proceed" in self.pane(s), 20, "permission question")
        self.ok("send", "alpha", "NOREPLY\nFINAL later", "--task", "t-later")
        for _ in range(8):
            self.pro("pump")
            time.sleep(0.3)
        self.assertEqual(self.task("t-later")["state"], "queued", self.pane(s))
        self.assertIn("Do you want to proceed", self.pane(s))

    def test_a_long_tool_call_does_not_take_the_queue(self):
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "TOOLHOLD 20\nNOREPLY\nFINAL tool-done", "--task", "t-tool")
        self.wait_until(lambda: "TOOLHOLD" not in "".join(self.fake_log(s)) and "esc to interrupt" not in self.pane(s)
                        and self.hook_state(s).get("state") == "busy", 20, "long tool call looks quiet")
        self.ok("send", "alpha", "NOREPLY\nFINAL later", "--task", "t-later")
        for _ in range(8):
            self.pro("pump")
            time.sleep(0.3)
        self.assertEqual(self.task("t-later")["state"], "queued", self.pane(s))
        self.assertNotIn("esc to interrupt", self.pane(s))

    def test_a_late_stop_hook_does_not_answer_again(self):
        self.summon("alpha")
        s = self.session()
        self.ok("send", "alpha", "NOREPLY\nFINAL lost-answer", "--task", "t-lost")
        self.wait_until(lambda: "STOPKILLED" in self.fake_log(s) and "esc to interrupt" not in self.pane(s),
                        20, "turn ended with the Stop hook killed")
        self.ok("send", "alpha", "NOREPLY\nFINAL second-answer", "--task", "t-second")

        def recovered():
            self.pro("pump")
            return len(self.replies("t-lost")) == 1 and self.task("t-second")["state"] in ("injected", "answered")

        self.wait_until(recovered, 50, "lost answer recovered before the late hook")
        payload = json.dumps({"stop_hook_active": False, "last_assistant_message": "lost-answer",
                              "transcript_path": self.hook_state(s).get("transcript_path")})
        self.pro("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
        self.pro("pump")
        self.assertEqual(len(self.replies("t-lost")), 1, self.replies("t-lost"))
        self.assertFalse([m for m in self.replies("t-second") if "lost-answer" in m.get("body", "")], self.replies("t-second"))


if __name__ == "__main__":
    unittest.main()
