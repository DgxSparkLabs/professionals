"""Bugs found by running a think tank on pros: a watcher shrank the window (10), queued messages stayed silent (11),
a turn end closed a task whose helpers were still working (12)."""
import json
import os
import subprocess
import time
import unittest
from unittest import mock
from helpers import *


class Base(ProTestCase):
    def session(self, name):
        return [s for s in self.sessions_alive() if s == "pro-" + name or s.startswith("pro-%s--" % name)][0]

    def size(self, s):
        r = subprocess.run(["tmux", "-L", self.sock, "display-message", "-p", "-t", "=%s:" % s, "#{window_width}x#{window_height}"],
                           capture_output=True, text=True)
        return r.stdout.strip()

    def watcher(self, s):
        """A second tmux client, read-only, in a 161x3 pane of another server (what a viewer script does)."""
        o = self.sock + "-watch"
        self.addCleanup(subprocess.run, ["tmux", "-L", o, "kill-server"], capture_output=True)
        cmd = "TMUX= tmux -L %s attach -f read-only,ignore-size -t =%s" % (self.sock, s)
        subprocess.run(["tmux", "-L", o, "-f", "/dev/null", "new-session", "-d", "-s", "w", "-x", "161", "-y", "3", cmd], check=True)
        self.wait_until(lambda: subprocess.run(["tmux", "-L", self.sock, "display-message", "-p", "-t", "=%s:" % s, "#{session_attached}"],
                                               capture_output=True, text=True).stdout.strip() == "1", 10, "watcher attached")


class WatcherShrink(Base):
    def test_10_a_small_watcher_never_shrinks_the_window(self):
        self.summon("alpha")
        s = self.session("alpha")
        self.watcher(s)
        time.sleep(0.5)
        self.assertEqual(self.size(s), "200x50")
        r = self.ok("ask", "alpha", "ECHO seen", "--wait", "30")
        self.assertIn("seen", r.stdout)

    def test_10_a_shrunk_window_is_repaired_before_delivery(self):
        self.summon("alpha")
        s = self.session("alpha")
        subprocess.run(["tmux", "-L", self.sock, "resize-window", "-t", "=%s:" % s, "-x", "161", "-y", "3"], check=True)
        r = self.ok("ask", "alpha", "ECHO back", "--wait", "30")
        self.assertIn("back", r.stdout)
        self.assertEqual(self.size(s), "200x50")


class SilentQueue(Base):
    def test_11_a_free_session_that_cannot_take_a_message_says_so(self):
        self.summon("alpha")
        s = self.session("alpha")
        subprocess.run(["tmux", "-L", self.sock, "send-keys", "-t", "=%s:" % s, "-l", "a human draft"], check=True)  # the box is not empty
        time.sleep(0.5)
        task = self.task_of(self.ok("send", "alpha", "ECHO hi").stdout)
        self.pro("pump")
        qd = os.path.join(self.home, "run", "queue", s)
        f = os.listdir(qd)[0]
        old = "%013d-%s" % (int((time.time() - 120) * 1000), f.split("-", 1)[1])
        os.rename(os.path.join(qd, f), os.path.join(qd, old))  # queued two minutes ago
        self.pro("pump")
        row = json.loads(self.ok("team", "--json").stdout)[0]
        self.assertIn("free, but 1 unread message(s) not delivered: the pane shows draft", row["reason"])
        self.assertEqual(row["undelivered"], 1)
        notes = [m for m in self.msgs() if m["kind"] == "note" and m["task"] == task]
        self.assertEqual(len(notes), 1)
        self.assertIn("is not delivered", notes[0]["body"])
        self.pro("pump")
        self.assertEqual(len([m for m in self.msgs() if m["kind"] == "note" and m["task"] == task]), 1)  # told once
        with open(os.path.join(self.home, "run", "log", "events.log")) as fh:
            self.assertIn('"ev": "undelivered"', fh.read())


class ReadyWithoutHooks(Base):
    def test_a_session_listed_a_moment_later_becomes_ready(self):
        mod = load_pros(self.home)
        answers = ["[]", json.dumps([{"name": "s1", "status": "idle"}])]  # the first ask comes before the session is listed

        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0, answers.pop(0) if len(answers) > 1 else answers[0], "")
        rec = {"session": "s1", "name": "alpha", "started": time.time()}
        with mock.patch.object(mod, "has_session", lambda s: True), mock.patch.object(mod, "capture", lambda s, ansi=False: "\u276f "), \
                mock.patch.object(mod, "classify_pane", lambda raw: "prompt"), mock.patch.object(mod.subprocess, "run", run):
            self.assertEqual(mod.wait_ready(rec, True, 6), (True, ""))


class EarlyClose(Base):
    def test_12_no_auto_reply_while_its_own_tasks_are_open(self):
        self.summon("alpha")
        self.summon("beta")
        s = self.session("alpha")
        # alpha gets a task, sends its own new task id to beta (no parent link), and ends its turn with a final message
        self.ok("send", "alpha", "RUN_SEND\nNOREPLY", "--task", "t-top")
        self.wait_until(lambda: any(m["task"] == "t-top" and m["state"] == "injected" for m in self.msgs()), 15, "alpha has it")
        self.ok("send", "beta", "NOREPLY", "--task", "t-own", as_pro="alpha")
        payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": "Started; beta works on part 2."})
        self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
        kinds = [m["kind"] for m in self.msgs() if m["task"] == "t-top" and m["kind"] != "task"]
        self.assertEqual(kinds, ["status"])
        self.assertIn("waiting on beta", [m for m in self.msgs() if m["task"] == "t-top" and m["kind"] == "status"][0]["body"])
        self.assertEqual(self.pro("wait", "t-top", "--timeout", "2").returncode, 3)  # still open
        self.ok("reply", "t-own", "part 2 done", as_pro="beta")
        payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": "All done."})
        self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
        self.assertIn("All done.", self.ok("wait", "t-top", "--timeout", "5").stdout)

    def test_12_a_task_back_up_the_chain_does_not_hold_the_reply(self):
        self.summon("alpha")
        s = self.session("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "NOREPLY", "--task", "t-q", as_pro="beta")
        self.wait_until(lambda: any(m["task"] == "t-q" and m["state"] == "injected" for m in self.msgs()), 15, "alpha has it")
        self.ok("send", "beta", "NOREPLY", "--task", "t-back", as_pro="alpha")  # a question back to its caller: never waited on
        payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": "Answer."})
        self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
        self.assertEqual([m["kind"] for m in self.msgs() if m["task"] == "t-q" and m["kind"] != "task"], ["reply"])

    def test_12_no_auto_reply_while_its_own_subagent_runs(self):
        """Seen live 2026-12-22: a lead started a background subagent, ended its turn, and its status became the final answer."""
        self.summon("alpha")
        s = self.session("alpha")
        self.ok("send", "alpha", "NOREPLY", "--task", "t-sub")
        self.wait_until(lambda: any(m["task"] == "t-sub" and m["state"] == "injected" for m in self.msgs()), 15, "alpha has it")

        def stop(final, tasks):
            payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": final, "background_tasks": tasks})
            self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
            return [m["kind"] for m in self.msgs() if m["task"] == "t-sub" and m["kind"] != "task"]

        sub = {"id": "a1", "type": "subagent", "status": "running", "description": "check", "agent_type": "general-purpose"}
        self.assertEqual(stop("A checker is running.", [sub]), ["status"])
        self.assertIn("waiting on 1 helper(s)", [m for m in self.msgs() if m["task"] == "t-sub" and m["kind"] == "status"][0]["body"])
        self.assertEqual(sorted(stop("All done.", [{"id": "m1", "type": "monitor", "status": "running"}])), ["reply", "status"])

    def test_15_no_auto_reply_while_a_helpers_answer_is_still_unread(self):
        """Seen live 2026-12-22: the helper's answer was queued in the second the lead's turn ended, so no task was open any more."""
        self.summon("alpha")
        self.summon("beta")
        s = self.session("alpha")
        self.ok("send", "alpha", "NOREPLY\nSLEEP 12", "--task", "t-race")  # alpha is in its turn while beta answers
        self.wait_until(lambda: any(m["task"] == "t-race" and m["state"] == "injected" for m in self.msgs()), 15, "alpha has it")
        self.ok("send", "beta", "NOREPLY", "--task", "t-part", as_pro="alpha")
        self.ok("reply", "t-part", "part done", as_pro="beta")
        self.assertEqual([m["state"] for m in self.msgs() if m["task"] == "t-part" and m["kind"] == "reply"], ["queued"])

        def stop(final):
            payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": final})
            out = self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s}).stdout
            return out, [m["kind"] for m in self.msgs() if m["task"] == "t-race" and m["kind"] != "task"]

        out, kinds = stop("Beta is writing its part.")
        self.assertIn("part done", out)  # the turn goes on with the answer
        self.assertEqual(kinds, ["status"])
        self.assertEqual(sorted(stop("All done.")[1]), ["reply", "status"])

    def test_16_no_auto_reply_while_it_compacts_itself(self):
        """Seen live 2026-12-22: a role queued its own compaction, ended the turn with a progress line, and that line closed its task."""
        self.summon("alpha")
        s = self.session("alpha")
        self.ok("send", "alpha", "NOREPLY", "--task", "t-self")
        self.wait_until(lambda: any(m["task"] == "t-self" and m["state"] == "injected" for m in self.msgs()), 15, "alpha has it")
        path = os.path.join(self.tmp, "talk.jsonl")

        def stop(final, *rows):
            with open(path, "w") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows)
            payload = json.dumps({"stop_hook_active": False, "session_id": "z", "last_assistant_message": final, "transcript_path": path})
            self.ok("hook", "stop", input=payload, env={"PRO_SELF": "alpha", "PRO_SESSION": s})
            return sorted(m["kind"] for m in self.msgs() if m["task"] == "t-self" and m["kind"] != "task")

        ask = {"type": "user", "message": {"content": "do it"}}
        call = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "c1", "name": "mcp__selfcompact__self_compact", "input": {}}]}}
        yes = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "c1", "content": "Compaction queued (when: asap)."}]}}
        fed = {"type": "user", "message": {"content": "Stop hook feedback:\na note"}}
        self.assertEqual(stop("I compact first.", ask, call, yes), ["status"])
        self.assertEqual(stop("Read the note, now I compact.", ask, call, yes, fed), ["status", "status"])
        wake = {"type": "system", "subtype": "compact_boundary"}
        self.assertEqual(stop("All done.", ask, call, yes, wake, ask), ["reply", "status", "status"])


if __name__ == "__main__":
    unittest.main()
