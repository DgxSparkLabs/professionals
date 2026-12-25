"""A stranger's first run: first-run screen, doctor names a missing sandbox program, audit notice path exists."""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest

from helpers import PRO, ProTestCase

loader = importlib.machinery.SourceFileLoader("pro_newcomer", PRO)
spec = importlib.util.spec_from_loader("pro_newcomer", loader)
pro = importlib.util.module_from_spec(spec)
loader.exec_module(pro)

# The real first-run screen has ❯ before its first choice. Sign-in screen was not seen.
FIRST_RUN = (
    "Let's get started.\n"
    "Choose the text style that looks best:\n"
    "\u276f 1. Dark mode\n"
    "  2. Light mode\n"
)


class FirstRunScreen(unittest.TestCase):
    def test_text_style_screen_is_not_unknown(self):
        self.assertEqual(pro.classify_pane(FIRST_RUN), "setup")

    def test_the_same_words_on_an_ordinary_idle_screen_are_not_setup(self):
        box = "\u2500" * 40 + "\n\u276f\xa0\n" + "\u2500" * 40 + "\n  \u23f8 manual mode on \u00b7 ? for shortcuts\n"
        shown = "Let's get started. Choose the text style\n" + box
        self.assertNotEqual(pro.classify_pane(shown), "setup")
        self.assertNotEqual(pro.classify_pane(shown), "permission")


class FirstRunSummon(ProTestCase):
    def row(self, name):
        return [r for r in json.loads(self.ok("team", "--json").stdout) if r["name"] == name][0]

    def test_summon_and_team_say_needs_approval(self):
        r = self.pro("summon", "alpha", env={"FAKE_FIRSTRUN": "1"})
        out = r.stdout + r.stderr
        self.assertNotIn("ready:", r.stdout, out)
        self.assertIn("needs approval", out)
        self.assertIn("pros attach alpha", out)
        self.assertNotEqual(r.returncode, 0, out)
        self.assertTrue(self.sessions_alive(), "the first-run screen stays up for the person")
        row = self.row("alpha")
        self.assertEqual(row["activity"], "needs approval", row)
        again = self.pro("summon", "alpha", env={"FAKE_FIRSTRUN": "1"})
        again_out = again.stdout + again.stderr
        self.assertNotIn("ready:", again.stdout, again_out)
        self.assertIn("needs approval", again_out)
        self.assertIn("pros attach alpha", again_out)

    def test_first_run_words_on_an_ordinary_screen_still_get_the_next_message(self):
        """Checker: the words of the first-run screen on an ordinary screen read as
        needs approval, and nothing is delivered any more."""
        self.summon("alpha")
        self.ok("send", "alpha", "SHOW Let's get started. Choose the text style\nECHO shown", "--task", "t-showsetup")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-showsetup" and m["kind"] == "task"][0]["state"] == "answered",
                        20, "show task answered")
        row = [r for r in json.loads(self.ok("team", "--json").stdout) if r["name"] == "alpha"][0]
        self.assertNotEqual(row["activity"], "needs approval", row)
        self.ok("send", "alpha", "ECHO next-after-words", "--task", "t-aftersetup")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-aftersetup" and m["kind"] == "task"][0]["state"] in ("injected", "answered"),
                        20, "next message delivered")
        self.wait_until(lambda: any(m["task"] == "t-aftersetup" and m["kind"] == "reply" for m in self.msgs()), 20, "next answer")


class DoctorMissing(ProTestCase):
    def path_without(self, *drop):
        bindir = os.path.join(self.tmp, "bin-" + "-".join(drop))
        os.makedirs(bindir, exist_ok=True)
        for name in ("tmux", "bwrap", "socat"):
            dst = os.path.join(bindir, name)
            if name in drop:
                if os.path.lexists(dst):
                    os.unlink(dst)
                continue
            src = "/usr/bin/" + name
            if os.path.exists(src) and not os.path.exists(dst):
                os.symlink(src, dst)
        return bindir

    def test_names_the_missing_sandbox_program(self):
        r = self.pro("doctor", env={"PATH": self.path_without("socat")})
        self.assertIn("socat", r.stdout)
        self.assertNotIn("bubblewrap and socat are both required", r.stdout)
        r2 = self.pro("doctor", env={"PATH": self.path_without("bwrap")})
        self.assertIn("bubblewrap", r2.stdout)
        self.assertNotIn("bubblewrap and socat are both required", r2.stdout)
        r3 = self.pro("doctor", env={"PATH": self.path_without("bwrap", "socat")})
        self.assertIn("bubblewrap", r3.stdout)
        self.assertIn("socat", r3.stdout)


class NoticePath(ProTestCase):
    def test_notice_path_exists_from_the_users_folder(self):
        r = self.pro("summon", "alpha")
        self.assertIn("audit capture is on", r.stderr)
        m = re.search(r"Details: (\S+)", r.stderr)
        self.assertIsNotNone(m, r.stderr)
        path = m.group(1).rstrip(".")
        here = path if os.path.isabs(path) else os.path.join(self.proj, path)
        self.assertTrue(os.path.exists(here), "notice path does not exist from cwd %s: %s" % (self.proj, path))

    def test_notice_path_exists_from_the_plugin_cache(self):
        """The plugin cache holds plugins/professionals without the repository docs/."""
        import shutil
        cache = os.path.join(self.tmp, "cache", "professionals", "0.9.4")
        src = os.path.join(os.path.dirname(PRO), "..")
        shutil.copytree(os.path.realpath(src), cache, ignore=shutil.ignore_patterns("__pycache__"))
        cached = os.path.join(cache, "bin", "pros")
        env = dict(self.env)
        env.pop("PRO_AUDIT", None)
        r = subprocess.run([sys.executable, cached, "summon", "alpha"], capture_output=True, text=True,
                           env=env, cwd=self.proj, timeout=60)
        self.assertIn("audit capture is on", r.stderr, r.stdout + r.stderr)
        m = re.search(r"Details: (\S+)", r.stderr)
        self.assertIsNotNone(m, r.stderr)
        path = m.group(1).rstrip(".")
        self.assertTrue(os.path.exists(path), "cache notice path missing: %s" % path)


if __name__ == "__main__":
    unittest.main()
