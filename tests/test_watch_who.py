"""The watch box "who is here": made-up team rows in, readable columns out.  No tmux and no live session."""
import os
import re
import tempfile
import time
import unittest

from helpers import load_pros

ANSI = re.compile(r"\033\[[0-9;]*m")


def plain(s):
    return ANSI.sub("", s)


def ten_agents():
    """Ten made-up team --json rows: stuck, working, waiting and free, with titles, waiting_on and command-like causes."""
    return [
        {"name": "docs-lead", "activity": "working", "state": "busy", "cause_color": "working",
         "cause": "command: python3 -m unittest discover -s tests", "title": "Step: second.",
         "task": "t-aa11bb22", "waiting_on": [], "summoner": "user", "bg": 0, "helpers": 0,
         "job_line": "writes a short README for the watch box", "description": "writes operator notes"},
        {"name": "linux-ops", "activity": "stuck", "state": "stuck", "cause_color": "stuck",
         "cause": "stuck: no progress", "title": "Lead, 23 December, 23:40.",
         "task": "t-6e0e9de5", "waiting_on": [], "summoner": "user", "bg": 0, "helpers": 0,
         "job_line": "hardens the backup timer and its service", "description": "hardens Linux services"},
        {"name": "reviewer", "activity": "working", "state": "busy", "cause_color": "waiting",
         "cause": "waiting on docs-lead (task t-aa11bb22, 1m)", "title": "Reading: very good, it is in the list for the morning.",
         "task": "t-cc33dd44", "waiting_on": [{"to": "docs-lead", "task": "t-aa11bb22", "age_s": 60, "state": "injected"}],
         "summoner": "user", "bg": 0, "helpers": 0,
         "job_line": "reviews the layout of the who is here box", "description": "reviews layouts"},
        {"name": "voice-eng", "activity": "ready", "state": "idle", "cause_color": "ready",
         "cause": "ready: accepting input", "title": "", "task": "", "waiting_on": [], "summoner": "user",
         "bg": 0, "helpers": 0, "description": "tunes end-of-turn for voice agents"},
        {"name": "researcher", "activity": "working", "state": "busy", "cause_color": "working",
         "cause": "Read notes.md", "title": "Find public sources on terminal layout for operators",
         "task": "t-ee55ff66", "waiting_on": [], "summoner": "docs-lead", "bg": 0, "helpers": 0,
         "job_line": "finds public sources on terminal layout for operators of a night watch",
         "description": "finds public sources"},
        {"name": "smith", "activity": "needs approval", "state": "dialog", "cause_color": "blocked",
         "cause": "blocked on a person: a dialog (pros attach smith)", "title": "Create a professional that audits unit files",
         "task": "t-11223344", "waiting_on": [], "summoner": "user", "bg": 0, "helpers": 0,
         "description": "creates new professionals"},
        {"name": "ops-helper", "activity": "waiting", "state": "idle", "cause_color": "background",
         "cause": "turn over; 1 background job running", "title": "Watch the journal of the backup timer",
         "task": "t-55667788", "waiting_on": [], "summoner": "linux-ops", "bg": 1, "helpers": 0,
         "job_line": "watches the journal of the backup timer", "description": "watches journals"},
        {"name": "scout", "activity": "ready", "state": "idle", "cause_color": "ready",
         "cause": "ready: accepting input", "title": "", "task": "", "waiting_on": [], "summoner": "user",
         "bg": 0, "helpers": 0},
        {"name": "editor", "activity": "working", "state": "busy", "cause_color": "working",
         "cause": "thinking", "title": "Tighten the wording of the operator note",
         "task": "t-99aabbcc", "waiting_on": [], "summoner": "user", "bg": 0, "helpers": 0,
         "description": "tightens the wording of operator notes"},
        {"name": "planner", "activity": "ready", "state": "idle", "cause_color": "waiting",
         "cause": "accepting input; waiting on reviewer (task t-cc33dd44, 20s)", "title": "Plan the next watch layout change",
         "task": "t-ddeeff00",
         "waiting_on": [{"to": "reviewer", "task": "t-cc33dd44", "age_s": 20, "state": "injected"},
                        {"to": "docs-lead", "task": "t-aa11bb22", "age_s": 30, "state": "injected"},
                        {"to": "linux-ops", "task": "t-6e0e9de5", "age_s": 40, "state": "injected"}],
         "summoner": "user", "bg": 0, "helpers": 0,
         "job_line": "plans the next watch layout change", "description": "plans the next change"},
    ]


class WatchWhoLines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="watchwho-")
        cls.mod = load_pros(os.path.join(cls.tmp, "home"))

    def lines(self, width, height, rows=None, color=False):
        return self.mod.watch_who_lines(ten_agents() if rows is None else rows, width, height, color=color)

    def visible(self, width, height, rows=None, color=False):
        return [plain(ln) for ln in self.lines(width, height, rows, color=color)]

    def agent_rows(self, out):
        """First line of each agent: name at column 0, not an indented wrap."""
        return [ln for ln in out if ln and not ln.startswith(" ") and not ln.startswith("+")]

    def test_looking_before_the_first_answer(self):
        self.assertEqual(self.mod.watch_who_lines(None, 69, 16), ["looking who is live ..."])

    def test_nobody_live(self):
        self.assertEqual(self.mod.watch_who_lines([], 69, 16), ["nobody is live"])

    def test_three_columns_stuck_first_plain_words(self):
        out = self.visible(100, 16)
        rows = self.agent_rows(out)
        self.assertEqual(len(rows), 10, out)
        names = [ln.split()[0] for ln in rows]
        self.assertEqual(names[:2], ["linux-ops", "smith"], names)  # stuck, then blocked as stuck
        text = "\n".join(out)
        self.assertIn("hardens the backup timer", text)
        self.assertIn("waits for docs-lead", text)
        self.assertIn("waits for 3:", text)
        self.assertNotIn("Step: second", text)
        self.assertNotIn("Lead, 23 December", text)
        self.assertNotIn("Reading: very good", text)
        self.assertNotIn("Find public sources on terminal layout", text)
        self.assertNotIn("called by", text)
        self.assertNotIn("command:", text)
        self.assertNotIn("t-6e0e9de5", text)
        self.assertNotIn("t-aa11bb22", text)
        self.assertNotRegex(text, r"t-[0-9a-f]{6,}")
        self.assertNotIn("python3", text)
        self.assertNotIn("unittest", text)
        # name, state and job stand in three columns: each field starts at the same place
        starts = []
        for ln in rows:
            name = ln.split()[0]
            rest = ln[len(name):]
            state_at = len(name) + (len(rest) - len(rest.lstrip()))
            after_state = ln[state_at:].split(None, 1)
            self.assertTrue(after_state, ln)
            state = after_state[0]
            if ln[state_at:].startswith("working, with"):
                state = " ".join(ln[state_at:].split()[:3])  # "working, with N"
                if len(ln[state_at:].split()) > 3:
                    state = " ".join(ln[state_at:].split()[:4]) if ln[state_at:].split()[3] in ("helper", "helpers") else state
            job_at = ln.find(state, state_at) + len(state)
            job_at += len(ln[job_at:]) - len(ln[job_at:].lstrip())
            starts.append((0, state_at, job_at if job_at < len(ln) else None))
        state_cols = {s[1] for s in starts}
        job_cols = {s[2] for s in starts if s[2] is not None}
        self.assertEqual(len(state_cols), 1, starts)
        self.assertEqual(len(job_cols), 1, starts)

    def test_own_command_or_helpers_is_working_not_waiting(self):
        out = "\n".join(self.visible(100, 16))
        # ops-helper: turn over, its own command still runs
        helper = [ln for ln in self.agent_rows(self.visible(100, 16)) if ln.startswith("ops-helper")][0]
        self.assertIn("working", helper)
        self.assertNotRegex(helper, r"\bwaiting\b")
        # reviewer: in a turn, helpers work for it
        rev = [ln for ln in self.agent_rows(self.visible(100, 16)) if ln.startswith("reviewer")][0]
        self.assertIn("working, with 1 helper", rev)
        # planner: turn over, can only go on when reviewer answers
        plan = [ln for ln in self.agent_rows(self.visible(100, 16)) if ln.startswith("planner")][0]
        self.assertRegex(plan, r"\bwaiting\b")
        self.assertLess(plan.find("plans the next watch"), plan.find("waits for 3:"))
        self.assertIn("working, with 4 helpers", self.mod.watch_state_word({
            "activity": "working", "state": "busy", "cause_color": "working",
            "waiting_on": [{"to": "a"}, {"to": "b"}, {"to": "c"}, {"to": "d"}], "bg": 0, "helpers": 0}))
        self.assertNotIn("waiting", out.split("ops-helper", 1)[1].split("\n", 1)[0])

    def test_job_is_own_line_then_named_job_then_description_never_message_text(self):
        now = time.time()
        rows = [
            {"name": "alpha", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Step: second.",
             "task": "t-aaa111", "waiting_on": [], "now_line": "one sign-in for all containers: works with a made-up login",
             "now_line_at": now, "job_line": "makes the single sign-in for all containers", "job_at": now - 10,
             "description": "builds container sign-in", "bg": 0, "helpers": 0},
            {"name": "beta", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Lead, 23 December, 23:40.",
             "task": "t-bbb222", "waiting_on": [], "job_line": "writes the reception notes for the restart",
             "job_at": now, "description": "leads a release", "bg": 0, "helpers": 0},
            {"name": "gamma", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Reading: very good, it is in the list for the morning.",
             "task": "t-ccc333", "waiting_on": [], "description": "builds the sign-in for the containers",
             "bg": 0, "helpers": 0},
            {"name": "delta", "activity": "ready", "state": "idle", "cause_color": "ready",
             "title": "", "task": "", "waiting_on": [], "bg": 0, "helpers": 0},
            {"name": "epsilon", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Old title of the task", "task": "t-eee555", "waiting_on": [],
             "now_line": "trying the sign-in after a restart", "now_line_at": now - 40 * 60,
             "job_line": "makes the single sign-in for all containers", "job_at": now - 50 * 60,
             "bg": 0, "helpers": 0},
            {"name": "zeta", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Step: second.", "task": "t-zzz666", "waiting_on": [],
             "now_line": "old line from the last task", "now_line_at": now - 20,
             "job_line": "writes the night watch of who is live", "job_at": now,
             "bg": 0, "helpers": 0},
        ]
        text = "\n".join(self.visible(120, 16, rows))
        self.assertIn("one sign-in for all containers", text)
        self.assertIn("writes the reception notes for the restart", text)
        self.assertIn("builds the sign-in for the containers", text)
        self.assertIn("has not said what it does", text)
        self.assertIn("(40 min ago)", text)
        self.assertIn("trying the sign-in after a restart", text)
        self.assertIn("writes the night watch of who is live", text)  # now is older than the new task
        self.assertNotIn("old line from the last task", text)
        self.assertNotIn("Step: second", text)
        self.assertNotIn("Lead, 23 December", text)
        self.assertNotIn("Reading: very good", text)
        self.assertNotIn("Old title of the task", text)

    def test_job_wraps_to_an_indented_second_line_when_there_is_room(self):
        rows = [
            {"name": "researcher", "activity": "working", "state": "busy", "cause_color": "working",
             "title": "Step: second.",
             "job_line": "Find public sources on terminal layout for operators of a night watch",
             "task": "t-ee55ff66", "waiting_on": [], "bg": 0, "helpers": 0},
        ]
        wide = self.visible(100, 16, rows)
        self.assertEqual(len(self.agent_rows(wide)), 1, wide)
        narrow = self.visible(69, 16, rows)
        self.assertGreaterEqual(len(narrow), 2, narrow)
        self.assertTrue(narrow[0].startswith("researcher"), narrow)
        self.assertTrue(narrow[1].startswith(" "), narrow)  # job continues, indented
        job_at = narrow[0].find("Find")
        self.assertGreater(job_at, 0, narrow)
        self.assertEqual(len(narrow[1]) - len(narrow[1].lstrip()), job_at, narrow)
        self.assertIn("operators", " ".join(narrow))
        self.assertNotIn("Step: second", " ".join(narrow))
        cramped = self.visible(69, 1, rows)
        self.assertEqual(len(cramped), 1, cramped)  # no room in the height: one line, cut on a word
        self.assertLessEqual(len(cramped[0]), 69, cramped)

    def test_fits_100_and_69_and_cuts_on_a_word(self):
        for width, height in ((100, 16), (69, 16), (40, 16)):
            out = self.visible(width, height)
            self.assertLessEqual(len(out), height, out)
            names = [ln.split()[0] for ln in out if ln and not ln.startswith(" ") and not ln.startswith("+")]
            self.assertEqual(len(names), 10, out)  # every agent stays visible; wrap only if a line is left
            for ln in out:
                self.assertLessEqual(len(ln), width, ln)
                self.assertFalse(ln.endswith("-"), ln)
            text = " ".join(out)
            self.assertNotIn("layou ", text + " ")
            for ln in out:
                last = ln.split()[-1] if ln.split() else ""
                self.assertNotEqual(last, "layo", ln)
                self.assertFalse(last.endswith("layou"), ln)
            # a wait-for name is never cut in the middle
            joined = " ".join(out)
            for name in ("docs-lead", "reviewer", "linux-ops"):
                if "waits for" in joined:
                    self.assertNotIn(name[:-1] + " ", joined.replace(name, ""))

    def test_state_keeps_the_colours_pros_team_uses(self):
        raw = self.lines(100, 16, color=True)
        text = "\n".join(raw)
        self.assertIn(self.mod.TREE_COLORS["stuck"], text)
        self.assertIn(self.mod.TREE_COLORS["working"], text)
        self.assertIn(self.mod.TREE_COLORS["waiting"], text)
        self.assertIn(self.mod.TREE_COLORS["ready"], text)
        vis = [plain(ln) for ln in raw]
        for ln in vis:
            self.assertLessEqual(len(ln), 100, ln)


class NewTaskText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="watchwho-")
        cls.mod = load_pros(os.path.join(cls.tmp, "home"))

    def test_each_new_task_asks_for_pros_now(self):
        m = self.mod.new_msg("user", "alpha", "t-1", "task", "user", ["alpha"], "do the work", time.time() + 60)
        text = self.mod.render(m)
        self.assertIn("pros now", text)
        self.assertRegex(text, r"(?i)when (it|you) begin")
        self.assertRegex(text.lower(), r"step further|further")


if __name__ == "__main__":
    unittest.main()
