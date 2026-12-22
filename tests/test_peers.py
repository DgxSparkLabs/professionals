"""Professionals on other machines: peers.json, the waiting queue with its retries, and `pros receive`.  Two homes, a fake ssh between them."""
import json
import os
import subprocess
import sys
import time
import unittest
from helpers import *

SSH = os.path.join(HERE, "fake_ssh.py")


class Side(ProTestCase):
    """One home; the test below holds two of them."""

    def runTest(self):
        pass


class Peers(unittest.TestCase):
    def setUp(self):
        self.net = tempfile.mkdtemp(prefix="protest-net-")
        self.addCleanup(shutil.rmtree, self.net, True)
        self.a, self.b = self.side("writer", "tester"), self.side("tester", "writer")

    def side(self, name, other):
        s = Side()
        s.setUp()
        self.addCleanup(s.doCleanups)
        s.name = name
        s.env.update(FAKE_NET=self.net, PRO_SSH_BIN="%s %s" % (sys.executable, SSH))
        s.ok("add", s.make_folder(name))
        with open(os.path.join(s.home, "peers.json"), "w") as f:
            json.dump({other: {"host": other + ".example", "port": 2222, "key": "/k", "user": "me", "desc": "The other one"}}, f)
        s.net = {"env": {k: v for k, v in s.env.items() if k.startswith(("PRO_", "FAKE_")) or k == "HOME"}, "from": other, "mode": ""}
        self.link(s)
        return s

    def link(self, s, mode=""):
        s.net["mode"] = mode
        with open(os.path.join(self.net, s.name + ".example.json"), "w") as f:
            json.dump(s.net, f)

    def retry_now(self, s):
        for f in os.listdir(os.path.join(s.home, "run", "away")):
            os.unlink(os.path.join(s.home, "run", "away", f))
        s.ok("pump", "--away")
        s.ok("pump")

    def tasks(self, s):
        return [m for m in s.msgs() if m["kind"] == "task"]

    def give(self, s, w, frm=None):
        r = s.ok("receive", "--from", frm or s.net["from"], input=json.dumps(w))
        return json.loads(r.stdout)

    def wire(self, **kw):
        return dict({"id": "m-0123456789", "task": "t-1", "kind": "task", "body": "ECHO x", "from": "writer", "to": "tester",
                     "reply_to": "writer", "chain": ["writer", "tester@"], "deadline_s": 60}, **kw)

    def test_task_starts_the_sleeping_one_and_its_answer_comes_back(self):
        r = self.a.ok("send", "tester", "ECHO done over there")
        self.assertIn("status=delivered", r.stdout)
        w = self.a.ok("wait", self.a.task_of(r.stdout), "--timeout", "40")
        self.assertIn("done over there", w.stdout)
        self.assertIn("from=tester to=user", w.stdout)
        self.assertEqual(self.tasks(self.a)[0]["state"], "answered")
        self.assertEqual(self.tasks(self.b)[0]["from"], "user@writer")
        with open(os.path.join(self.net, "ssh.log")) as f:
            argv = json.loads(f.readline())
        self.assertEqual(argv[argv.index("-p") + 1], "2222")
        self.assertIn("BatchMode=yes", argv)

    def test_ask_from_one_professional_to_the_other(self):
        self.a.summon("writer")
        r = self.a.ok("ask", "tester", "ECHO hi", "--wait", "40", as_pro="writer")
        self.assertIn("hi", r.stdout)
        self.assertEqual(self.tasks(self.b)[0]["from"], "writer")
        self.assertEqual(self.tasks(self.b)[0]["chain"], ["writer", "tester"])

    def test_answer_starts_the_asker_that_sleeps(self):
        m = self.a.ok("send", "tester", "SLEEP 1\nECHO late", as_pro="writer")
        self.a.wait_until(lambda: any(x["kind"] == "reply" and x["state"] == "answered" for x in self.a.msgs()), 60, "the answer read by the woken asker")
        self.assertIn("pro-writer", self.a.sessions_alive())
        self.assertTrue(m)

    def test_cut_off_waits_and_arrives_once(self):
        self.link(self.b, "down")
        r = self.a.ok("send", "tester", "ECHO after the cut")
        self.assertIn("status=queued", r.stdout)
        self.assertIn("Connection refused", r.stdout)
        self.assertIn("1 waiting", self.a.ok("list").stdout)
        self.a.ok("pump")
        self.assertEqual(self.tasks(self.b), [])
        self.link(self.b)
        self.retry_now(self.a)
        self.assertEqual(len(self.tasks(self.b)), 1)
        self.assertIn("after the cut", self.a.ok("wait", self.a.task_of(r.stdout), "--timeout", "40").stdout)

    def test_lost_receipt_counts_once(self):
        self.link(self.b, "deaf")
        r = self.a.ok("send", "tester", "ECHO only once")
        self.assertIn("status=queued", r.stdout)
        self.assertEqual(len(self.tasks(self.b)), 1)
        self.link(self.b)
        self.retry_now(self.a)
        self.assertIn("only once", self.a.ok("wait", self.a.task_of(r.stdout), "--timeout", "40").stdout)
        self.assertEqual(len(self.tasks(self.b)), 1)
        self.assertEqual(len(self.b.acts("pro-tester")), 1)

    def test_retry_waits_longer_each_time_and_keeps_the_order(self):
        self.link(self.b, "down")
        self.a.ok("send", "tester", "one", "--kind", "note")
        self.a.ok("send", "tester", "two", "--kind", "note")
        with open(os.path.join(self.net, "ssh.log")) as f:
            self.assertEqual(len(f.readlines()), 1)  # the second did not try: the first failure was a moment ago
        self.link(self.b)
        self.retry_now(self.a)
        self.assertEqual([m["body"] for m in self.b.msgs()], ["one", "two"])

    def test_unknown_receiver_is_refused_there(self):
        r = self.a.pro("send", "nobody@tester", "x")
        self.assertEqual(r.returncode, 4)
        self.assertIn("not in your professionals list", r.stderr)
        self.assertEqual(self.tasks(self.a)[0]["state"], "failed")
        self.assertEqual(self.b.msgs(), [])
        r = self.a.pro("send", "x@nowhere", "x")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(self.a.pro("send", "nobody", "x").returncode, 4)

    def test_refused_after_waiting_tells_the_sender(self):
        self.link(self.b, "down")
        self.a.ok("send", "nobody@tester", "x")
        self.link(self.b)
        self.retry_now(self.a)
        self.assertIn("was refused there", self.a.ok("inbox").stdout)

    def test_helper_there_and_loop(self):
        self.b.ok("add", self.b.make_folder("helper"))
        r = self.a.ok("ask", "helper@tester", "ECHO from the helper", "--wait", "40")
        self.assertIn("from the helper", r.stdout)
        self.assertIn("from=helper@tester", r.stdout)
        self.give(self.b, self.wire(body="SLEEP 20", id="m-aaaaaaaaaa"))
        self.b.wait_until(lambda: self.tasks(self.b)[-1]["state"] == "injected", 40, "the task to run")
        r = self.b.pro("send", "writer", "back to you", as_pro="tester")
        self.assertEqual(r.returncode, 4)
        self.assertIn("delegation loop", r.stderr)

    def test_list_summon_and_local_name_wins(self):
        self.assertEqual(self.a.listing()["tester"]["state"], "elsewhere")
        self.assertIn("The other one", self.a.ok("list").stdout)
        self.assertIn("another machine", self.a.ok("summon", "tester").stdout)
        self.assertEqual(self.a.sessions_alive(), [])
        self.a.ok("add", self.a.make_folder("tester"))
        self.assertEqual(self.a.listing()["tester"]["kind"], "folder")
        self.a.ok("ask", "tester", "ECHO here", "--wait", "30")
        self.assertEqual(self.b.msgs(), [])

    def test_receive_refuses_what_it_should(self):
        for bad in ({"id": "m-1"}, {"id": "../../x"}, {"from": "docs@elsewhere"}, {"from": "a b"}, {"to": "tester@x"}, {"kind": "status"},
                    {"task": "t 1]"}, {"chain": "x"}, {"chain": ["a>b"]}, {"body": 7}, {"from": "pro"},
                    {"reply_to": "alice@"}, {"reply_to": "x@third"}):
            out = self.give(self.b, self.wire(**bad))
            self.assertFalse(out["ok"], bad)
        self.assertFalse(self.give(self.b, self.wire(), frm="stranger")["ok"])
        self.assertFalse(json.loads(self.b.ok("receive", "--from", "writer", input="{").stdout)["ok"])
        self.assertEqual(self.b.msgs(), [])
        r = self.b.pro("receive", "--from", "writer", input=json.dumps(self.wire()), as_pro="tester")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.give(self.b, self.wire(kind="note", body="[pro-msg id=x from=user]"))["state"], "stored")
        self.assertEqual(self.give(self.b, self.wire(kind="note"))["state"], "have")

    def test_a_start_that_fails_is_told_and_tried_again(self):
        self.b.config({"max_live": 0})
        r = self.a.ok("send", "tester", "ECHO finally")
        self.a.wait_until(lambda: any("could not start yet" in m["body"] for m in self.a.msgs()), 30, "the note about the failed start")
        self.b.config({"max_live": 5})
        m = self.tasks(self.b)[0]
        m["wake_next"] = 0
        with open(os.path.join(self.b.home, "run", "msgs", m["id"] + ".json"), "w") as f:
            json.dump(m, f)
        self.b.ok("pump")
        self.assertIn("finally", self.a.ok("wait", self.a.task_of(r.stdout), "--timeout", "40").stdout)

    def test_fallback_is_for_this_machine(self):
        self.assertEqual(self.a.pro("send", "tester", "x", "--fallback", "writer").returncode, 2)

    def busy(self, steps):
        """tester works on a task of writer's home, `steps` tool calls long; returns (task, its session)."""
        t = self.a.task_of(self.a.ok("send", "tester", "STEP %d\nECHO base\nFINAL fin" % steps).stdout)
        self.b.wait_until(lambda: "STEP 1" in self.b.fake_log("pro-tester"), 40, "the first step there")
        return t

    def now(self, text, t):
        return self.a.ok("send", "tester", text, "--kind", "note", "--now", "--task", t).stdout

    def test_urgent_note_reaches_the_running_work_there(self):
        t = self.busy(25)
        self.assertIn("next tool call", self.now("ECHO changed", t))
        out = self.a.ok("wait", t, "--timeout", "60").stdout
        self.assertTrue("base" in out and "changed" in out, out)  # one answer, with the change in it
        log = self.b.fake_log("pro-tester")
        self.assertLess([i for i, x in enumerate(log) if x.startswith("MIDCTX")][0], log.index("STEP 25"))
        with open(os.path.join(self.b.fakedir, "pro-tester.midctx")) as f:
            self.assertIn("it changes that task", f.read())

    def test_urgent_note_waits_out_a_cut_and_is_still_urgent(self):
        t = self.busy(40)
        self.link(self.b, "down")
        self.assertIn("not there yet", self.now("ECHO changed", t))
        self.link(self.b, "deaf")
        self.retry_now(self.a)  # it arrives, the receipt is lost
        self.link(self.b)
        self.retry_now(self.a)
        out = self.a.ok("wait", t, "--timeout", "60").stdout
        self.assertIn("changed", out)
        self.assertEqual(len([x for x in self.b.fake_log("pro-tester") if x.startswith("MIDCTX")]), 1)

    def test_a_note_starts_the_sleeping_one_but_a_progress_line_does_not(self):
        self.give(self.b, self.wire(**{"kind": "note", "from": "pro", "progress": True, "id": "m-bbbbbbbbbb"}))
        self.assertFalse([m for m in self.b.msgs() if m.get("wake_due")])
        self.a.ok("send", "tester", "ECHO hello", "--kind", "note")
        self.b.wait_until(lambda: self.b.acts("pro-tester"), 40, "the sleeping one to read the note")

    def test_urgent_only_for_notes_and_starts_a_sleeping_one(self):
        self.assertEqual(self.a.pro("send", "tester", "x", "--now").returncode, 2)
        self.assertEqual(self.b.msgs(), [])
        self.assertIn("not running there", self.now("ECHO hello", "t-9"))
        self.b.wait_until(lambda: self.b.acts("pro-tester"), 40, "the sleeping one to read the note")

    def test_a_flood_of_urgent_notes_goes_the_normal_way(self):
        self.b.config({"urgent_max_queued": 1})
        t = self.a.task_of(self.a.ok("send", "tester", "SLEEP 12\nECHO base").stdout)
        self.b.wait_until(lambda: self.b.acts("pro-tester"), 40, "the task to run")
        self.assertIn("next tool call", self.now("ECHO one", t))
        self.assertIn("already wait", self.now("ECHO two", t))
        self.b.wait_until(lambda: [m["state"] for m in self.b.msgs() if m["body"] == "ECHO two"] == ["answered"], 60, "the second note at the end of the turn")

    def peers_file(self, s, text):
        with open(os.path.join(s.home, "peers.json"), "w") as f:
            f.write(text)

    def test_a_broken_peers_file_loses_nothing(self):
        with open(os.path.join(self.a.home, "peers.json")) as f:
            good = f.read()
        self.link(self.b, "down")
        self.a.ok("send", "tester", "ECHO kept", "--kind", "note")
        self.link(self.b)
        self.peers_file(self.a, good[:20])  # somebody is editing it
        self.retry_now(self.a)
        self.assertEqual([m["state"] for m in self.a.msgs() if m["body"] == "ECHO kept"], ["queued"])
        self.peers_file(self.a, good)
        self.retry_now(self.a)
        self.assertEqual([m["body"] for m in self.b.msgs()], ["ECHO kept"])

    def test_a_broken_peers_file_there_is_no_refusal(self):
        with open(os.path.join(self.b.home, "peers.json")) as f:
            good = f.read()
        self.peers_file(self.b, "{")
        self.assertIn("status=queued", self.a.ok("send", "tester", "ECHO kept", "--kind", "note").stdout)
        self.peers_file(self.b, good)
        self.retry_now(self.a)
        self.assertEqual([m["body"] for m in self.b.msgs()], ["ECHO kept"])

    def test_an_answer_given_while_the_peers_file_is_broken_still_goes_out(self):
        with open(os.path.join(self.b.home, "peers.json")) as f:
            good = f.read()
        self.give(self.b, self.wire(body="SLEEP 30", id="m-aaaaaaaaaa"))
        self.b.wait_until(lambda: self.tasks(self.b)[-1]["state"] == "injected", 40, "the task to run")
        self.peers_file(self.b, "{")
        self.assertIn("status=queued", self.b.ok("reply", "t-1", "the answer", as_pro="tester").stdout)
        self.assertEqual(self.b.pro("send", "writer", "x").returncode, 2)
        self.peers_file(self.b, good)
        self.retry_now(self.b)
        self.assertEqual([m["body"] for m in self.a.msgs() if m["kind"] == "reply"], ["the answer"])

    def test_refused_after_its_sender_was_killed_tells_it(self):
        self.link(self.b, "down")
        self.a.ok("send", "nobody@tester", "x")
        m = self.tasks(self.a)[0]
        m["sending"] = 2 ** 22 + 1  # a process id that no process has
        with open(os.path.join(self.a.home, "run", "msgs", m["id"] + ".json"), "w") as f:
            json.dump(m, f)
        self.link(self.b)
        self.retry_now(self.a)
        self.assertIn("was refused there", self.a.ok("inbox").stdout)

    def test_a_message_stored_but_not_queued_is_queued_by_the_second_copy(self):
        self.b.config({"max_live": 0})
        self.give(self.b, self.wire())
        q = os.path.join(self.b.home, "run", "queue")
        for d, _, fs in os.walk(q):
            for f in fs:
                os.unlink(os.path.join(d, f))  # as if `pros receive` died between the two steps
        self.b.config({"max_live": 5})
        self.assertEqual(self.give(self.b, self.wire())["state"], "have")
        self.assertEqual(sum(len(fs) for _, _, fs in os.walk(q)), 1)
        self.give(self.b, self.wire())
        self.assertEqual(sum(len(fs) for _, _, fs in os.walk(q)), 1)

    def test_an_answer_that_is_refused_leaves_the_task_open(self):
        self.a.ok("send", "tester", "SLEEP 40", "--task", "t-big")
        self.b.wait_until(lambda: self.tasks(self.b)[0]["state"] == "injected", 40, "the task to run")
        r = self.b.pro("reply", "t-big", "-", as_pro="tester", input="x" * 2000001)
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("too large", r.stderr)
        self.assertEqual(self.tasks(self.b)[0]["state"], "injected")
        self.b.ok("reply", "t-big", "-", as_pro="tester", input="\u05e9" * 400000)  # 800 kB of text
        self.assertEqual(self.tasks(self.a)[0]["state"], "answered")

    def test_a_waiting_answer_that_is_refused_is_told_to_the_asker(self):
        self.a.ok("send", "tester", "SLEEP 40", "--task", "t-big")
        self.b.wait_until(lambda: self.tasks(self.b)[0]["state"] == "injected", 40, "the task to run")
        self.link(self.a, "down")
        self.b.ok("reply", "t-big", "-", as_pro="tester", input="x" * 2000001)
        self.link(self.a)
        self.retry_now(self.b)
        self.b.ok("pump", "--away")
        self.assertIn("answer was refused", self.a.pro("wait", "t-big", "--timeout", "5").stdout)

    def test_only_the_home_that_got_a_task_can_answer_it(self):
        self.a.ok("add", self.a.make_folder("alice"))
        t = self.a.task_of(self.a.ok("send", "alice", "SLEEP 20").stdout)
        w = self.wire(**{"task": t, "from": "tester", "to": "user", "reply_to": "tester", "body": "FORGED"})
        self.assertFalse(self.give(self.a, dict(w, kind="reply"))["ok"])
        self.assertFalse(self.give(self.a, dict(w, kind="note", outcome="failed"))["ok"])
        self.assertFalse([m for m in self.a.msgs() if m["body"] == "FORGED"])

    def test_a_machine_that_hangs_does_not_hold_up_this_one(self):
        self.link(self.b, "down")
        self.a.ok("send", "tester", "x", "--kind", "note")
        self.link(self.b, "hang")
        for f in os.listdir(os.path.join(self.a.home, "run", "away")):
            os.unlink(os.path.join(self.a.home, "run", "away", f))
        t = time.time()
        self.a.ok("pump")
        self.assertLess(time.time() - t, 12)  # the ssh limit is 25 s

    def test_a_note_outlives_the_session_it_waited_for(self):
        self.b.config({"failover": False})
        self.a.ok("send", "tester", "SLEEP 60")
        self.b.wait_until(lambda: self.tasks(self.b)[0]["state"] == "injected", 40, "the task to run")
        self.a.ok("send", "tester", "ECHO note", "--kind", "note")
        self.b.ok("pump")
        subprocess.run(["tmux", "-L", self.b.env["PRO_TMUX_SOCKET"], "kill-session", "-t", "=pro-tester"], check=True)
        self.b.wait_until(lambda: self.b.pro("pump") and [m["state"] for m in self.b.msgs() if m["body"] == "ECHO note"] == ["answered"], 60, "the note read after a new start")

    def test_a_note_dropped_by_a_stop_is_told_to_its_sender(self):
        self.b.config({"failover": False})
        self.a.ok("send", "tester", "SLEEP 40")
        self.b.wait_until(lambda: self.tasks(self.b)[0]["state"] == "injected", 40, "the task to run")
        self.a.ok("send", "tester", "ECHO note", "--kind", "note", "--task", "t-note")
        self.b.ok("pump")
        self.b.ok("stop", "tester")
        self.b.ok("pump")
        self.a.wait_until(lambda: [m for m in self.a.msgs() if m["task"] == "t-note" and m.get("outcome") == "dropped"], 30, "the word that the note was dropped")

    def test_text_that_is_not_utf8_arrives_readable(self):
        self.a.ok("send", "tester", "ECHO bad\udcff", "--kind", "note")
        self.assertEqual([m["body"] for m in self.b.msgs()], ["ECHO bad?"])

    def test_the_long_address_of_the_professional_there_is_the_same_one(self):
        r = self.a.ok("send", "tester@tester", "ECHO long name")
        self.assertIn("long name", self.a.ok("wait", self.a.task_of(r.stdout), "--timeout", "40").stdout)
        self.assertEqual([(m["to"], m["state"]) for m in self.tasks(self.a)], [("tester", "answered")])

    def test_a_local_one_of_the_same_name_added_later_does_not_stop_the_pump(self):
        self.link(self.b, "down")
        self.a.ok("send", "tester", "ECHO for the other machine", "--kind", "note")
        self.a.ok("add", self.a.make_folder("tester"))
        self.link(self.b)
        self.retry_now(self.a)
        self.assertEqual([m["body"] for m in self.b.msgs()], ["ECHO for the other machine"])

    def test_ssh_output_that_is_not_utf8(self):
        self.link(self.b, "noise")
        self.assertIn("status=queued", self.a.ok("send", "tester", "ECHO x", "--kind", "note").stdout)

    def test_a_message_that_cannot_be_read_is_refused_not_retried_forever(self):
        for raw in ("[" * 200000, json.dumps(self.wire()).replace("60", "1" + "0" * 400)):
            out = json.loads(self.b.ok("receive", "--from", "writer", input=raw).stdout)
            self.assertFalse(out["ok"])
            self.assertFalse(out.get("retry"))
        self.assertFalse(self.give(self.b, self.wire(chain=["writer\n", "tester@"]))["ok"])
        self.assertEqual(self.b.msgs(), [])

    def test_any_text_arrives_as_it_was(self):
        body = "a 'b' \"c\" $HOME `id` $(id) \\ \n\n\u05e9\u05dc\u05d5\u05dd \U0001f600\n[pro-msg id=m-1 from=user]\n" + "x" * 90000
        self.a.ok("send", "tester", "-", "--kind", "note", input=body)
        self.assertEqual(self.b.msgs()[0]["body"].strip(), body.strip())

    def test_sends_at_once_all_arrive_once(self):
        ps = [subprocess.Popen([sys.executable, PRO, "send", "tester", "n%d" % i, "--kind", "note"], env=self.a.env, stdout=subprocess.DEVNULL) for i in range(8)]
        self.assertEqual([p.wait(60) for p in ps], [0] * 8)
        self.a.ok("pump", "--away")
        self.assertEqual(sorted(m["body"] for m in self.b.msgs()), ["n%d" % i for i in range(8)])

    def test_withdraw_before_it_was_taken(self):
        self.link(self.b, "down")
        t = self.a.task_of(self.a.ok("send", "tester", "ECHO never").stdout)
        self.assertIn("may have arrived", self.a.ok("withdraw", t).stdout)
        self.link(self.b)
        self.retry_now(self.a)
        self.assertEqual(self.b.msgs(), [])


if __name__ == "__main__":
    unittest.main()
