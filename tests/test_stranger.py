"""A stranger following the public README: missing Claude Code, memory, purpose length, empty audit."""
import os
import unittest
from helpers import *


def path_without_claude():
    keep = []
    for d in ("/usr/bin", "/bin", "/usr/local/bin"):
        if os.path.isdir(d):
            keep.append(d)
    return os.pathsep.join(keep)


class MissingClaude(ProTestCase):
    def no_claude(self, extra=None):
        env = {"PRO_CLAUDE_BIN": "", "PATH": path_without_claude()}
        env.update(extra or {})
        return env

    def meminfo(self, kb):
        p = os.path.join(self.tmp, "low-meminfo")
        with open(p, "w") as f:
            f.write("MemAvailable:   %8d kB\n" % kb)
        return p

    def test_summon_names_missing_claude_before_low_memory(self):
        env = self.no_claude({"PRO_MEMINFO": self.meminfo(500 * 1024)})
        r = self.pro("summon", "alpha", env=env)
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, out)
        self.assertIn("claude", out.lower())
        self.assertIn("not installed", out.lower())
        self.assertNotIn("low memory", out)
        self.assertNotIn("stop a session", out)
        self.assertEqual(self.sessions_alive(), [])

    def test_ask_names_missing_claude_before_low_memory(self):
        env = self.no_claude({"PRO_MEMINFO": self.meminfo(500 * 1024)})
        r = self.pro("ask", "alpha", "List one failure case of a message bus.", "--wait", "5", env=env)
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, out)
        self.assertIn("claude", out.lower())
        self.assertIn("not installed", out.lower())
        self.assertNotIn("low memory", out)
        self.assertNotIn("stop a session", out)

    def test_summon_names_missing_claude_when_memory_is_fine(self):
        r = self.pro("summon", "alpha", env=self.no_claude())
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, out)
        self.assertIn("claude is not installed or not on PATH", out)
        self.assertNotIn("claude exited at startup", out)
        self.assertEqual(self.sessions_alive(), [])


class MemoryAdvice(ProTestCase):
    def meminfo(self, kb):
        p = os.path.join(self.tmp, "low-meminfo")
        with open(p, "w") as f:
            f.write("MemAvailable:   %8d kB\n" % kb)
        return {"PRO_MEMINFO": p}

    def test_low_memory_with_no_session_does_not_say_stop_one(self):
        self.config({"min_free_mb": 1500})
        r = self.pro("summon", "alpha", env=self.meminfo(500 * 1024))
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("low memory: 500 MB available, min_free_mb is 1500", r.stderr)
        self.assertNotIn("stop a session", r.stderr)
        self.assertEqual(self.sessions_alive(), [])

    def test_low_memory_with_a_live_session_still_says_stop_one(self):
        self.summon("alpha")
        self.config({"min_free_mb": 1500})
        r = self.pro("summon", "beta", env=self.meminfo(500 * 1024))
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertIn("stop a session", r.stderr)


class PurposeLength(ProTestCase):
    def test_new_refuses_a_purpose_validate_would_refuse(self):
        short = self.pro("new", "short-pro", "--purpose", "too short", "--tags", "t")
        self.assertNotEqual(short.returncode, 0, short.stdout + short.stderr)
        self.assertIn("20-300", short.stdout + short.stderr)
        self.assertFalse(os.path.isdir(os.path.join(self.mdir, "plugins", "pro-short-pro")))
        long = self.pro("new", "long-pro", "--purpose", "A" * 301, "--tags", "t")
        self.assertNotEqual(long.returncode, 0, long.stdout + long.stderr)
        self.assertIn("20-300", long.stdout + long.stderr)
        self.assertFalse(os.path.isdir(os.path.join(self.mdir, "plugins", "pro-long-pro")))
        ok = self.ok("new", "ok-pro", "--purpose", "Audits widget hardening for services", "--tags", "t")
        self.assertIn("created", ok.stdout)
        self.ok("validate", "ok-pro")


class EmptyAuditStatus(ProTestCase):
    def test_status_with_nothing_recorded_is_a_plain_sentence(self):
        r = self.pro("audit", "status")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("no audit data yet", out)
        self.assertIn("pros audit import", out)
        self.assertNotIn("store_unavailable", out)


class ReadmeGaps(unittest.TestCase):
    def readme(self):
        with open(os.path.join(os.path.dirname(HERE), "README.md"), encoding="utf-8") as f:
            return f.read()

    def test_readme_names_the_stranger_gaps(self):
        readme = self.readme()
        why = readme.split("**What it may do:**", 1)[1].split("## ", 1)[0]
        self.assertIn("1500", readme)
        self.assertIn("on by default", why)
        self.assertIn("dontAsk", why)
        self.assertIn("unittest discover -s tests -p", readme)
        self.assertIn("~/.local/bin", readme)
        self.assertNotIn("**Why it is safe:**", readme)

    def test_readme_explains_the_newcomer_guesses(self):
        readme = self.readme()
        first = readme.find("--scope global")
        self.assertGreaterEqual(first, 0)
        near = readme[first:first + 280]
        self.assertIn("own home folder", near)
        useful = [ln for ln in readme.splitlines() if ln.startswith("Useful commands:")][0]
        self.assertIn("pros add <dir>", useful)
        self.assertIn("for good", useful)
        self.assertIn("trust", useful)
        look = [ln for ln in readme.splitlines() if "**Look at it:**" in ln][0]
        self.assertIn("no audit data yet", look)
        self.assertIn("pros audit import", look)


if __name__ == "__main__":
    unittest.main()
