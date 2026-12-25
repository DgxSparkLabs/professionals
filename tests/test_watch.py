"""pros watch: live professionals side by side, filtered by name, panes that follow the sessions."""
import re
import subprocess
import time
import unittest
from helpers import *


class Watch(ProTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(subprocess.run, ["tmux", "-L", self.sock + "-view", "kill-server"], capture_output=True)

    def view(self, *args):
        return subprocess.run(["tmux", "-L", self.sock + "-view", *args], capture_output=True, text=True).stdout

    def open(self, *filters):
        out = self.ok("watch", *filters).stdout  # no terminal here: prints the line
        return re.search(r"=(watch-\w+)", out).group(1)

    def panes(self, v):
        return sorted(p for p in self.view("list-panes", "-t", "=%s:" % v, "-F", "#{@pro}").split("\n") if p)

    def test_everybody_and_a_pane_leaves_with_its_session(self):
        self.summon("alpha")
        v = self.open()
        self.wait_until(lambda: self.panes(v) == ["alpha"], 20, "alpha shown")
        self.summon("beta")
        self.wait_until(lambda: self.panes(v) == ["alpha", "beta"], 20, "beta appears by itself")
        self.ok("stop", "alpha")
        self.wait_until(lambda: self.panes(v) == ["beta"], 20, "alpha leaves by itself")
        r = self.ok("ask", "beta", "ECHO seen", "--wait", "30")  # being watched changes nothing for it
        self.assertIn("seen", r.stdout)

    def test_filters(self):
        self.summon("alpha")
        self.summon("beta")
        start, end = self.open("al"), self.open("*ta")
        self.assertNotEqual(start, end)
        self.wait_until(lambda: self.panes(start) == ["alpha"], 20, "start of a name")
        self.wait_until(lambda: self.panes(end) == ["beta"], 20, "end of a name")
        self.assertEqual(self.pro("watch", "a;b").returncode, 2)

    def test_the_view_is_no_professional_and_closes_with_its_last_watcher(self):
        self.summon("alpha")
        v = self.open()
        self.wait_until(lambda: self.panes(v) == ["alpha"], 20, "alpha shown")
        self.assertEqual(len(self.sessions_alive()), 1)
        o = self.sock + "-term"
        self.addCleanup(subprocess.run, ["tmux", "-L", o, "kill-server"], capture_output=True)
        cmd = "TMUX= tmux -L %s-view attach -t =%s" % (self.sock, v)
        subprocess.run(["tmux", "-L", o, "-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "200", "-y", "50", cmd], check=True)
        attached = lambda: self.view("display-message", "-p", "-t", "=%s:" % v, "#{session_attached}").strip()
        self.wait_until(lambda: attached() == "1", 10, "a watcher joined")
        self.wait_until(lambda: "1 live" in self.view("capture-pane", "-p", "-t", "=%s:0.0" % v), 10, "the list")
        time.sleep(4)  # the list pane has seen the watcher
        subprocess.run(["tmux", "-L", o, "kill-server"], check=True)
        self.wait_until(lambda: v not in self.view("list-sessions"), 20, "view closed")
        self.assertEqual(len(self.sessions_alive()), 1)  # the professional lives on


if __name__ == "__main__":
    unittest.main()
