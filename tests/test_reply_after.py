"""Four checker cases after 8196b4e: a later final message must not leak or ping-pong,
a second question with the same task id waits for its own answer, and a second dialog alarms."""
import json
import time
import unittest

from helpers import ProTestCase


class ReplyAfter(ProTestCase):
    def task_row(self, task, to="alpha"):
        rows = [m for m in self.msgs() if m["task"] == task and m["kind"] == "task" and m["to"] == to]
        self.assertTrue(rows, self.msgs())
        return rows[-1]

    def session_of(self, name):
        hits = [x for x in self.sessions_alive() if x.startswith("pro-" + name)]
        self.assertTrue(hits, self.sessions_alive())
        return hits[0]

    def test_a_later_final_message_does_not_go_to_the_last_asker(self):
        """a) After beta's task is answered, a note to alpha whose final words are SECRET must not reach beta."""
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "ECHO ans", "--task", "t-1", as_pro="beta")
        self.wait_until(lambda: self.task_row("t-1")["state"] == "answered", 20, "t-1 answered")
        time.sleep(1)
        before = len(self.acts(self.session_of("alpha")))
        self.ok("send", "alpha", "FINAL SECRET only for the user", "--kind", "note", "--task", "t-u")
        self.wait_until(lambda: len(self.acts(self.session_of("alpha"))) > before, 15, "alpha read the note")
        time.sleep(2)
        leaked = [m for m in self.msgs() if m.get("to") == "beta" and "SECRET only for the user" in (m.get("body") or "")]
        self.assertFalse(leaked, leaked)

    def test_b_two_answered_agents_do_not_talk_without_end(self):
        """b) Each answered the other with pros reply; every turn ends with a sentence. Talk must stop."""
        self.env["FAKE_CHATTY"] = "Noted, nothing to do."
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "ECHO a", "--task", "t-a", as_pro="beta")
        self.ok("send", "beta", "ECHO b", "--task", "t-b", as_pro="alpha")
        self.wait_until(lambda: self.task_row("t-a")["state"] == "answered" and self.task_row("t-b", "beta")["state"] == "answered",
                        20, "both answered")
        time.sleep(8)
        n = len(self.msgs())
        turns = sum(len(self.acts(s)) for s in self.sessions_alive())
        self.assertLessEqual(n, 8, [(m["from"], m["to"], m["kind"], m["task"], (m.get("body") or "")[:60]) for m in self.msgs()])
        self.assertLessEqual(turns, 6, turns)

    def test_same_id_twice_a_silent_second_question_hits_the_deadline(self):
        """A second question with the same --task id waits for its own answer. Silence ends as in 03ffec5."""
        self.summon("alpha")
        self.ok("send", "alpha", "ECHO first-answer", "--task", "t-q")
        self.wait_until(lambda: self.task_row("t-q")["state"] == "answered", 20, "first answer")
        time.sleep(1)
        self.ok("send", "alpha", "SECOND question\nNOREPLY", "--task", "t-q", "--deadline", "8")
        self.wait_until(lambda: self.task_row("t-q")["state"] == "injected", 15, "second question delivered")
        end = time.time() + 20
        while time.time() < end:
            self.pro("pump")
            notes = [m["body"] for m in self.msgs() if m["task"] == "t-q" and m["kind"] == "note"]
            if any("got no answer by its deadline" in n for n in notes):
                break
            time.sleep(0.4)
        notes = [m["body"] for m in self.msgs() if m["task"] == "t-q" and m["kind"] == "note"]
        self.assertTrue(any("got no answer by its deadline" in n for n in notes), notes)
        self.assertNotEqual(self.task_row("t-q")["state"], "answered", self.task_row("t-q"))

    def test_two_dialogs_each_raise_their_own_alarm(self):
        """Ordinary usage-limit words on screen must not swallow a second permission-dialog alarm."""
        self.summon("alpha")
        line = "app.log:12: You've hit your usage limit. Resets at 5pm"
        self.ok("send", "alpha", "SHOW %s\nECHO ok" % line, "--task", "t-l")
        self.wait_until(lambda: self.task_row("t-l")["state"] == "answered", 20, "show answered")
        for i in (1, 2):
            self.ok("send", "alpha", "PERMIT 6\nECHO ok", "--task", "t-p%d" % i)
            self.wait_until(lambda i=i: self.task_row("t-p%d" % i)["state"] in ("injected", "answered"), 15, "dialog task delivered")
            self.wait_until(lambda: [r for r in json.loads(self.ok("team", "--json").stdout) if r["name"] == "alpha"][0]["state"] == "dialog",
                            15, "dialog %d" % i)
            self.pro("pump")
            self.pro("pump")
            self.wait_until(lambda i=i: self.task_row("t-p%d" % i)["state"] == "answered", 20, "dialog %d done" % i)
            time.sleep(1)
            self.pro("pump")
        alarms = [m for m in self.msgs() if m["kind"] == "note" and "needs attention" in m.get("body", "") and "dialog" in m.get("body", "")]
        self.assertEqual(len(alarms), 2, [m["body"] for m in alarms])


if __name__ == "__main__":
    unittest.main()
