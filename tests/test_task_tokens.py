"""Tokens per task in `pros audit-trail` (unit D700): what an agent spent on each task, from the moment it reached the agent to its
reply, kinds apart, each assistant message once.  Fixture: messages and history rows written directly, transcripts under the
test's own HOME.  Every case here fails on the code before the change (no `tokens` field)."""
import json
import os
import sys
import time
import unittest

from helpers import ProTestCase
from test_v094 import Fixture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "plugins", "professionals", "lib"))
from pros_audit import tasktokens as TT  # noqa: E402


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % int(round((t % 1) * 1000) % 1000)


def line(t, mid, i=0, o=0, w=0, r=0, req=None):
    return {"type": "assistant", "timestamp": iso(t), "requestId": req or "rq-" + mid, "message": {"id": mid, "role": "assistant", "content": [], "usage": {
        "input_tokens": i, "output_tokens": o, "cache_creation_input_tokens": w, "cache_read_input_tokens": r}}}


class Tokens(Fixture):
    def setUp(self):
        super().setUp()
        self.t0 = float(int(time.time() - 3600))

    def transcript(self, sid, rows):
        d = os.path.join(self.fakehome, ".claude", "projects", "proj")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, sid + ".jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def session(self, name, sid, start, end=None, harness="claude", **kw):
        self.hist(name, dict({"ev": "start", "id": sid, "t": start, "harness": harness}, **kw))
        if end:
            self.hist(name, {"ev": "end", "id": sid, "t": end, "reason": "done"})

    def trail(self, name="alpha", *extra):
        d = json.loads(self.ok("audit-trail", name, "--json", *extra).stdout)
        return {r["task"]: r for r in d["tasks"]}

    def ask(self, name, task, at, took, reply=True, **kw):
        q = self.msg("user", name, task, "task", "do " + task, at, injected_at=at + 1, answered_at=at + took if reply else None,
                     state=kw.pop("state", "answered" if reply else "injected"), **kw)
        if reply:
            self.msg(name, "user", task, "reply", "ok " + task, at + took, parent=q["id"], state="queued")
        return q


class PerTask(Tokens):
    def test_kinds_apart_each_message_once_and_only_inside_the_task(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.ask("alpha", "t-a", t, 100)
        self.ask("alpha", "t-b", t + 200, 100)
        self.transcript("sid-1", [
            line(t - 50, "before", i=1000, o=1000),
            line(t + 10, "m1", i=10, o=20, w=30, r=400),
            line(t + 11, "m1", i=10, o=20, w=30, r=400),  # the same message on a second line
            line(t + 50, "m2", i=1, o=2, w=3, r=4),
            line(t + 150, "gap", o=555),                    # between the tasks: nobody's
            line(t + 250, "m3", o=7, r=70)])
        rows = self.trail()
        a, b = rows["t-a"]["tokens"], rows["t-b"]["tokens"]
        self.assertEqual((a["input"], a["cache_write"], a["cache_read"], a["output"], a["total"]), (11, 33, 404, 22, 470))
        self.assertTrue(a["known"] and not a["open"] and a["shared"] is None)
        self.assertEqual((b["output"], b["cache_read"], b["total"]), (7, 70, 77))

    def test_text_shows_output_and_total(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.ask("alpha", "t-a", t, 100)
        self.transcript("sid-1", [line(t + 10, "m1", i=10, o=2500, w=30, r=400000)])
        out = self.ok("audit-trail", "alpha").stdout
        self.assertIn("tokens: 2.5k output, 402.5k total", out)

    def test_open_task_counts_so_far_and_is_marked(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.ask("alpha", "t-open", t, 0, reply=False)
        self.transcript("sid-1", [line(t + 10, "m1", o=5), line(t + 20, "m2", o=6)])
        r = self.trail()["t-open"]["tokens"]
        self.assertEqual((r["output"], r["open"], r["known"]), (11, True, True))
        self.assertIn("so far (task open)", self.ok("audit-trail", "alpha").stdout)

    def test_message_received_mid_task_is_inside_the_window(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        q = self.ask("alpha", "t-a", t, 300)
        self.msg("user", "alpha", "t-a", "note", "one more thing", t + 100, injected_at=t + 101)
        self.transcript("sid-1", [line(t + 50, "m1", o=1), line(t + 120, "m2", o=2), line(t + 290, "m3", o=4)])
        self.assertEqual(self.trail()["t-a"]["tokens"]["output"], 7)
        self.assertEqual(q["task"], "t-a")

    def test_overlapping_tasks_are_never_counted_twice(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.ask("alpha", "t-a", t, 200)
        self.ask("alpha", "t-b", t + 100, 200)
        self.transcript("sid-1", [line(t + 10, "m1", o=1), line(t + 150, "m2", o=20), line(t + 250, "m3", o=300)])
        rows = self.trail()
        a, b = rows["t-a"]["tokens"], rows["t-b"]["tokens"]
        self.assertEqual((a["output"], b["output"]), (1, 300))
        self.assertEqual(a["shared"], {"with": ["t-b"], "output": 20, "total": 20})
        self.assertEqual(b["shared"]["with"], ["t-a"])
        self.assertIn("split not possible", self.ok("audit-trail", "alpha").stdout)

    def test_restart_new_session_and_resumed_copy_of_old_history(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100, end=t + 120)
        self.session("alpha", "sid-2", t + 125, resumed_from="sid-1")
        self.ask("alpha", "t-a", t, 300)
        old = [line(t + 10, "m1", o=1), line(t + 100, "m2", o=2)]
        self.transcript("sid-1", old)
        self.transcript("sid-2", old + [line(t + 200, "m3", o=4)])  # a restarted session copies the old history
        self.assertEqual(self.trail()["t-a"]["tokens"]["output"], 7)

    def test_missing_transcript_is_not_known_never_zero(self):
        t = self.t0
        self.session("alpha", "sid-gone", t - 100)
        self.ask("alpha", "t-a", t, 100)
        k = self.trail()["t-a"]["tokens"]
        self.assertFalse(k["known"])
        self.assertIsNone(k["total"])
        self.assertIsNone(k["output"])
        self.assertIn("not known", self.ok("audit-trail", "alpha").stdout)

    def test_other_harness_is_not_known(self):
        t = self.t0
        self.session("alpha", "sid-pi", t - 100, harness="pi-rpc")
        self.ask("alpha", "t-a", t, 100)
        k = self.trail()["t-a"]["tokens"]
        self.assertFalse(k["known"])
        self.assertIn("pi-rpc", k["reason"])

    def test_one_of_two_transcripts_missing_is_partial(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100, end=t + 50)
        self.session("alpha", "sid-lost", t + 60)
        self.ask("alpha", "t-a", t, 100)
        self.transcript("sid-1", [line(t + 10, "m1", o=9)])
        k = self.trail()["t-a"]["tokens"]
        self.assertEqual((k["output"], k["partial"]), (9, True))

    def test_helper_tokens_belong_to_the_helper_task_and_are_shown_apart(self):
        t = self.t0
        self.session("alpha", "sid-a", t - 100)
        self.session("beta", "sid-b", t - 100)
        q = self.ask("alpha", "t-a", t, 300)
        self.msg("alpha", "beta", "t-h", "task", "help", t + 50, injected_at=t + 51, answered_at=t + 150, parent=q["id"], state="answered")
        self.msg("beta", "alpha", "t-h", "reply", "done", t + 150, state="queued")
        self.transcript("sid-a", [line(t + 10, "a1", o=5), line(t + 100, "a2", o=999)])
        self.transcript("sid-b", [line(t + 60, "b1", o=40, r=100), line(t + 400, "late", o=1)])
        k = self.trail()["t-a"]["tokens"]
        self.assertEqual(k["output"], 1004)  # the helper's tokens are in the helper's file, not here
        self.assertEqual(k["helpers"]["tasks"], [{"pro": "beta", "task": "t-h", "total": 140, "output": 40, "open": False}])
        self.assertEqual(k["helpers"]["total"], 140)
        self.assertEqual(self.trail("beta")["t-h"]["tokens"]["total"], 140)

    def test_task_not_delivered_yet_is_not_known(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.msg("user", "alpha", "t-q", "task", "wait", t, state="queued")
        self.transcript("sid-1", [line(t + 5, "m1", o=3)])
        k = self.trail()["t-q"]["tokens"]
        self.assertFalse(k["known"])
        self.assertIn("not delivered", k["reason"])


class Review(Tokens):
    def test_numbers_do_not_depend_on_since(self):
        n = float(int(time.time()))
        self.session("alpha", "sid-1", n - 9000)
        self.ask("alpha", "t-old", n - 5400, 4400)       # asked 90 min ago, runs until 16 min ago
        self.ask("alpha", "t-new", n - 3000, 100)        # asked 50 min ago, inside the old one
        self.transcript("sid-1", [line(n - 4000, "o1", o=1), line(n - 2950, "x1", o=20), line(n - 2000, "o2", o=300)])
        wide = self.trail()
        short = self.trail("alpha", "--since", "1h")
        self.assertNotIn("t-old", short)
        self.assertEqual(wide["t-new"]["tokens"], short["t-new"]["tokens"])
        self.assertEqual(short["t-new"]["tokens"]["shared"]["with"], ["t-old"])
        self.assertEqual(short["t-new"]["tokens"]["output"], 0)
        self.assertEqual(short["t-new"]["tokens"]["shared"]["output"], 20)

    def test_helper_cut_is_taken_over_all_rows(self):
        t = self.t0
        self.session("alpha", "sid-a", t - 100)
        self.session("beta", "sid-b", t - 100)
        p1 = self.ask("alpha", "t-p1", t, 1000)
        p2 = self.ask("alpha", "t-p2", t + 100, 300)
        self.msg("alpha", "beta", "t-h1", "task", "h1", t + 500, injected_at=t + 501, answered_at=t + 600, parent=p1["id"], state="answered")
        self.msg("beta", "alpha", "t-h1", "reply", "d", t + 600, state="queued")
        self.msg("alpha", "beta", "t-h2", "task", "h2", t + 200, injected_at=t + 201, answered_at=t + 300, parent=p2["id"], state="answered")
        self.msg("beta", "alpha", "t-h2", "reply", "d", t + 300, state="queued")
        self.transcript("sid-a", [line(t + 10, "a1", o=1)])
        self.transcript("sid-b", [line(t + 250, "b1", o=40), line(t + 550, "b2", o=60)])
        rows = self.trail()
        self.assertEqual(rows["t-p1"]["tokens"]["helpers"]["total"], 60)
        self.assertEqual(rows["t-p2"]["tokens"]["helpers"]["total"], 40)


class ReadOnlyAndBisect(Tokens):
    def snapshot(self):
        out = {}
        for base in (self.home, self.fakehome):
            for dp, _dn, fn in os.walk(base):
                for f in fn:
                    p = os.path.join(dp, f)
                    st = os.stat(p)
                    out[p] = (st.st_size, st.st_mtime_ns)
        return out

    def test_audit_trail_writes_nothing(self):
        t = self.t0
        self.session("alpha", "sid-1", t - 100)
        self.ask("alpha", "t-a", t, 100)
        self.transcript("sid-1", [line(t + 10, "m1", o=1)])
        self.ok("audit-trail", "alpha", "--json")  # the first run may make the run dir; the second must change nothing
        before = self.snapshot()
        self.ok("audit-trail", "alpha")
        self.ok("audit-trail", "alpha", "--json")
        self.assertEqual(self.snapshot(), before)

    def big(self, n=60000):
        p = os.path.join(self.tmp, "big.jsonl")
        with open(p, "w") as f:
            for k in range(n):
                f.write(json.dumps(line(self.t0 + k, "id%d" % k, o=1, req="r%d" % k)) + "\n")
                if k % 3 == 0:
                    f.write(json.dumps({"type": "user", "timestamp": iso(self.t0 + k + 0.5), "message": {"content": "x" * 300}}) + "\n")
        return p

    def test_window_read_matches_a_full_read_and_skips_the_rest(self):
        p = self.big()
        for a, b in ((100, 160), (0, 5), (59990, 70000), (30000, 30000.4)):
            got = TT.read_window(p, self.t0 + a, self.t0 + b, set())
            want = [k for k in range(60000) if self.t0 + a <= self.t0 + k <= self.t0 + b]
            self.assertEqual(len(got), len(want), (a, b))
        reads = []
        real = open

        def counting(path, mode="r", *x, **k):
            f = real(path, mode, *x, **k)
            if str(path) == p:
                orig = f.readline
                f.readline = lambda *a: (reads.append(1), orig(*a))[1]
            return f
        TT.open = counting
        try:
            TT.read_window(p, self.t0 + 30000, self.t0 + 30010, set())
        finally:
            del TT.open
        self.assertLess(len(reads), 6000)  # a window of 10 s in a 60000-line file reads thousands of lines at most, not all 80000


if __name__ == "__main__":
    unittest.main()
