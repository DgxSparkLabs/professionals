"""Seen live: answering with `pros send NAME --kind reply --task ID -` delivered the answer, but the task stayed
open and later got the deadline alarm.  `pros reply ID` already closes it.  Made-up messages only; no live session."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

from helpers import PRO, ProTestCase, load_pros


def write_msg(home, m):
    d = os.path.join(home, "run", "msgs")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, m["id"] + ".json"), "w") as f:
        json.dump(m, f)


def read_msgs(home):
    d = os.path.join(home, "run", "msgs")
    out = []
    for name in os.listdir(d) if os.path.isdir(d) else []:
        if name.endswith(".json") and not name.startswith("."):
            with open(os.path.join(d, name)) as f:
                out.append(json.load(f))
    return out


class SendKindReplyClosesTask(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sendreply-")
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.task = {
            "id": "m-taskmade01", "from": "user", "to": "alpha", "task": "t-made01", "kind": "task",
            "reply_to": "user", "chain": ["alpha"], "body": "quiet work", "created": time.time() - 10,
            "deadline": time.time() + 4, "state": "injected", "attempts": 1, "parent": None, "session": None,
            "injected_at": time.time() - 9,
        }
        write_msg(self.home, self.task)
        self.env = dict(os.environ, PRO_HOME=self.home, PRO_SELF="alpha", PRO_NO_AUTO="1",
                        PRO_TMUX_SOCKET="sendreply-%d" % os.getpid())
        for k in ("PRO_SESSION", "TMUX", "TMUX_PANE", "CLAUDE_CODE_SESSION_ID"):
            self.env.pop(k, None)

    def pro(self, *args, input=None):
        return subprocess.run([sys.executable, PRO, *args], capture_output=True, text=True, env=self.env, input=input, timeout=30)

    def task_row(self):
        return [m for m in read_msgs(self.home) if m["id"] == self.task["id"]][0]

    def test_send_kind_reply_closes_the_task_and_skips_the_deadline_alarm(self):
        r = self.pro("send", "user", "-", "--kind", "reply", "--task", "t-made01", input="the answer\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        replies = [m for m in read_msgs(self.home) if m["kind"] == "reply" and m["task"] == "t-made01"]
        self.assertEqual(len(replies), 1, replies)
        self.assertEqual(replies[0]["body"].strip(), "the answer")
        self.assertEqual(self.task_row()["state"], "answered", self.task_row())
        row = self.task_row()
        row["deadline"] = time.time() - 1
        write_msg(self.home, row)
        pump = self.pro("pump")
        self.assertEqual(pump.returncode, 0, pump.stdout + pump.stderr)
        notes = [m["body"] for m in read_msgs(self.home) if m["kind"] == "note" and m["task"] == "t-made01"]
        self.assertFalse([n for n in notes if "got no answer by its deadline" in n], notes)
        self.assertEqual(self.task_row()["state"], "answered", self.task_row())

    def test_close_helper_marks_the_made_up_task_answered(self):
        mod = load_pros(self.home)
        reply = {"id": "m-replymade1", "from": "alpha", "to": "user", "task": "t-made01", "kind": "reply"}
        mod.close_task_answered_by_reply(reply)
        self.assertEqual(self.task_row()["state"], "answered", self.task_row())


class ReplyOnlyClosesTheAskersTask(ProTestCase):
    def session_of(self, name):
        hits = [x for x in self.sessions_alive() if x.startswith("pro-" + name)]
        self.assertTrue(hits, self.sessions_alive())
        return hits[0]

    def task_row(self, task):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["to"] == "alpha"]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def test_a_reply_to_a_third_party_does_not_close_the_askers_task(self):
        """Checker: alpha works on t-main for the user and runs
        pros send beta "draft" --kind reply --task t-main.  The task must stay open
        and alpha's final answer must still go out."""
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "SLEEP 8\nECHO final-from-alpha", "--task", "t-main")
        self.wait_until(lambda: self.task_row("t-main")["state"] == "injected", 15, "t-main delivered")
        sent = self.pro("send", "beta", "draft", "--kind", "reply", "--task", "t-main", as_pro="alpha")
        self.assertNotEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        self.assertNotEqual(self.task_row("t-main")["state"], "answered", self.task_row("t-main"))
        leaked = [m for m in self.msgs() if m.get("to") == "beta" and "draft" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)
        waited = self.pro("wait", "t-main", "--timeout", "25")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("final-from-alpha", waited.stdout)
        self.assertEqual(self.task_row("t-main")["state"], "answered", self.task_row("t-main"))

    def replies(self, task):
        return [m for m in self.msgs() if m["task"] == task and m["kind"] == "reply"]

    def notes(self, task):
        return [m["body"] for m in self.msgs() if m["task"] == task and m["kind"] == "note"]

    def test_a_send_kind_reply_during_the_turn_reaches_the_waiting_asker_at_once(self):
        """A reply sent with `pros send --kind reply` while the turn still runs is the answer.
        wait must get it at once, not the later final message and not a timeout."""
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 8\nECHO final-from-alpha", "--task", "t-during")
        self.wait_until(lambda: self.task_row("t-during")["state"] == "injected", 15, "t-during delivered")
        sent = self.pro("send", "user", "partial draft", "--kind", "reply", "--task", "t-during", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        waited = self.pro("wait", "t-during", "--timeout", "6")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("partial draft", waited.stdout)
        self.assertNotIn("got no answer", waited.stdout + waited.stderr)
        self.assertEqual(self.task_row("t-during")["state"], "answered", self.task_row("t-during"))

    def test_a_later_final_message_is_extra_and_wait_keeps_the_reply(self):
        """After `pros send --kind reply`, the turn's final message goes to nobody. wait keeps the reply."""
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 6\nNOREPLY\nFINAL Done, I sent the answer", "--task", "t-final")
        self.wait_until(lambda: self.task_row("t-final")["state"] == "injected", 15, "t-final delivered")
        sent = self.pro("send", "user", "the-real-answer", "--kind", "reply", "--task", "t-final", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        waited = self.pro("wait", "t-final", "--timeout", "6")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("the-real-answer", waited.stdout)
        self.assertNotEqual(waited.stdout.strip().splitlines()[-1], "Done, I sent the answer")
        time.sleep(8)
        extras = [m for m in self.msgs() if m["task"] == "t-final" and m["kind"] != "task" and "Done, I sent the answer" in (m.get("body") or "")]
        self.assertFalse(extras, extras)

    def test_silent_end_after_a_send_kind_reply_is_not_called_no_answer(self):
        """Silent end: the reply is in the inbox. wait and the deadline must not say no answer."""
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 4\nNOREPLY", "--task", "t-silent", "--deadline", "6")
        self.wait_until(lambda: self.task_row("t-silent")["state"] == "injected", 15, "t-silent delivered")
        sent = self.pro("send", "user", "silent-answer", "--kind", "reply", "--task", "t-silent", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        waited = self.pro("wait", "t-silent", "--timeout", "12")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("silent-answer", waited.stdout)
        self.assertFalse([n for n in self.notes("t-silent") if "got no answer" in n], self.notes("t-silent"))
        self.assertEqual(self.task_row("t-silent")["state"], "answered", self.task_row("t-silent"))

    def test_wait_gets_the_reply_when_the_agent_dies_after_sending_it(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 8\nCRASH", "--task", "t-die")
        self.wait_until(lambda: self.task_row("t-die")["state"] == "injected", 15, "t-die delivered")
        sent = self.pro("send", "user", "answer-before-death", "--kind", "reply", "--task", "t-die", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        waited = self.pro("wait", "t-die", "--timeout", "20")
        self.assertEqual(waited.returncode, 0, waited.stdout + waited.stderr)
        self.assertIn("answer-before-death", waited.stdout)
        self.assertNotIn("Ask again", waited.stdout + waited.stderr)

    def test_restart_after_a_send_kind_reply_does_not_resend_the_task(self):
        self.summon("alpha")
        s = self.session_of("alpha")
        self.ok("send", "alpha", "SLEEP 20\nNOREPLY", "--task", "t-restart")
        self.wait_until(lambda: self.task_row("t-restart")["state"] == "injected", 15, "t-restart delivered")
        sent = self.pro("send", "user", "already-answered", "--kind", "reply", "--task", "t-restart", as_pro="alpha")
        self.assertEqual(sent.returncode, 0, sent.stdout + sent.stderr)
        subprocess.run(["tmux", "-L", self.sock, "kill-session", "-t", "=" + s], check=False)
        self.summon("alpha")
        time.sleep(2)
        self.pro("pump")
        task = self.task_row("t-restart")
        self.assertEqual(task["state"], "answered", task)
        self.assertFalse(task.get("resends"), task)
        acts = []
        for name in self.sessions_alive():
            acts.extend(self.acts(name))
        self.assertFalse([a for a in acts if task["id"] in a and a.endswith("dup")], acts)


if __name__ == "__main__":
    unittest.main()
