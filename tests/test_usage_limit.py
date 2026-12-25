"""A usage-limit alarm must mean Claude Code's own notice, not the same words in ordinary pane output."""
import fcntl
import glob
import json
import os
import subprocess
import sys
import unittest

from helpers import FIXTURES, HERE, PRO, ProTestCase, load_pros

NOTICE = "You've hit your usage limit. Resets at 5pm"
ORDINARY = "Running grep: the log said " + NOTICE
BOX = "\u2500" * 40 + "\n\u276f\xa0\n" + "\u2500" * 40 + "\n  \u23f8 manual mode on \u00b7 ? for shortcuts\n"
WORK_BAR = "\u2500" * 40 + "\n\u276f\xa0\n" + "\u2500" * 40 + "\n  \u23f8 manual mode on \u00b7 esc to interrupt\n"


def fx(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def with_ordinary(screen):
    """Put ordinary output that happens to contain the limit words into a real capture, above the bar."""
    needle = "tmux detected"
    if needle not in screen:
        raise AssertionError("fixture has no tmux hint to insert before")
    return screen.replace(needle, ORDINARY + "\n" + needle, 1)


class Classify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.mkdtemp(prefix="limcls-")
        cls.pro = load_pros(cls.tmp)

    def c(self, text):
        return self.pro.classify_pane(text)

    def test_ordinary_words_on_a_working_capture_are_not_a_limit(self):
        self.assertEqual(self.c(fx("working.ansi")), "working")
        self.assertEqual(self.c(with_ordinary(fx("working.ansi"))), "working")
        self.assertEqual(self.c(with_ordinary(fx("working.txt"))), "working")

    def test_ordinary_words_on_an_idle_capture_are_not_a_limit(self):
        self.assertEqual(self.c(fx("idle.ansi")), "prompt")
        self.assertEqual(self.c(with_ordinary(fx("idle.ansi"))), "prompt")

    def test_the_same_words_in_an_agents_text_or_input_are_not_the_notice(self):
        quoted = [
            "\u25cf The pane showed: " + NOTICE,
            "\u25cf It printed this:\n  " + NOTICE,
            "\u25cf The notice `" + NOTICE + "` means the allowance is gone",
            '"' + NOTICE + '"',
            "> " + NOTICE,
            "\u2502 " + NOTICE + " \u2502",
            "grep: " + NOTICE,
            "notes.md:12: " + NOTICE,
        ]
        for q in quoted:
            self.assertEqual(self.c(q + "\n" + BOX), "prompt", q)
        self.assertEqual(self.c("out\n" + "\u2500" * 40 + "\n\u276f\xa0" + NOTICE + "\n" + "\u2500" * 40 + "\n"), "draft")

    def test_a_real_notice_is_still_limit_at_start_and_in_a_running_session(self):
        self.assertEqual(self.c(NOTICE + "\n"), "limit")
        self.assertEqual(self.c(NOTICE + "\n\u276f \n"), "limit")
        self.assertEqual(self.c("some output\n" + NOTICE + "\n" + BOX), "limit")
        self.assertEqual(self.c("some output\n  \u23bf  " + NOTICE + "\n" + BOX), "limit")
        self.assertEqual(self.c("\x1b[2mout\x1b[0m\n\x1b[31m" + NOTICE + "\x1b[0m\n" + BOX), "limit")
        self.assertEqual(self.c(NOTICE + "\n" + WORK_BAR), "limit")  # running session: if it could be either, keep limit
        self.assertEqual(self.c("You've hit your session limit \u00b7 resets 3:45pm\n" + BOX), "limit")
        self.assertEqual(self.c("Usage limit reached \u00b7 limit resets 3:45pm\n" + BOX), "limit")
        self.assertEqual(self.c("You're out of usage credits\n" + BOX), "limit")

    def test_an_exact_notice_line_in_ordinary_output_stays_limit(self):
        """A file, log or search hit whose own line is the notice text cannot be told from the harness line: keep limit."""
        self.assertEqual(self.c(NOTICE + "\n" + BOX), "limit")


class Live(ProTestCase):
    def session(self, name="alpha"):
        for p in glob.glob(os.path.join(self.home, "run", "sessions", "*.json")):
            with open(p) as f:
                rec = json.load(f)
            if rec.get("name") == name:
                return rec["session"]
        self.fail("no session for " + name)

    def pane(self, name="alpha"):
        s = self.session(name)
        return subprocess.run(["tmux", "-L", self.sock, "capture-pane", "-p", "-t", "=%s:" % s],
                              capture_output=True, text=True).stdout

    def row(self, name="alpha"):
        return [r for r in json.loads(self.ok("team", "--json").stdout) if r["name"] == name][0]

    def alerts(self):
        return [m for m in self.msgs() if m["kind"] == "note" and "needs attention" in m.get("body", "") and "limit" in m.get("body", "")]

    def pump(self):
        self.pro("pump")

    def working_pane_ready(self):
        # Tests set PRO_NO_AUTO=1, so a send that returned status=queued stays queued until pump.
        self.pump()
        return ORDINARY in self.pane() and "esc to interrupt" in self.pane()

    def idle_pane_ready(self, text):
        # Same queued-send gap as the working-pane wait: pump before looking at the pane.
        self.pump()
        return text in self.pane() and "esc to interrupt" not in self.pane()

    def limitnow_ready(self):
        self.pump()
        return NOTICE in self.pane() and "\u276f" in self.pane()

    def test_a_working_pro_with_limit_words_in_ordinary_output_is_not_alarmed(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SHOW %s\nSLEEP 8\nNOREPLY" % ORDINARY, "--task", "t-work")
        self.wait_until(self.working_pane_ready, 20, "working pane shows the ordinary words")
        self.pump()
        self.assertNotEqual(self.row()["state"], "limit", self.pane())
        self.assertEqual(self.row()["state"], "busy", self.pane())
        self.assertEqual(self.alerts(), [])

    def test_a_queued_send_still_reaches_the_working_pane(self):
        """pros send returns 0 with status=queued when the session lock is busy. The working-pane wait must still see SHOW."""
        self.summon("alpha")
        s = self.session()
        lockf = open(os.path.join(self.home, "run", "locks", s + ".lock"), "a+")
        fcntl.flock(lockf, fcntl.LOCK_EX)
        try:
            sent = self.ok("send", "alpha", "SHOW %s\nSLEEP 8\nNOREPLY" % ORDINARY, "--task", "t-queued")
            self.assertIn("status=queued", sent.stdout, sent.stdout)
        finally:
            fcntl.flock(lockf, fcntl.LOCK_UN)
            lockf.close()
        self.wait_until(self.working_pane_ready, 20, "working pane shows the ordinary words")
        self.pump()
        self.assertNotEqual(self.row()["state"], "limit", self.pane())
        self.assertEqual(self.row()["state"], "busy", self.pane())

    def test_an_idle_pro_with_limit_words_in_ordinary_output_gets_the_next_message(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SHOW %s\nECHO shown" % ORDINARY, "--task", "t-show")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-show" and m["kind"] == "task"][0]["state"] == "answered",
                        20, "show task answered")
        self.wait_until(lambda: self.idle_pane_ready(ORDINARY), 20, "idle pane shows the ordinary words")
        self.pump()
        self.assertNotEqual(self.row()["state"], "limit", self.pane())
        self.assertEqual(self.alerts(), [])
        self.ok("send", "alpha", "ECHO next", "--task", "t-next")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-next" and m["kind"] == "task"][0]["state"] in ("injected", "answered"),
                        20, "idle pro received the next message")
        self.assertEqual(self.alerts(), [])

    def test_a_real_limit_at_start_is_still_reported(self):
        r = self.pro("summon", "beta", env={"FAKE_LIMIT": "1"})
        self.assertEqual(r.returncode, 5, r.stderr)
        self.assertIn("limit", r.stderr)

    def test_a_real_limit_in_a_running_session_is_still_reported(self):
        self.summon("alpha")
        self.ok("send", "alpha", "LIMITNOW\nNOREPLY", "--task", "t-lim")
        self.wait_until(self.limitnow_ready, 20, "running session shows the notice and the input box")
        self.pump()
        self.wait_until(lambda: self.row()["state"] == "limit", 20, "limit state")
        self.assertEqual(self.row()["cause"], "blocked: usage limit reached")
        notes = self.alerts()
        self.assertEqual(len(notes), 1, [m["body"] for m in notes])

    def test_five_new_pumps_do_not_alarm_on_a_grep_style_limit_line(self):
        self.summon("alpha")
        line = "app.log:12: You've hit your usage limit"
        self.ok("send", "alpha", "SHOW %s\nECHO shown" % line, "--task", "t-grep")
        self.wait_until(lambda: self.idle_pane_ready(line), 20, "idle pane shows the grep line")
        for _ in range(5):
            self.pump()
        self.assertEqual(self.alerts(), [])
        self.assertNotEqual(self.row()["state"], "limit", self.pane())

    def test_mixed_old_and_new_pumps_alert_limit_only_once(self):
        """Old pump (f5cfbe8) still treats a grep-style limit line as limit; new pump does not.
        Five rounds of both must not send five 'needs attention: limit' notes."""
        import subprocess as sp
        old = os.path.join(self.tmp, "pros-old")
        blob = sp.run(["git", "show", "f5cfbe8:plugins/professionals/bin/pros"], capture_output=True,
                      cwd=os.path.dirname(HERE))
        self.assertEqual(blob.returncode, 0, blob.stderr)
        with open(old, "wb") as f:
            f.write(blob.stdout)
        os.chmod(old, 0o755)
        self.summon("alpha")
        line = "app.log:12: You've hit your usage limit"
        self.ok("send", "alpha", "SHOW %s\nECHO shown" % line, "--task", "t-mixed")
        self.wait_until(lambda: self.idle_pane_ready(line), 20, "idle pane shows the grep line")
        env = dict(self.env)
        for _ in range(5):
            r_old = sp.run([sys.executable, old, "pump"], capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(r_old.returncode, 0, r_old.stdout + r_old.stderr)
            self.pump()
        notes = self.alerts()
        self.assertLessEqual(len(notes), 1, [m["body"] for m in notes])


if __name__ == "__main__":
    unittest.main()
