"""A command reads a message file once, and reads an unchanged one from the cache, never a stale one."""
import json
import os
import stat
import time
import unittest
from unittest import mock

from helpers import ProTestCase, load_pros, parallel


class MsgScan(ProTestCase):
    old_s = 0.0

    def setUp(self):
        super().setUp()
        self.m = load_pros(self.home)
        self.reads = []
        self.addCleanup(self.m.__dict__.clear)

    def fresh(self):
        """a new process: the module again, with every file it opens counted"""
        m = load_pros(self.home)
        real, reads = open, []

        def spy(path, *a, **k):
            if os.sep + "msgs" + os.sep in str(path):
                reads.append(os.path.basename(str(path)))
            return real(path, *a, **k)
        m.open = spy
        if self.old_s is not None and hasattr(m, "MSG_CACHE_OLD_S"):
            m.MSG_CACHE_OLD_S = self.old_s  # the files of a test are young
        return m, reads

    def put(self, n=1, old=True, **kw):
        out = []
        for i in range(n):
            x = dict(self.m.new_msg("a", "b", "t-%d" % i, "task", "a", ["a"], "body %d" % i, time.time() + 99), **kw)
            self.m.save_msg(x)
            out.append(x)
            if old:
                t = time.time() - 60
                os.utime(self.m.msg_path(x["id"]), (t, t))
        return out

    def cache(self):
        return self.m.run_dir("msgs-cache.json")

    def test_one_command_reads_each_file_once(self):
        self.put(5)
        m, reads = self.fresh()
        self.assertEqual([len(m.all_msgs()) for _ in range(4)], [5] * 4)
        self.assertEqual(len(reads), 5)

    def test_the_next_command_reads_none_of_the_unchanged(self):
        self.put(100)
        self.fresh()[0].all_msgs()
        m, reads = self.fresh()
        self.assertEqual(len(m.all_msgs()), 100)
        self.assertEqual(reads, [])

    def test_a_changed_message_is_seen_at_once_in_this_command_and_the_next(self):
        x = self.put(100)[40]
        a, b = self.fresh()[0], self.fresh()[0]
        a.all_msgs()
        b.all_msgs()
        for st in ("injected", "answered"):
            y = dict(x, state=st)
            b.save_msg(y)  # another process changes it
            for m in (a, b, self.fresh()[0]):
                self.assertEqual([q["state"] for q in m.all_msgs() if q["id"] == x["id"]], [st])

    def test_same_size_same_time_rewrite_is_seen(self):
        x = self.put(100, state="aaaa")[7]
        a = self.fresh()[0]
        a.all_msgs()
        p = self.m.msg_path(x["id"])
        was = os.stat(p)
        self.m.save_msg(dict(x, state="bbbb"))
        os.utime(p, ns=(was.st_atime_ns, was.st_mtime_ns))
        for m in (a, self.fresh()[0]):
            self.assertEqual([q["state"] for q in m.all_msgs() if q["id"] == x["id"]], ["bbbb"])

    def test_an_unchanged_folder_is_not_walked_again(self):
        self.put(5)
        t = time.time() - 60
        os.utime(self.m.run_dir("msgs"), (t, t))
        m, walks = self.fresh()[0], []
        real = os.scandir
        with mock.patch.object(m.os, "scandir", lambda d: walks.append(d) or real(d)):
            self.assertEqual([len(m.all_msgs()) for _ in range(6)], [5] * 6)
            self.assertEqual(len(walks), 1)
            self.m.save_msg(self.m.new_msg("a", "b", "t-new", "task", "a", ["a"], "x", time.time() + 99))
            self.assertEqual(len(m.all_msgs()), 6)

    def test_a_save_right_after_a_look_is_always_seen(self):
        x = self.put(1)[0]
        m = self.fresh()[0]
        for i in range(400):  # save and look many times inside one clock tick
            self.m.save_msg(dict(x, state="s%d" % i))
            self.assertEqual(m.all_msgs()[0]["state"], "s%d" % i)

    def test_a_folder_time_that_is_too_young_is_not_trusted(self):
        x = self.put(1)[0]
        m, d = self.fresh()[0], self.m.run_dir("msgs")
        m.MSG_STAMP_OLD_NS = 60 * 10 ** 9  # however slow the machine is, the folder's time is "young" here
        m.all_msgs()
        was = os.stat(d)
        self.m.save_msg(dict(x, state="late"))
        os.utime(d, ns=(was.st_atime_ns, was.st_mtime_ns))  # the same tick: the folder's time did not move
        self.assertEqual(m.all_msgs()[0]["state"], "late")

    def test_picking_by_field_equals_filtering_all(self):
        for to in ("b", "c"):
            for st in ("queued", "injected", "answered"):
                self.put(3, to=to, state=st)
        self.put(2, fo_start=True)
        m = self.fresh()[0]
        ids = lambda rows: [q["id"] for q in rows]  # noqa: E731
        every = m.all_msgs()
        self.assertEqual(ids(m.all_msgs(to="c", state=("queued", "injected"))), ids(q for q in every if q["to"] == "c" and q["state"] != "answered"))
        self.assertEqual(ids(m.all_msgs(fo_start=True)), ids(q for q in every if q.get("fo_start")))
        self.assertEqual(len(m.all_msgs(fo_start=True)), 2)
        m.all_msgs(to="c")[0]["state"] = "gone"
        self.assertNotIn("gone", [q["state"] for q in m.all_msgs()])

    def test_a_row_changed_by_the_caller_does_not_stay(self):
        self.put(3)
        m = self.fresh()[0]
        for q in m.all_msgs():
            q["state"] = "gone"
            q["chain"].append("x")
        for q in m.all_msgs():
            self.assertEqual((q["state"], q["chain"]), ("queued", ["a"]))

    def test_new_and_deleted(self):
        xs = self.put(100)
        m = self.fresh()[0]
        m.all_msgs()
        new = self.put(1)[0]
        os.unlink(self.m.msg_path(xs[0]["id"]))
        for q in (m, self.fresh()[0]):
            ids = {r["id"] for r in q.all_msgs()}
            self.assertIn(new["id"], ids)
            self.assertNotIn(xs[0]["id"], ids)

    def test_a_deleted_message_leaves_no_body_in_the_cache(self):
        x = self.put(100)[3]
        self.fresh()[0].all_msgs()
        self.assertIn("body 3", self.cache().read_text())
        os.unlink(self.m.msg_path(x["id"]))
        self.fresh()[0].all_msgs()
        self.assertNotIn(x["id"], self.cache().read_text())

    def test_prune_leaves_no_pruned_body(self):
        old = time.time() - 90 * 86400
        self.put(100, state="answered", created=old)
        self.fresh()[0].all_msgs()
        self.assertIn("body", self.cache().read_text())
        self.assertEqual(self.fresh()[0].prune_msgs(30), 100)
        self.assertFalse(self.cache().exists() and "body" in self.cache().read_text())

    def test_the_cache_is_private(self):
        self.put(100)
        self.fresh()[0].all_msgs()
        self.assertEqual(stat.S_IMODE(os.stat(self.cache()).st_mode), 0o600)

    def test_a_young_file_is_not_put_in_the_cache(self):
        self.put(100)
        time.sleep(2.1)
        y = self.put(1, old=False)[0]
        self.old_s = None
        self.fresh()[0].all_msgs()
        text = self.cache().read_text()
        self.assertIn("body 99", text)
        self.assertNotIn(y["id"], text)

    def test_a_broken_cache_is_ignored(self):
        self.put(70)
        self.fresh()[0].all_msgs()
        good = self.cache().read_text()
        for bad in ("", "{", "[]", '{"v": 1}', '{"v": 1, "rows": {"m-x.json": 5}}', '{"v": 1, "rows": []}', good.replace('"v":1', '"v":0')):
            self.cache().write_text(bad)
            self.assertEqual(len(self.fresh()[0].all_msgs()), 70, bad[:40])

    def test_no_cache_dir_write_is_no_error(self):
        self.put(70)
        self.cache().mkdir()  # it cannot be written
        self.assertEqual(len(self.fresh()[0].all_msgs()), 70)

    def test_a_broken_message_file_is_skipped(self):
        self.put(2)
        (self.m.run_dir("msgs") / "m-bad.json").write_text("{")
        (self.m.run_dir("msgs") / ".m-tmp.json.1.tmp").write_text("{}")
        self.assertEqual(len(self.fresh()[0].all_msgs()), 2)

    def test_many_processes_at_once(self):
        self.put(200)
        out = parallel([lambda: self.ok("inbox", as_pro="b").stdout.splitlines()[0]] * 6)
        self.assertEqual(out, ["inbox for b: 200 unread"] * 6)
        json.loads(self.cache().read_text())
        self.assertEqual([f for f in os.listdir(self.m.run_dir()) if f.endswith(".tmp")], [])

    def test_waits_that_run_at_once_share_one_pass(self):
        made = []
        waits = [self.fresh()[0] for _ in range(4)]
        for m in waits:
            m.pump = lambda: made.append(1)
        self.assertEqual([m.pump_shared() for m in waits], [True, False, False, False])
        stamp = waits[0].run_dir("wait-pump.stamp")
        old = os.path.getmtime(stamp) - 2.1
        os.utime(stamp, (old, old))
        self.assertTrue(waits[3].pump_shared())  # the one that made it may be gone: the next takes over
        os.utime(stamp, (old + 9999, old + 9999))
        self.assertTrue(waits[1].pump_shared())  # a clock that was set back never stops the passes
        self.assertEqual(len(made), 3)


if __name__ == "__main__":
    unittest.main()
