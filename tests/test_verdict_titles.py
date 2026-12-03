"""What a verdict was about: the messages are walked once, not twice per verdict of each professional (seconds with thousands kept)."""
import unittest

from helpers import ProTestCase, load_pros


def old_verdict_text(m, v, ms):  # as it was before
    title = next((m.task_title(ms, x["to"], v["task"]) for x in ms if x["task"] == v.get("task") and x["kind"] == "task"), "") if v.get("task") else ""
    return " ".join(x for x in (v.get("kind", ""), v.get("note", ""), v.get("task", ""), title) if x)


class Walked(list):
    walks = 0

    def __iter__(self):
        Walked.walks += 1
        return super().__iter__()


class VerdictTitles(ProTestCase):
    def setUp(self):
        super().setUp()
        self.m = load_pros(self.home)
        self.addCleanup(self.m.__dict__.clear)

    def ms(self):
        def row(to, task, kind, body):
            return {"to": to, "task": task, "kind": kind, "body": body}
        return [row("alpha", "t-1", "task", "first words\nmore"), row("beta", "t-1", "task", "for another"), row("user", "t-1", "reply", "an answer"),
                row("alpha", "t-1", "task", "\n newer words "), row("user", "t-2", "reply", "answer alone"), row("alpha", "t-3", "task", "x" * 300), row("beta", "t-4", "task", "  \n"),
                row("alpha", "", "task", "no id")]

    def test_the_same_words_as_before(self):
        ms = self.ms()
        titles = self.m.verdict_titles(ms)
        for task in ("t-1", "t-2", "t-3", "t-4", "t-9", "", None):
            v = {"task": task, "note": "why", "kind": "docs"}
            self.assertEqual(self.m.verdict_text(v, titles), old_verdict_text(self.m, v, ms), task)
        self.assertEqual(self.m.verdict_text({"task": "t-1"}, titles), "t-1 newer words")

    def test_the_messages_are_walked_once(self):
        ms, Walked.walks = Walked(self.ms() * 20), 0
        self.m.verdicts = lambda name: [{"rating": "good", "task": "t-%d" % (i % 5), "note": "n%d" % i} for i in range(40)]
        titles = self.m.verdict_titles(ms)
        for name in ("alpha", "beta", "gamma"):
            self.m.strengths(name, titles)
            self.m.pick_standing(name, "docs", titles)
        self.assertEqual(Walked.walks, 1)

    def test_team_and_inbox_ask_for_the_messages_once(self):
        m, n = self.m, [0]
        real = m.all_msgs
        m.all_msgs = lambda: n.__setitem__(0, n[0] + 1) or real()
        m.sessions, m.is_pro = lambda: [], lambda: False
        m.adhoc_rows = lambda: [{"name": "a", "scope": "adhoc", "task": "t-1", "title": ""}]
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            m.cmd_team(type("A", (), {"json": True})())
            team, n[0] = n[0], 0
            m.cmd_inbox(type("A", (), {})())
        self.assertEqual((team, n[0]), (1, 1))


if __name__ == "__main__":
    unittest.main()
