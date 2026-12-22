"""`pros send --now`, a message that reaches a busy agent at its next tool call (PostToolUse hook) and ends a `pros wait` early."""
import json
import os
import subprocess
import sys
import time
import unittest
from helpers import *

HOOKS = os.path.join(os.path.dirname(PRO), "..", "hooks", "hooks.json")


class Urgent(ProTestCase):
    def sess(self, name="alpha"):
        return [s for s in self.sessions_alive() if s.startswith("pro-" + name)][0]

    def busy(self, steps=10, name="alpha", extra="", env=None):
        """A session in a turn of `steps` tool calls (0.4 s each); returns its session name once step 1 ran."""
        self.summon(name, env=env)
        s = self.sess(name)
        self.ok("send", name, "STEP %d\nECHO base\n%sFINAL fin" % (steps, extra))
        self.wait_until(lambda: "STEP 1" in self.fake_log(s), 15, "first step")
        return s

    def by_body(self, text):
        return [m for m in self.msgs() if m["body"] == text][0]

    def replies(self):
        return [m for m in self.msgs() if m["kind"] == "reply"]

    # --- the main path ------------------------------------------------------------------------------------------------------------------
    def test_note_reaches_a_busy_agent_at_its_next_tool_call(self):
        s = self.busy(12)
        self.wait_until(lambda: "STEP 3" in self.fake_log(s), 15, "step 3")
        r = self.ok("send", "alpha", "ECHO changed", "--kind", "note", "--now")
        self.assertIn("next tool call", r.stdout)
        self.assertNotIn("status=delivered", r.stdout)
        self.wait_until(lambda: self.replies(), 30, "the reply of the first task")
        log = self.fake_log(s)
        mid = [i for i, l in enumerate(log) if l.startswith("MIDCTX")]
        self.assertEqual(len(mid), 1, log)
        self.assertLess(mid[0], log.index("STEP 12"), "the note was read before the last step, not after the turn")
        self.assertGreater(mid[0], log.index("STEP 3") - 1)
        note = self.by_body("ECHO changed")
        self.assertEqual((note["state"], note["via"]), ("answered", "post-tool"))
        body = self.replies()[0]["body"]
        self.assertTrue("base" in body and "changed" in body, body)  # the running task still got its answer, with the change in it
        self.assertEqual(self.replies()[0]["task"], [m for m in self.msgs() if m["kind"] == "task"][0]["task"])

    def test_without_the_flag_nothing_changes(self):
        s = self.busy(8)
        self.ok("send", "alpha", "ECHO later", "--kind", "note")
        self.wait_until(lambda: self.replies() and any(l.startswith("ACT") for l in self.fake_log(s)[-3:]), 30, "reply and note")
        self.wait_until(lambda: self.by_body("ECHO later")["state"] == "answered", 20, "note delivered")
        self.assertFalse([l for l in self.fake_log(s) if l.startswith("MIDCTX")])
        self.assertEqual(self.by_body("ECHO later")["via"], "stop-hook")
        self.assertFalse(os.path.exists(os.path.join(self.home, "run", "urgent", s)))

    def test_a_task_cannot_be_urgent(self):
        """A task pushed into a running turn would leave the running task without its answer: refused, nothing is queued."""
        self.busy(6)
        r = self.pro("send", "alpha", "ECHO other", "--now")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("--kind note", r.stderr)
        self.assertEqual([m for m in self.msgs() if m["body"] == "ECHO other"], [])

    def test_a_tool_call_inside_a_sub_agent_does_not_take_the_note(self):
        s = self.busy(12)
        self.pro("send", "alpha", "ECHO mine", "--kind", "note", "--now")
        env = dict(self.env, PRO_SESSION=s, PRO_SELF="alpha")
        p = subprocess.run([sys.executable, PRO, "hook", "posttooluse"], input=json.dumps({"hook_event_name": "PostToolUse", "agent_id": "a1", "agent_type": "Explore"}),
                           env=env, cwd=self.proj, capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.wait_until(lambda: self.replies(), 30, "the reply of the first task")
        self.assertIn("mine", self.replies()[0]["body"])  # the professional itself got it

    def mid_text(self, s):
        """The context text the PostToolUse hook gave the fake (it writes it to <session>.midctx)."""
        return open(os.path.join(self.fakedir, s + ".midctx")).read()

    def test_idle_target_gets_it_by_paste_as_usual(self):
        self.summon("alpha")
        s = self.sess()
        r = self.ok("send", "alpha", "ECHO now", "--kind", "note", "--now")
        self.assertIn("status=delivered", r.stdout)
        self.wait_until(lambda: self.acts(s), 15, "acted")
        self.assertEqual(self.by_body("ECHO now")["via"], "paste")
        self.assertFalse(os.path.exists(os.path.join(self.home, "run", "urgent", s)), "a delivered message leaves no flag behind")

    # --- the sender is told the truth ---------------------------------------------------------------------------------------------------
    def test_old_session_without_the_hook_is_not_promised_delivery(self):
        s = self.busy(8, env={"FAKE_OLDHOOKS": "1"})
        r = self.ok("send", "alpha", "ECHO late", "--kind", "note", "--now")
        self.assertIn("started before", r.stdout)
        self.assertIn("end of its turn", r.stdout)
        self.assertNotIn("status=delivered", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.home, "run", "urgent", s)))
        self.wait_until(lambda: self.by_body("ECHO late")["state"] == "answered", 30, "delivered after the turn")
        self.assertEqual(self.by_body("ECHO late")["via"], "stop-hook")
        self.assertFalse([l for l in self.fake_log(s) if l.startswith("MIDCTX")])

    def test_urgent_flood_is_limited(self):
        self.summon("alpha")
        s = self.sess()
        self.ok("send", "alpha", "SLEEP 14\nECHO x")  # one long command, no tool call: nothing can reach it before it ends
        self.wait_until(lambda: self.acts(s), 15, "turn started")
        for i in range(3):
            self.ok("send", "alpha", "ECHO n%d" % i, "--kind", "note", "--now")
        r = self.pro("send", "alpha", "ECHO n3", "--kind", "note", "--now")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("urgent", r.stderr)
        self.config({"urgent_max_queued": 5})
        self.ok("send", "alpha", "ECHO n3", "--kind", "note", "--now")
        time.sleep(2)
        self.assertEqual(len([m for m in self.msgs() if m["kind"] == "note" and m["state"] == "queued"]), 4)  # a plain sleep is never interrupted

    def test_send_rights_are_the_same(self):
        self.summon("alpha")
        r = self.pro("send", "gamma-not-listed", "x", "--now")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.pro("send", "alpha", "x", "--now", as_pro="alpha").returncode, 4)  # to yourself: refused as before

    def test_quiet_case_the_shell_test_never_starts_python(self):
        """Nothing urgent: the hook command ends in the shell, before pros starts (it costs one test of a file)."""
        spy = os.path.join(self.tmp, "root", "bin")
        os.makedirs(spy)
        mark = os.path.join(self.tmp, "ran")
        with open(os.path.join(spy, "pros"), "w") as f:
            f.write("#!/bin/sh\necho ran >> %s\n" % mark)
        os.chmod(os.path.join(spy, "pros"), 0o755)
        hooks = json.load(open(HOOKS))["hooks"]
        self.assertEqual(set(hooks) & {"PostToolUse", "PostToolUseFailure"}, {"PostToolUse", "PostToolUseFailure"})
        cmd = hooks["PostToolUse"][0]["hooks"][0]["command"]
        e = dict(self.env, CLAUDE_PLUGIN_ROOT=os.path.join(self.tmp, "root"), PRO_SESSION="pro-x", PRO_SELF="x")
        subprocess.run(["sh", "-c", cmd], env=e, input="{}", capture_output=True, text=True)
        self.assertFalse(os.path.exists(mark))
        os.makedirs(os.path.join(self.home, "run", "urgent"))
        open(os.path.join(self.home, "run", "urgent", "pro-x"), "w").close()
        subprocess.run(["sh", "-c", cmd], env=e, input="{}", capture_output=True, text=True)
        self.assertTrue(os.path.exists(mark))
        e.pop("PRO_SESSION")
        os.unlink(mark)
        subprocess.run(["sh", "-c", cmd], env=e, input="{}", capture_output=True, text=True)
        self.assertFalse(os.path.exists(mark), "a session that is not a professional never starts pros")

    def test_hooks_json_marks_the_new_hook_set(self):
        h = json.load(open(HOOKS))["hooks"]
        self.assertIn("--caps posttool", h["SessionStart"][0]["hooks"][0]["command"])

    # --- exactly once ------------------------------------------------------------------------------------------------------------------
    def test_races_claim_once(self):
        s = self.busy(40)
        self.ok("send", "alpha", "ECHO once", "--kind", "note", "--now")
        e = dict(self.env, PRO_SELF="alpha", PRO_SESSION=s)
        pay = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash", "session_id": "x"})
        procs = [subprocess.Popen([sys.executable, PRO, "hook", "posttooluse"], env=e, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                 for _ in range(6)]
        procs.append(subprocess.Popen([sys.executable, PRO, "hook", "stop"], env=e, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
        outs = [p.communicate(pay)[0] for p in procs]
        self.assertTrue(self.wait_until(lambda: self.by_body("ECHO once")["state"] == "answered", 20, "claimed"))
        carrying = [o for o in outs if self.by_body("ECHO once")["id"] in o]
        self.assertEqual(len(carrying) + len([x for x in self.fake_log(s) if x.startswith("MIDCTX")]), 1, outs)
        self.assertEqual(self.by_body("ECHO once")["inj_n"], 1)
        self.assertEqual(self.pro("team", "--json").returncode, 0)

    def test_ctx_hold_keeps_it_queued(self):
        s = self.busy(40)
        self.ok("send", "alpha", "ECHO held", "--kind", "note", "--now")
        sp = os.path.join(self.home, "run", "state", s + ".json")
        st = json.load(open(sp))
        st["ctx"] = {"phase": "compacting"}
        json.dump(st, open(sp, "w"))
        e = dict(self.env, PRO_SELF="alpha", PRO_SESSION=s)
        r = subprocess.run([sys.executable, PRO, "hook", "posttooluse"], env=e, input="{}", capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "")
        self.assertEqual(self.by_body("ECHO held")["state"], "queued")
        self.assertTrue(os.path.exists(os.path.join(self.home, "run", "urgent", s)))
        self.assertEqual(json.loads(self.ok("team", "--json").stdout)[0]["queued"], 1)

    # --- pros wait ---------------------------------------------------------------------------------------------------------------------
    def test_wait_ends_early_and_says_the_task_is_open(self):
        self.summon("beta")
        self.summon("alpha")
        s = self.sess()
        self.ok("send", "alpha", "ASKW 60 beta SLEEP 25\nECHO waited\nFINAL fin")
        self.wait_until(lambda: self.msgs() and any(m["to"] == "beta" for m in self.msgs()), 20, "ask sent")
        t0 = time.time()
        self.ok("send", "alpha", "ECHO changed", "--kind", "note", "--now")
        self.wait_until(lambda: any(l.startswith("ASKW") for l in self.fake_log(s)), 20, "the wait returned")
        self.assertLess(time.time() - t0, 12, "the wait ended long before beta's 25 s")
        line = [l for l in self.fake_log(s) if l.startswith("ASKW")][0]
        self.assertTrue(line.startswith("ASKW 3 "), line)  # exit 3, the same code as a wait that timed out
        self.assertIn("urgent", line)
        self.assertIn("still open", line)
        self.wait_until(lambda: any(l.startswith("MIDCTX") for l in self.fake_log(s)), 10, "the note reached the agent with the result")
        beta_task = [m for m in self.msgs() if m["to"] == "beta" and m["kind"] == "task"][0]
        self.assertIn(beta_task["state"], ("injected", "queued", "answered"))

    def test_repeat_wait_is_not_cut_again_by_the_same_message(self):
        """A message the wait already ended for (and that is still queued, e.g. held) does not end every later wait at once."""
        pros = load_pros(self.home)
        s = "pro-alpha--aaaaaa"
        os.makedirs(os.path.join(self.home, "run", "urgent"), exist_ok=True)
        m = pros.new_msg("beta", "alpha", "t-1", "note", "beta", ["beta", "alpha"], "x", time.time() + 99)
        m["urgent"], m["session"] = True, s
        pros.save_msg(m)
        pros.queue_add(s, m)
        pros.urgent_flag_set(s)
        self.assertEqual(pros.urgent_unseen(s), [m["id"]])
        pros.urgent_mark_seen(s, [m["id"]])
        self.assertEqual(pros.urgent_unseen(s), [])

    def test_non_claude_harness_falls_back(self):
        pros = load_pros(self.home)
        ok, why = pros.urgent_route({"session": "pro-x", "proto": "pi-rpc"})
        self.assertFalse(ok)
        self.assertIn("harness", why)


if __name__ == "__main__":
    unittest.main()
