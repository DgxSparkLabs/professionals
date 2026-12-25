"""Job lines for the watch box: --job on a task, follow-ups, pros now, one hook reminder.  Fake sessions only."""
import json
import time
import unittest

from helpers import ProTestCase


OPENINGS = (
    "Step: second.",
    "Lead, 23 December, 23:40.",
    "Reading: very good, it is in the list for the morning.",
)


class JobLine(ProTestCase):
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

    def test_send_job_is_kept_and_a_task_without_job_still_goes_and_says_how(self):
        self.summon("alpha")
        job = "makes the single sign-in for all containers"
        r = self.ok("send", "alpha", "SLEEP 6\nNOREPLY", "--task", "t-job1", "--job", job)
        self.assertIn("sent ", r.stdout)
        self.wait_until(lambda: any(m["task"] == "t-job1" and m["state"] == "injected" for m in self.msgs()), 15, "task with job")
        self.assertEqual(self.team_row("alpha").get("job_line"), job)
        r = self.pro("send", "alpha", "ECHO still-sent", "--job", "x" * 121)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("job line left out", r.stderr)
        r = self.pro("send", "beta", "SLEEP 4\nNOREPLY", "--task", "t-job2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--job", r.stdout)
        self.assertIn("send", r.stdout)
        hint = [ln for ln in r.stdout.splitlines() if "--job" in ln][0]
        self.assertIn('"the task"', hint)

    def test_job_refuses_task_codes_paths_and_commands(self):
        self.summon("alpha")
        for i, (bad, word) in enumerate((("still on t-6e0e9de5", "task"),
                                         ("editing /srv/work/secret notes", "path"),
                                         ("running python3 -m unittest discover", "command"),
                                         ("fixes the CI/CD job", "path"),
                                         ("python 3", "command"))):
            r = self.pro("send", "alpha", "ECHO kept-%d" % i, "--task", "t-badjob%d" % i, "--job", bad)
            self.assertEqual(r.returncode, 0, bad + "\n" + r.stdout + r.stderr)
            self.assertIn("job line left out", r.stderr)
            self.assertRegex(r.stderr.lower(), word)
            self.wait_until(lambda t="t-badjob%d" % i: any(m["task"] == t and m["kind"] == "task" for m in self.msgs()),
                            15, "task with refused job still stored")
            stored = [m for m in self.msgs() if m["task"] == "t-badjob%d" % i and m["kind"] == "task"][0]
            self.assertFalse(stored.get("job"), stored)

    def test_follow_up_does_not_change_the_job_new_task_with_job_does_now_wins_while_newer(self):
        self.summon("alpha")
        self.ok("send", "alpha", "SLEEP 10\nNOREPLY", "--task", "t-f1", "--job", "makes the single sign-in for all containers")
        self.wait_until(lambda: any(m["task"] == "t-f1" and m["state"] == "injected" for m in self.msgs()), 15, "first task")
        self.ok("send", "alpha", "keep going", "--kind", "note", "--task", "t-f1")
        time.sleep(0.5)
        self.assertEqual(self.team_row("alpha").get("job_line"), "makes the single sign-in for all containers")
        env = self.as_agent("alpha")
        self.ok("now", "trying the made-up login after a restart", env=env)
        row = self.team_row("alpha")
        self.assertEqual(row.get("now_line"), "trying the made-up login after a restart")
        self.assertGreaterEqual(float(row.get("now_line_at") or 0), float(row.get("job_at") or 0))
        self.wait_until(lambda: any(m["task"] == "t-f1" and m["kind"] == "reply" for m in self.msgs())
                        or self.team_row("alpha").get("activity") == "ready", 20, "first task ended")
        self.ok("send", "alpha", "SLEEP 6\nECHO done", "--task", "t-f2", "--job", "writes the night watch of who is live")
        self.wait_until(lambda: any(m["task"] == "t-f2" and m["state"] == "injected" for m in self.msgs()), 20, "second task")
        row = self.team_row("alpha")
        self.assertEqual(row.get("job_line"), "writes the night watch of who is live")
        self.assertFalse(row.get("now_line"))
        self.wait_until(lambda: [m for m in self.msgs() if m["task"] == "t-f2" and m["kind"] == "task"][0]["state"] == "answered",
                        20, "second task answered")
        self.assertFalse(self.team_row("alpha").get("job_line"), self.team_row("alpha"))

    def test_failover_keeps_the_job(self):
        self.summon("alpha")
        job = "makes the single sign-in for all containers"
        self.ok("send", "alpha", "SLEEP 1\nCRASH", "--task", "t-fojob", "--job", job)

        def rerun_kept_job():
            self.pro("pump")
            return any(m["task"] == "t-fojob" and m["kind"] == "task" and m.get("job") == job
                       and int(m.get("attempt") or 1) > 1 for m in self.msgs())

        self.wait_until(rerun_kept_job, 30, "failover kept the job")

    def test_hook_tells_once_per_task_when_there_is_no_job_line(self):
        self.summon("alpha", env={"FAKE_NOHOOKS": "1"})
        self.ok("send", "alpha", "SLEEP 8\nNOREPLY", "--task", "t-nudge")
        self.wait_until(lambda: any(m["task"] == "t-nudge" and m["state"] == "injected" for m in self.msgs()), 15, "task without job")
        env = self.as_agent("alpha")
        mid = [m["id"] for m in self.msgs() if m["task"] == "t-nudge" and m["kind"] == "task"][0]
        first = self.ok("hook", "userpromptsubmit", input=json.dumps({
            "prompt": "[pro-msg id=%s from=user to=alpha task=t-nudge kind=task]" % mid}), env=env).stdout
        self.assertIn("pros now", first)
        second = self.ok("hook", "userpromptsubmit", input=json.dumps({
            "prompt": "[pro-msg id=%s from=user to=alpha task=t-nudge kind=task] again" % mid}), env=env).stdout
        self.assertNotIn("pros now", second)

    def test_message_openings_are_never_the_job(self):
        self.summon("alpha")
        self.ok("send", "alpha", OPENINGS[0] + "\nSLEEP 6\nNOREPLY", "--task", "t-open")
        self.wait_until(lambda: any(m["task"] == "t-open" and m["state"] == "injected" for m in self.msgs()), 15, "opening task")
        row = self.team_row("alpha")
        job = self.mod_job(row)
        self.assertNotIn("Step: second", job)
        self.assertNotIn(OPENINGS[0], job)
        self.assertTrue(job.startswith("job not named; ") or job == "has not said what it does", job)

    def mod_job(self, row):
        from helpers import load_pros
        import os
        import tempfile
        mod = load_pros(os.path.join(tempfile.mkdtemp(prefix="jobline-"), "home"))
        return mod.watch_job(row)


if __name__ == "__main__":
    unittest.main()
