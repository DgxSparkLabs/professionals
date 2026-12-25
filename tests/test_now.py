"""pros now: an agent says in one plain line what it makes and how far it is.  Fake sessions only."""
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import FAKE, HERE, PRO, ProTestCase

FAKE_PI = os.path.join(HERE, "fake_pi.py")


class NowLine(ProTestCase):
    def session_of(self, name):
        hits = [x for x in self.sessions_alive() if x.startswith("pro-" + name)]
        self.assertTrue(hits, self.sessions_alive())
        return hits[0]

    def as_agent(self, name):
        return {"PRO_SELF": name, "PRO_SESSION": self.session_of(name)}

    def team_row(self, name):
        rows = json.loads(self.ok("team", "--json").stdout)
        hit = [r for r in rows if r["name"] == name]
        self.assertTrue(hit, rows)
        return hit[0]

    def test_set_show_clear_and_team_json(self):
        self.summon("alpha")
        env = self.as_agent("alpha")
        line = "one sign-in for all containers: works with a made-up login"
        self.ok("now", line, env=env)
        shown = self.ok("now", env=env).stdout
        self.assertIn(line, shown)
        row = self.team_row("alpha")
        self.assertEqual(row.get("now_line"), line)
        self.assertTrue(row.get("now_line_at"))
        self.assertAlmostEqual(float(row["now_line_at"]), time.time(), delta=30)
        self.ok("now", "--clear", env=env)
        row = self.team_row("alpha")
        self.assertFalse(row.get("now_line"))
        shown = self.ok("now", env=env).stdout
        self.assertNotIn(line, shown)

    def test_refuses_long_text_task_codes_paths_and_commands(self):
        self.summon("alpha")
        env = self.as_agent("alpha")
        r = self.pro("now", "x" * 121, env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("120", r.stderr + r.stdout)
        r = self.pro("now", "still on t-6e0e9de5", env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex((r.stderr + r.stdout).lower(), r"task")
        r = self.pro("now", "editing /srv/work/secret notes", env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex((r.stderr + r.stdout).lower(), r"path")
        r = self.pro("now", "running python3 -m unittest discover", env=env)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex((r.stderr + r.stdout).lower(), r"command")
        self.assertFalse(self.team_row("alpha").get("now_line"))

    def test_gone_when_a_new_task_arrives_and_when_the_session_ends(self):
        self.summon("alpha")
        env = self.as_agent("alpha")
        self.ok("send", "alpha", "SLEEP 8\nECHO first", "--task", "t-now1")
        self.wait_until(lambda: any(m["task"] == "t-now1" and m["state"] == "injected" for m in self.msgs()), 15, "first task")
        self.ok("now", "holding the first piece until the restart", env=env)
        self.assertEqual(self.team_row("alpha").get("now_line"), "holding the first piece until the restart")
        self.wait_until(lambda: any(m["task"] == "t-now1" and m["kind"] == "reply" for m in self.msgs()), 20, "first reply")
        self.ok("send", "alpha", "SLEEP 6\nECHO second", "--task", "t-now2")
        self.wait_until(lambda: any(m["task"] == "t-now2" and m["state"] == "injected" for m in self.msgs()), 20, "second task")
        self.assertFalse(self.team_row("alpha").get("now_line"))
        env = self.as_agent("alpha")
        self.ok("now", "on the second piece, writing the tests", env=env)
        self.ok("stop", "alpha")
        self.summon("alpha")
        self.assertFalse(self.team_row("alpha").get("now_line"))

    def test_only_an_agent_says_it_about_itself(self):
        r = self.pro("now", "the user is not an agent")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_summoned_professional_is_told_to_run_pros_now(self):
        self.summon("alpha")
        self.ok("send", "alpha", "ECHO ready", "--task", "t-nowask")
        self.wait_until(lambda: any(l.startswith("NOW ") for l in self.fake_log(self.session_of("alpha"))), 15, "task delivered")
        self.assertIn("NOW yes", self.fake_log(self.session_of("alpha")))

    def test_a_joined_session_is_not_told_to_run_pros_now(self):
        """Checker: sessions that joined by pros join cannot run pros now."""
        e = dict(self.env)
        self.addCleanup(subprocess.run, ["tmux", "-L", self.sock + "-own", "kill-server"], capture_output=True)
        cmd = ["tmux", "-L", self.sock + "-own", "-f", "/dev/null", "new-session", "-d", "-s", "lead", "-x", "200", "-y", "50"]
        for k in ("PRO_HOME", "PRO_TMUX_SOCKET", "PRO_MARKETPLACE", "FAKE_DIR", "FAKE_PRO", "HOME", "PRO_NO_AUTO", "PRO_CLAUDE_BIN"):
            cmd += ["-e", "%s=%s" % (k, e[k])]
        subprocess.run(cmd + [sys.executable, FAKE, "-n", "lead"], check=True, env=e)
        self.wait_until(lambda: "START" in self.fake_log("lead"), 15, "plain session up")
        subprocess.run(["tmux", "-L", self.sock + "-own", "send-keys", "-t", "=lead:", "-l", "RUN join lead"], check=True, env=e)
        time.sleep(0.3)
        subprocess.run(["tmux", "-L", self.sock + "-own", "send-keys", "-t", "=lead:", "Enter"], check=True, env=e)
        self.wait_until(lambda: any(l.startswith("RUN 0 joined as lead") for l in self.fake_log("lead")), 20, "join ran")
        self.ok("send", "lead", "ECHO joined-got-it", "--task", "t-joinow")
        self.wait_until(lambda: any(l.startswith("NOW ") for l in self.fake_log("lead")), 20, "task pasted to joined session")
        self.assertIn("NOW no", self.fake_log("lead"))
        r = self.pro("now", "the joined session cannot say this")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_pi_is_not_told_to_run_pros_now(self):
        """Checker: pi reads that it must not use a shell command."""
        self.config({"harnesses": {"pi": {"bin": "%s %s" % (sys.executable, FAKE_PI), "path_add": []}}})
        d = self.make_folder("piw", agents="# piw\nAnswer briefly.\n")
        self.ok("add", d, "--harness", "pi")
        self.summon("piw")
        self.ok("send", "piw", "ECHO from-pi", "--task", "t-pinow")
        logs = [os.path.join(self.fakedir, n) for n in os.listdir(self.fakedir) if n.endswith(".pilog")]
        self.wait_until(lambda: any(os.path.exists(p) and any(l.startswith("NOW ") for l in open(p)) for p in
                                    [os.path.join(self.fakedir, n) for n in os.listdir(self.fakedir) if n.endswith(".pilog")]),
                        20, "pi prompt")
        logp = [os.path.join(self.fakedir, n) for n in os.listdir(self.fakedir) if n.endswith(".pilog")][0]
        lines = open(logp).read().splitlines()
        self.assertIn("NOW no", lines)
        prompt_files = [os.path.join(self.fakedir, n) for n in os.listdir(self.fakedir) if n.endswith(".prompt")]
        self.assertTrue(prompt_files, os.listdir(self.fakedir))
        prompt = open(prompt_files[0]).read()
        self.assertIn("Never use a shell command", prompt)
        self.assertNotIn(' now "', prompt)


if __name__ == "__main__":
    unittest.main()
