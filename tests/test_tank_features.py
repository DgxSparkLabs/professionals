"""0.10.0: agents registering agents, start window, memory guard, session mode, plugins, no built-in sub-agents, team --tree."""
import json
import os
import time
import unittest
from helpers import *


def reg(home):
    with open(os.path.join(home, "registry.json")) as f:
        return json.load(f)["entries"]


def _sess(self, name):
    return [s for s in self.sessions_alive() if s == "pro-" + name or s.startswith("pro-%s--" % name)][0]


ProTestCase.sess = _sess


class StartWindow(ProTestCase):
    def test_summon_window_s_sets_the_budget_window(self):
        self.config({"summon_budget_per_hour": 1, "summon_window_s": 30})
        self.summon("alpha")
        self.ok("stop", "alpha")
        r = self.pro("summon", "alpha")
        self.assertEqual(r.returncode, 4)
        self.assertIn("per 30 s", r.stderr)
        time.sleep(30.3)
        self.summon("alpha")  # the start left the window

    def test_summon_budget_alias_wins(self):
        self.config({"summon_budget": 1, "summon_budget_per_hour": 99})
        self.summon("alpha")
        r = self.pro("summon", "beta")
        self.assertEqual(r.returncode, 4)
        self.assertIn("budget", r.stderr)


class MemoryGuard(ProTestCase):
    def meminfo(self, kb):
        p = os.path.join(self.tmp, "meminfo")
        with open(p, "w") as f:
            f.write("MemTotal:       32000000 kB\nMemFree:          100000 kB\nMemAvailable:   %8d kB\n" % kb)
        return {"PRO_MEMINFO": p}

    def test_low_memory_refuses_a_start(self):
        self.config({"min_free_mb": 1500})
        env = self.meminfo(500 * 1024)
        r = self.pro("summon", "alpha", env=env)
        self.assertEqual(r.returncode, 4)
        self.assertIn("low memory: 500 MB available, min_free_mb is 1500", r.stderr)
        self.assertEqual(self.sessions_alive(), [])
        r = self.pro("send", "alpha", "ECHO hi", env=env)  # a wake is refused before anything is stored
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.msgs(), [])
        self.summon("alpha", env=self.meminfo(4000 * 1024))

    def test_zero_turns_the_guard_off(self):
        self.config({"min_free_mb": 0})
        self.summon("alpha", env=self.meminfo(10 * 1024))

    def test_default_is_1500(self):
        mod = load_pros(self.home)
        self.assertEqual(mod.DEFAULTS["min_free_mb"], 1500)


class SessionMode(ProTestCase):
    def starts(self, name):
        return [r for r in self.history(name) if r.get("ev") == "start"]

    def send_wait(self, *args):
        t = self.task_of(self.ok("send", *args).stdout)
        self.ok("wait", t, "--timeout", "30")

    def test_fresh_entry_starts_a_session_per_task_and_keep_overrides(self):
        d = self.make_folder("fr")
        self.ok("add", d, "--session", "fresh")
        self.assertEqual(reg(self.home)["fr"]["session"], "fresh")
        self.send_wait("fr", "ECHO one")
        self.send_wait("fr", "ECHO two")
        self.assertEqual(len(self.starts("fr")), 2)
        self.send_wait("fr", "ECHO three", "--keep")
        self.assertEqual(len(self.starts("fr")), 2)
        r = self.pro("send", "fr", "ECHO x", "--keep", "--fresh")
        self.assertEqual(r.returncode, 2)

    def test_kept_is_the_default(self):
        d = self.make_folder("kp")
        self.ok("add", d)
        self.send_wait("kp", "ECHO one")
        self.send_wait("kp", "ECHO two")
        self.assertEqual(len(self.starts("kp")), 1)


class Plugins(ProTestCase):
    def install(self, plugin, market):
        pdir = os.path.join(self.tmp, "plugcache", market, plugin)
        os.makedirs(os.path.join(pdir, ".claude-plugin"), exist_ok=True)
        root = os.path.join(self.fakehome, ".claude", "plugins")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "installed_plugins.json"), "w") as f:
            json.dump({"version": 2, "plugins": {"%s@%s" % (plugin, market): [{"scope": "project", "installPath": pdir, "lastUpdated": "2026-01-01"}]}}, f)
        return pdir

    def plugin_dirs(self, argv):
        return [argv[i + 1] for i, x in enumerate(argv) if x == "--plugin-dir"]

    def test_config_plugin_loads_in_every_session(self):
        pdir = self.install("selfcompact", "selfcompact")
        self.config({"plugins": ["selfcompact@selfcompact=example/claude-selfcompact"]})
        self.summon("alpha")
        d = self.make_folder("pl")
        self.ok("add", d)
        self.summon("pl")
        self.assertIn(pdir, self.plugin_dirs(self.argv_info(self.sess("alpha"))["argv"]))
        self.assertIn(pdir, self.plugin_dirs(self.argv_info("pro-pl")["argv"]))

    def test_entry_plugin_and_marketplace_clone(self):
        loc = os.path.join(self.tmp, "mkt")
        os.makedirs(os.path.join(loc, ".claude-plugin"))
        os.makedirs(os.path.join(loc, "plugins", "tool"))
        with open(os.path.join(loc, ".claude-plugin", "marketplace.json"), "w") as f:
            json.dump({"name": "m", "plugins": [{"name": "tool", "source": "./plugins/tool"}, {"name": "esc", "source": "../.."},
                                                {"name": "sib", "source": "../mkt-evil"}]}, f)
        os.makedirs(os.path.join(self.tmp, "mkt-evil"))  # a sibling whose path starts with the clone's path
        root = os.path.join(self.fakehome, ".claude", "plugins")
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "known_marketplaces.json"), "w") as f:
            json.dump({"m": {"source": {"source": "github", "repo": "example/m"}, "installLocation": loc}}, f)
        d = self.make_folder("pe")
        self.ok("add", d, "--plugin", "tool@m", "--plugin", "esc@m", "--plugin", "sib@m")
        r = self.summon("pe")
        dirs = self.plugin_dirs(self.argv_info("pro-pe")["argv"])
        self.assertIn(os.path.join(loc, "plugins", "tool"), dirs)
        self.assertEqual([x for x in dirs if x.startswith(self.tmp)], [os.path.join(loc, "plugins", "tool")])  # never a source outside the clone
        self.assertIn("esc@m not found", r.stderr)
        self.assertIn("sib@m not found", r.stderr)

    def test_missing_plugin_warns_and_bad_spec_refused(self):
        d = self.make_folder("pm")
        r = self.pro("add", d, "--plugin", "not a spec")
        self.assertEqual(r.returncode, 2)
        self.ok("add", d, "--plugin", "ghost@nowhere")
        r = self.summon("pm")
        self.assertIn("ghost@nowhere not found", r.stderr)


class NoSubagents(ProTestCase):
    def test_entry_option_denies_agent_tools(self):
        d = self.make_folder("ns")
        self.ok("add", d, "--deny-subagents", "on")
        self.summon("ns")
        info = self.argv_info("pro-ns")
        deny = json.loads(info["--settings"])["permissions"]["deny"]
        self.assertIn("Agent", deny)
        self.assertIn("Task", deny)
        self.assertIn("Built-in sub-agents", info["--append-system-prompt-file"])

    def test_global_option_and_entry_off(self):
        self.config({"deny_subagents": True})
        self.summon("alpha")
        self.assertIn("Agent", json.loads(self.argv_info(self.sess("alpha"))["--settings"])["permissions"]["deny"])
        d = self.make_folder("on")
        self.ok("add", d, "--deny-subagents", "off")
        self.summon("on")
        self.assertNotIn("Agent", json.loads(self.argv_info("pro-on")["--settings"])["permissions"]["deny"])

    def test_default_keeps_agent_tools(self):
        self.summon("alpha")
        self.assertNotIn("Agent", json.loads(self.argv_info(self.sess("alpha"))["--settings"])["permissions"]["deny"])


class AgentsAddAgents(ProTestCase):
    def setUp(self):
        super().setUp()
        self.parent = self.make_folder("lead")
        self.ok("add", self.parent, "--name", "lead", "--allow", "Bash(make*)", "--deny", "secret")
        self.sub = os.path.join(self.parent, "helpers", "w1")
        os.makedirs(self.sub)
        with open(os.path.join(self.sub, "CLAUDE.md"), "w") as f:
            f.write("# w1\n")

    def test_pro_registers_a_subfolder_with_inherited_limits(self):
        self.ok("add", self.sub, "--name", "w1", as_pro="lead")
        e = reg(self.home)["w1"]
        self.assertEqual((e["parent"], e["depth"], e["added_by"]), ("lead", 1, "pro"))
        self.assertEqual(e["allow"], ["Bash(make*)"])
        self.assertIn(os.path.join(self.parent, "secret"), e["deny_paths"])
        self.summon("w1", as_pro="lead")
        self.ok("remove", "w1", as_pro="lead")
        self.assertNotIn("w1", reg(self.home))

    def test_refusals(self):
        out = self.make_folder("elsewhere")
        r = self.pro("add", out, "--name", "x1", as_pro="lead")
        self.assertEqual(r.returncode, 4)
        self.assertIn("may register only folders inside its own folder", r.stderr)
        for flags in (["--allow", "Bash(rm*)"], ["--trust-code"], ["--mode", "default"], ["--force"], ["--deny-subagents", "off"]):
            r = self.pro("add", self.sub, "--name", "x2", *flags, as_pro="lead")
            self.assertEqual(r.returncode, 4, flags)
        hooked = os.path.join(self.parent, "hooked")
        os.makedirs(os.path.join(hooked, ".claude"))
        with open(os.path.join(hooked, ".claude", "settings.json"), "w") as f:
            json.dump({"hooks": {"Stop": []}, "permissions": {"allow": ["Bash(*)"]}}, f)
        r = self.pro("add", hooked, "--name", "x3", as_pro="lead")
        self.assertEqual(r.returncode, 4)
        self.assertIn("only the user may register", r.stderr)
        r = self.pro("add", self.sub, "--name", "x4", env={"PRO_SESSION": "pro-lead"})  # no name: the user-only gate
        self.assertEqual(r.returncode, 4)
        self.assertIn("only the user", r.stderr)
        r = self.pro("remove", "lead", as_pro="lead")
        self.assertEqual(r.returncode, 4)
        self.assertIn("lead", reg(self.home))

    def test_cap_depth_switch_and_ownership(self):
        self.config({"agent_add_max": 1, "max_depth": 1})
        self.ok("add", self.sub, "--name", "w1", as_pro="lead")
        other = os.path.join(self.parent, "helpers", "w2")
        os.makedirs(other)
        open(os.path.join(other, "CLAUDE.md"), "w").close()
        r = self.pro("add", other, "--name", "w2", as_pro="lead")
        self.assertEqual(r.returncode, 4)
        self.assertIn("agent_add_max 1", r.stderr)
        deep = os.path.join(self.sub, "deep")
        os.makedirs(deep)
        open(os.path.join(deep, "CLAUDE.md"), "w").close()
        r = self.pro("add", deep, "--name", "w3", as_pro="w1")
        self.assertEqual(r.returncode, 4)
        self.assertIn("max_depth", r.stderr)
        self.ok("add", other, "--name", "mine")  # the user's own
        sib = self.make_folder("sib")
        self.ok("add", sib, "--name", "sib")
        r = self.pro("add", sib, "--name", "sib", "--refresh", as_pro="lead")
        self.assertEqual(r.returncode, 4)
        self.config({"agent_add": False})
        r = self.pro("add", self.sub, "--name", "w9", as_pro="lead")
        self.assertIn("agent_add is off", r.stderr)
        self.assertEqual(r.returncode, 4)

    def test_add_root_lets_it_register_elsewhere(self):
        runs = os.path.join(self.tmp, "runs")
        run1 = os.path.join(runs, "run1")
        os.makedirs(run1)
        open(os.path.join(run1, "CLAUDE.md"), "w").close()
        self.ok("add", self.parent, "--name", "lead", "--add-root", runs)
        self.ok("add", run1, "--name", "r1", as_pro="lead")
        r = self.pro("add", self.parent, "--name", "lead", "--add-root", "/", as_pro="lead")
        self.assertEqual(r.returncode, 4)


class TeamTree(ProTestCase):
    def mod(self):
        return load_pros(self.home)

    def write(self, rows):
        p = os.path.join(self.tmp, "t.jsonl")
        with open(p, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
        return p

    def test_transcript_doing_and_tokens(self):
        m = self.mod()
        use = {"input_tokens": 10, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5, "output_tokens": 7}
        p = self.write([
            {"type": "user", "message": {"role": "user", "content": "go"}},
            {"type": "assistant", "message": {"id": "a1", "usage": use, "content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/x/notes.md"}}]}},
            {"type": "assistant", "message": {"id": "a1", "usage": use, "content": [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "cd /x && pytest -q"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1"}]}}])
        kind, name, inp, _ = m.transcript_doing(p)
        self.assertEqual((kind, name), ("tool", "Bash"))
        self.assertEqual(m.tool_words(name, inp), ("command", "command: pytest -q"))
        self.assertEqual(m.tool_words("Bash", {"command": "pros wait t-1 --timeout 90"})[0], "helper")
        self.assertEqual(m.tool_words("Agent", {"description": "scan"})[0], "helper")
        self.assertEqual(m.tool_words("Bash", {"command": "pros send --task t-9 beta hi"}), ("tool", "sending a task to beta"))
        self.assertEqual(m.transcript_tokens(p, "k"), 122)  # the two lines of message a1 count once
        with open(p, "a") as f:
            f.write(json.dumps({"type": "assistant", "message": {"id": "a2", "usage": {"output_tokens": 3}, "content": []}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2"}]}}) + "\n")
        self.assertEqual(m.transcript_tokens(p, "k"), 125)  # incremental: only the new lines are read
        self.assertEqual(m.transcript_doing(p)[0], "thinking")

    def test_causes(self):
        m = self.mod()
        base = {"name": "a", "state": "busy", "reason": "", "bg": 0, "waiting_on": [], "doing": {}}
        c = lambda **kw: m.row_cause(dict(base, **kw), 600)
        self.assertEqual(c(activity="working", doing={"kind": "tool", "words": "Read x", "since_s": 1}), ("working", "Read x"))
        self.assertEqual(c(activity="working")[0], "working")
        self.assertEqual(c(activity="working", doing={"kind": "command", "words": "command: make", "since_s": 40})[0], "waiting")
        w = [{"to": "b", "task": "t-1", "age_s": 30, "state": "injected"}]
        self.assertEqual(c(activity="working", waiting_on=w, doing={"kind": "helper", "words": "pros wait t-1", "since_s": 30}),
                         ("waiting", "waiting on b (task t-1, 0m30s)"))
        self.assertEqual(c(activity="working", doing={"kind": "tool", "words": "Read x", "since_s": 900})[0], "stuck")
        self.assertEqual(c(activity="waiting", state="idle", bg=2)[0], "background")
        self.assertEqual(c(activity="ready", state="idle"), ("ready", "ready: accepting input"))
        self.assertEqual(c(activity="ready", state="idle", waiting_on=w)[0], "waiting")
        self.assertEqual(c(activity="needs approval", state="dialog", reason="permission dialog")[0], "blocked")
        self.assertEqual(c(activity="stuck", state="stuck", reason="no activity")[0], "stuck")
        self.assertEqual(c(activity="limit", state="limit")[0], "blocked")
        self.assertEqual(c(activity="ready", state="idle", undelivered=2, reason="free, but 2 unread message(s) not delivered: x"),
                         ("blocked", "free, but 2 unread message(s) not delivered: x"))

    def test_tree_lines(self):
        m = self.mod()
        rows = [{"name": "a", "summoner": "user", "cause": "thinking", "cause_color": "working", "tokens": 1500},
                {"name": "b", "summoner": "a", "cause": "ready: accepting input", "cause_color": "ready", "tokens": 0}]
        edges = [{"from": "user", "to": "a", "task": "t-1", "state": "injected", "age_s": 9, "secs": 9},
                 {"from": "a", "to": "b", "task": "t-2", "state": "answered", "age_s": 5, "secs": 3},
                 {"from": "b", "to": "c", "task": "t-3", "state": "queued", "age_s": 1, "secs": 1}]
        lines = m.tree_lines(rows, edges, color=False)
        self.assertEqual(lines[0], "user")
        self.assertTrue(lines[1].startswith("\u2514\u2500 a  thinking 1.5k tok [task t-1 open"), lines)
        self.assertTrue(lines[2].startswith("   \u2514\u2500 b  ready: accepting input [task t-2 done"), lines)
        self.assertIn("c  stopped (no live session)", lines[3])
        colored = m.tree_lines(rows, edges, color=True)
        self.assertIn("\033[32mthinking\033[0m", colored[1])

    def test_tree_keeps_professionals_that_called_each_other(self):
        """The user's own call is outside the window and lead and walker sent each other tasks: nobody is a root, yet all show once."""
        m = self.mod()
        rows = [{"name": n, "summoner": by, "cause": "thinking", "cause_color": "working", "tokens": 0}
                for n, by in (("helper", "walker"), ("lead", "user"), ("walker", "lead"))]
        edges = [{"from": f, "to": t, "task": k, "state": "injected", "age_s": 9, "secs": 9}
                 for f, t, k in (("lead", "walker", "t-1"), ("walker", "lead", "t-2"), ("walker", "helper", "t-3"))]
        lines = m.tree_lines(rows, edges, color=False)
        self.assertEqual([x for x in lines if x.startswith("lead  ")], ["lead  thinking"], lines)
        self.assertEqual(sum("walker  " in x for x in lines), 1, lines)
        self.assertEqual(sum("helper  " in x for x in lines), 1, lines)

    def test_live_tree_shows_who_waits_on_whom(self):
        self.summon("alpha")
        self.summon("beta")
        self.ok("send", "alpha", "SEND beta SLEEP 6\nNOREPLY")
        self.wait_until(lambda: any(x["from"] == "alpha" and x["to"] == "beta" for x in self.msgs()), 15, "alpha sent to beta")
        sess = [s for s in self.sessions_alive() if s.startswith("pro-beta")][0]
        with open(os.path.join(self.fakedir, sess + ".sid")) as f:
            sid = f.read().strip()
        tp = os.path.join(self.fakehome, ".claude", "projects", "-fake-" + sess, sid + ".jsonl")
        with open(tp, "a") as f:
            f.write(json.dumps({"type": "assistant", "message": {"id": "z", "usage": {"input_tokens": 40, "output_tokens": 2}, "content": []}}) + "\n")
        d = json.loads(self.ok("team", "--tree", "--json").stdout)
        pairs = {(e["from"], e["to"]) for e in d["edges"]}
        self.assertIn(("user", "alpha"), pairs)
        self.assertIn(("alpha", "beta"), pairs)
        nodes = {n["name"]: n for n in d["nodes"]}
        self.assertEqual(nodes["alpha"]["waiting_on"][0]["to"], "beta")
        self.assertIn("waiting on beta", nodes["alpha"]["cause"])
        self.assertEqual(nodes["beta"]["tokens"], 42)
        for n in nodes.values():
            self.assertIn(n["cause_color"], ("working", "starting", "waiting", "background", "ready", "blocked", "stuck", "stopped"))
        text = self.ok("team", "--tree", "--color", "never").stdout
        self.assertIn("alpha", text)
        self.assertNotIn("\033[", text)
        self.assertIn("\033[", self.ok("team", "--tree", "--color", "always").stdout)
        plain = self.ok("team").stdout
        self.assertIn("TOKENS", plain)
        self.assertIn("> alpha: waiting on beta", plain)


if __name__ == "__main__":
    unittest.main()
