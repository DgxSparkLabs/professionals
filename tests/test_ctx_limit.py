"""A session that hit Claude Code's context limit: its own state, a rescue by pros (/compact, then go on), a truthful wait."""
import glob
import json
import os
import subprocess
import sys
import unittest

from helpers import ProTestCase, load_pros, PRO

NOTICE = "Context limit reached \u00b7 /compact to continue"


class Classify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.mkdtemp(prefix="ctxcls-")
        cls.pro = load_pros(cls.tmp)

    def c(self, text):
        return self.pro.classify_pane(text)

    def test_the_harness_notice_is_its_own_state(self):
        box = "\u2500" * 40 + "\n\u276f\xa0\n" + "\u2500" * 40 + "\n  manual mode on\n"
        self.assertEqual(self.c("some output\n" + NOTICE + "\n" + box), "ctxfull")
        self.assertEqual(self.c("some output\n  \u23bf  " + NOTICE + "\n" + box), "ctxfull")  # with the result marker
        self.assertEqual(self.c("\x1b[2mout\x1b[0m\n\x1b[31m" + NOTICE + "\x1b[0m\n" + box), "ctxfull")  # coloured

    def test_usage_limit_stays_a_different_state(self):
        self.assertEqual(self.c("You've hit your usage limit. Resets at 5pm\n\u276f \n"), "limit")
        self.assertEqual(self.c(NOTICE + "\nYou've hit your usage limit. Resets at 5pm\n\u276f \n"), "limit")

    def test_the_same_words_in_an_agents_text_or_input_are_not_the_notice(self):
        box = "\u2500" * 40 + "\n\u276f\xa0\n" + "\u2500" * 40 + "\n"
        quoted = [
            "\u25cf The pane showed: " + NOTICE,                      # agent text, same line
            "\u25cf It printed this:\n  " + NOTICE,                    # agent text, wrapped (indented under the bullet)
            "\u25cf The notice `" + NOTICE + "` means compaction is off",
            "\u25cf " + NOTICE,
            '"' + NOTICE + '"',
            "> " + NOTICE,
            "\u2502 " + NOTICE + " \u2502",
            "grep: " + NOTICE,
        ]
        for q in quoted:
            self.assertEqual(self.c(q + "\n" + box), "prompt", q)
        self.assertEqual(self.c("out\n" + "\u2500" * 40 + "\n\u276f\xa0" + NOTICE + "\n" + "\u2500" * 40 + "\n"), "draft")

    def test_old_notice_far_above_is_not_current(self):
        filler = "\n".join("line %d" % i for i in range(30))
        self.assertEqual(self.c(NOTICE + "\n" + filler + "\n\u276f\xa0\n"), "prompt")

    def test_a_notice_answered_by_a_compaction_is_history(self):
        """Real screen, Claude Code 2.1.354: the old notice stays above "Compacted"; a failed compaction leaves the session full."""
        rule = "\u2500" * 40
        box = "\n" + rule + "\n\u276f\xa0\n" + rule + "\n  bypass permissions on\n"
        old = "  \u23bf  Context limit reached \u00b7 /compact or /clear to continue\n\u276f /compact Keep: the open task\ngiven\n"
        done = old + "  \u23bf  Compacted (ctrl+o to see full summary)\n  \u23bf  Referenced file notes.md"
        self.assertEqual(self.c(done + box), "prompt")
        self.assertEqual(self.c(old + "  \u23bf  Error during compaction" + box), "ctxfull")
        self.assertEqual(self.c(done + "\n\u25cf Read(b.txt)\n" + old.splitlines()[0] + box), "ctxfull")  # full again later
        self.assertEqual(self.c(old.splitlines()[0] + "\n\u25cf Going on with the task." + box), "prompt")

    def test_a_running_compaction_is_working_even_if_the_notice_is_still_shown(self):
        self.assertEqual(self.c(NOTICE + "\nCompacting conversation\u2026 (esc to interrupt)\n\u276f\xa0\n"), "working")
        self.assertEqual(self.c(NOTICE + "\nCompacting conversation\u2026\n\u276f\xa0\n"), "working")


class Ctx(ProTestCase):
    def setUp(self):
        super().setUp()
        self.config({"ctx_settle_s": 1, "ctx_quiet_s": 1, "ctx_start_s": 8, "ctx_compact_timeout_s": 30})

    def session(self, name="alpha"):
        for p in glob.glob(os.path.join(self.home, "run", "sessions", "*.json")):
            rec = json.load(open(p))
            if rec.get("name") == name:
                return rec["session"]
        self.fail("no session for " + name)

    def fill(self, name="alpha"):
        open(os.path.join(self.fakedir, self.session(name) + ".fillctx"), "w").close()

    def row(self, name="alpha"):
        return [r for r in json.loads(self.ok("team", "--json").stdout) if r["name"] == name][0]

    def flog(self, prefix, name="alpha"):
        return [l for l in self.fake_log(self.session(name)) if l.startswith(prefix)]

    def tick_until(self, cond, timeout=40, what="condition"):
        def f():
            self.pro("pump")  # the pump is what rescues (every pros command and the background pump session run it)
            return cond()
        self.wait_until(f, timeout, what)

    def settle_open_task(self, name="alpha"):
        self.ok("send", name, "NOREPLY", "--task", "t-open")
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-open" and m["state"] == "injected"], 20, "task injected")
        self.wait_until(lambda: self.row(name)["state"] == "idle", 20, "idle again")


class State(Ctx):
    def test_team_shows_the_state_and_cause_and_never_ready(self):
        self.config({"ctx_settle_s": 600})  # observe: no rescue yet
        self.summon("alpha")
        self.fill()
        self.wait_until(lambda: self.row()["state"] == "ctxfull", 20, "ctxfull state")
        r = self.row()
        self.assertEqual(r["cause_color"], "blocked")
        self.assertEqual(r["cause"], "blocked: context full, being compacted")
        self.assertNotEqual(r["activity"], "ready")
        out = self.ok("team").stdout
        self.assertIn("ctxfull", out)
        tree = self.ok("team", "--tree", "--color", "never").stdout
        self.assertIn("blocked: context full, being compacted", tree)
        self.assertNotIn("ready: accepting input", tree)
        self.assertEqual(self.flog("COMPACT"), [])  # settle time not over: pros has typed nothing


class Rescue(Ctx):
    def test_pros_compacts_once_resumes_the_task_and_delivers_the_queue_after(self):
        self.summon("alpha")
        self.settle_open_task()
        self.fill()
        self.wait_until(lambda: self.row()["state"] == "ctxfull" or self.flog("COMPACT"), 20, "full")
        self.ok("send", "alpha", "ECHO later", "--task", "t-later")
        late = [m for m in self.msgs() if m["task"] == "t-later" and m["kind"] == "task"][0]
        self.assertEqual(late["state"], "queued")
        procs = [subprocess.Popen([sys.executable, PRO, "pump"], env=self.env, cwd=self.proj,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(4)]  # concurrent ticks
        for p in procs:
            p.wait(60)
        self.tick_until(lambda: [m for m in self.msgs() if m["task"] == "t-later" and m["kind"] == "task"][0]["state"] in ("injected", "answered"),
                        60, "queued task delivered after the compaction")
        for _ in range(3):
            self.pro("pump")  # repeat ticks do nothing new
        log = self.fake_log(self.session())
        self.assertEqual(len(self.flog("COMPACT")), 1, log)
        self.assertIn("/compact Keep:", self.flog("COMPACT")[0])
        self.assertEqual(self.flog("CTXREJECT"), [], log)  # nothing but /compact was ever typed into the full session
        typed = self.flog("TYPED")
        self.assertEqual(len(typed), 1, log)
        self.assertIn("context was compacted", typed[0])
        i_compact = next(i for i, l in enumerate(log) if l.startswith("COMPACT"))
        i_typed = next(i for i, l in enumerate(log) if l.startswith("TYPED"))
        i_later = next(i for i, l in enumerate(log) if l.startswith("ACT %s" % late["id"]))
        self.assertLess(i_compact, i_typed)
        self.assertLess(i_typed, i_later)  # the queued message came after the resume, never into the full session
        self.assertEqual(self.row()["state"], "idle")

    def test_no_resume_text_when_no_task_is_open(self):
        self.summon("alpha")
        self.fill()
        self.tick_until(lambda: self.flog("COMPACT"), 40, "compaction typed")
        self.tick_until(lambda: self.row()["state"] == "idle" and not self.flog("CTXREJECT"), 40, "idle again")
        for _ in range(3):
            self.pro("pump")
        self.assertEqual(self.flog("TYPED"), [])

    def test_a_session_that_compacts_itself_is_not_compacted_twice(self):
        self.config({"ctx_settle_s": 6, "ctx_quiet_s": 6})
        self.summon("alpha", env={"FAKE_CTX_SELF": "2"})
        self.fill()
        self.tick_until(lambda: self.flog("SELFCOMPACT"), 40, "self compaction")
        self.tick_until(lambda: self.row()["state"] == "idle", 40, "idle")
        for _ in range(4):
            self.pro("pump")
        self.assertEqual(self.flog("COMPACT"), [])
        self.assertEqual(self.flog("CTXREJECT"), [])

    def test_rescue_can_be_switched_off(self):
        self.config({"ctx_rescue": False})
        self.summon("alpha")
        self.fill()
        self.wait_until(lambda: self.row()["state"] == "ctxfull", 20, "ctxfull")
        for _ in range(3):
            self.pro("pump")
        self.assertEqual(self.flog("COMPACT"), [])
        self.assertIn("needs a person", self.row()["cause"])


class Failure(Ctx):
    def test_failed_compaction_is_named_once_and_not_retried(self):
        self.summon("alpha", env={"FAKE_CTX_COMPACT_FAIL": "1", "FAKE_CTX_COMPACT_S": "1"})
        self.settle_open_task()
        self.fill()
        self.tick_until(lambda: "compaction failed" in self.row()["cause"], 60, "failure shown")
        r = self.row()
        self.assertEqual(r["cause_color"], "blocked")
        self.assertEqual(r["cause"], "blocked: compaction failed, needs a person (pros attach alpha)")
        for _ in range(4):
            self.pro("pump")
        self.assertEqual(len(self.flog("COMPACT")), 1)
        self.assertEqual(self.flog("TYPED"), [])
        notes = [m for m in self.msgs() if m["kind"] == "note" and "context" in m["body"] and m["to"] == "user"]
        self.assertEqual(len(notes), 1, [m["body"] for m in notes])
        self.assertIn("pros attach alpha", notes[0]["body"])


class Wait(Ctx):
    def test_pending_wait_says_the_truth_while_pros_compacts(self):
        self.config({"ctx_settle_s": 600})
        self.summon("alpha")
        self.fill()
        self.wait_until(lambda: self.row()["state"] == "ctxfull", 20, "ctxfull")
        self.ok("send", "alpha", "ECHO x", "--task", "t-w")
        r = self.pro("wait", "t-w", "--timeout", "4")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("context limit", r.stdout)
        self.assertIn("being compacted", r.stdout)
        self.assertIn("context limit", r.stderr)  # the final: line says it too

    def test_wait_ends_with_5_when_a_person_is_needed(self):
        self.config({"ctx_rescue": False})
        self.summon("alpha")
        self.fill()
        self.wait_until(lambda: self.row()["state"] == "ctxfull", 20, "ctxfull")
        self.ok("send", "alpha", "ECHO x", "--task", "t-w")
        r = self.pro("wait", "t-w", "--timeout", "30")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("stuck:", r.stdout)
        self.assertIn("pros attach alpha", r.stdout)

    def test_wait_ends_with_5_after_a_failed_compaction(self):
        self.summon("alpha", env={"FAKE_CTX_COMPACT_FAIL": "1", "FAKE_CTX_COMPACT_S": "1"})
        self.fill()
        self.ok("send", "alpha", "ECHO x", "--task", "t-w")
        r = self.pro("wait", "t-w", "--timeout", "100")
        self.assertEqual(r.returncode, 5, r.stdout + r.stderr)
        self.assertIn("compaction failed", r.stdout)


if __name__ == "__main__":
    unittest.main()
