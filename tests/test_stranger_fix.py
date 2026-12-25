"""Stranger faults: unsandboxed retry, tmux home, sign-in, claims, docs."""
import json
import os
import subprocess
import sys
import time
import unittest

from helpers import HERE, PRO, ProTestCase, load_pros

ROOT = os.path.dirname(HERE)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class SandboxRetry(ProTestCase):
    def test_settings_keep_the_unsandboxed_retry_unless_config_refuses_it(self):
        self.config({"sandbox": "on"})
        mod = load_pros(self.home)
        persona = {"tools": ["Read"], "may_summon": True}
        st, _, sandboxed = mod.build_settings(persona, False, "bypassPermissions")
        self.assertTrue(sandboxed)
        self.assertIs(st["sandbox"].get("allowUnsandboxedCommands"), True)
        folder = {"allow": [], "deny_paths": [], "path": self.proj, "kind": "folder"}
        fst = mod.build_folder_settings(folder, self.proj, "bypassPermissions", {"allow": []}, True)
        self.assertIs(fst["sandbox"].get("allowUnsandboxedCommands"), True)
        self.config({"allow_unsandboxed_commands": False})
        st2, _, _ = mod.build_settings(persona, False, "bypassPermissions")
        self.assertIs(st2["sandbox"].get("allowUnsandboxedCommands"), False)

    def test_readme_says_the_retry_stays_until_the_switch_is_off(self):
        text = read(os.path.join(ROOT, "README.md"))
        self.assertIn("allowUnsandboxedCommands", text)
        self.assertIn("allow_unsandboxed_commands", text)
        self.assertIn("repeat a failed command outside the sandbox", text)


class TmuxHome(ProTestCase):
    def sock_of(self, home):
        env = dict(self.env, PRO_HOME=home)
        env.pop("PRO_TMUX_SOCKET", None)
        code = ("import importlib.machinery, importlib.util\n"
                "ld = importlib.machinery.SourceFileLoader('m', %r)\n"
                "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('m', ld))\n"
                "ld.exec_module(m)\n"
                "print(m.sock())\n") % PRO
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_the_default_home_keeps_the_socket_name_professionals(self):
        env_home = os.path.join(self.fakehome, ".professionals")
        os.makedirs(env_home, exist_ok=True)
        self.assertEqual(self.sock_of(env_home), "professionals")
        bare = dict(self.env)
        bare.pop("PRO_TMUX_SOCKET", None)
        bare.pop("PRO_HOME", None)
        code = ("import importlib.machinery, importlib.util\n"
                "ld = importlib.machinery.SourceFileLoader('m', %r)\n"
                "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('m', ld))\n"
                "ld.exec_module(m)\n"
                "print(m.sock())\n") % PRO
        r = subprocess.run([sys.executable, "-c", code], env=bare, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "professionals")

    def test_two_homes_do_not_share_the_default_socket(self):
        a = os.path.join(self.tmp, "home-a")
        b = os.path.join(self.tmp, "home-b")
        os.makedirs(a)
        os.makedirs(b)
        sa, sb = self.sock_of(a), self.sock_of(b)
        self.assertNotEqual(sa, sb)
        self.assertNotEqual(sa, "professionals")
        self.assertNotEqual(sb, "professionals")
        self.assertTrue(sa.startswith("professionals-"), sa)
        self.assertTrue(sb.startswith("professionals-"), sb)


class SignIn(ProTestCase):
    def unsigned(self):
        cred = os.path.join(self.fakehome, ".claude", ".credentials.json")
        if os.path.exists(cred):
            os.unlink(cred)
        js = os.path.join(self.fakehome, ".claude.json")
        if os.path.exists(js):
            os.unlink(js)

    def test_a_newcomer_without_a_stored_sign_in_can_summon(self):
        cred = os.path.join(self.fakehome, ".claude", ".credentials.json")
        self.assertFalse(os.path.exists(cred), cred)
        doctor = self.pro("doctor")
        out = doctor.stdout + doctor.stderr
        self.assertEqual(doctor.returncode, 0, out)
        self.assertIn("no sign-in found; if you use an API key or a cloud provider this is fine", out)
        started = self.pro("summon", "alpha")
        self.assertEqual(started.returncode, 0, started.stdout + started.stderr)
        self.assertIn("ready:", started.stdout)

    def test_doctor_notes_a_missing_sign_in_and_does_not_fail(self):
        self.unsigned()
        r = self.pro("doctor")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertNotIn("doctor: all good", out)
        self.assertIn("no sign-in found; if you use an API key or a cloud provider this is fine", out)
        self.assertNotIn("FAIL", out)

    def test_summon_starts_without_a_stored_sign_in(self):
        self.unsigned()
        r = self.pro("summon", "alpha")
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("ready:", r.stdout)
        self.assertTrue(self.sessions_alive(), out)

    def test_summon_names_attach_when_the_login_screen_is_what_stands_there(self):
        self.unsigned()
        t0 = time.time()
        r = self.pro("summon", "alpha", env={"FAKE_LOGIN": "1"})
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, out)
        self.assertLess(time.time() - t0, 15, out)
        self.assertIn("pros attach alpha", out)
        self.assertTrue(self.sessions_alive(), "the login screen stays up for the person")
        self.assertNotIn("ready:", r.stdout, out)


class DoctorNote(ProTestCase):
    def test_sandbox_note_does_not_claim_an_allowlist_in_the_default_mode(self):
        r = self.pro("doctor")
        out = r.stdout
        self.assertNotIn("Bash allowlist only", out)
        if "sandbox not usable" in out:
            self.assertIn("bypassPermissions", out)
            self.assertIn("not limited", out)

    def test_doctor_sandbox_off_does_not_say_sessions_run_inside_it(self):
        self.config({"sandbox": "off"})
        r = self.pro("doctor")
        self.assertIn("sandbox is off", r.stdout)
        self.assertNotIn("professionals run inside the Claude Code sandbox", r.stdout)


class Claims(ProTestCase):
    def test_add_trust_code_does_not_say_the_dialog_is_unanswered(self):
        d = self.make_folder("hk", settings={"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "true"}]}]}})
        r = self.ok("add", d, "--trust-code")
        self.assertNotIn("NOT answered", r.stdout)
        reg = json.load(open(os.path.join(self.home, "registry.json")))
        self.assertTrue(reg["entries"]["hk"]["trust_code"])

    def test_quoted_protected_path_is_refused(self):
        self.summon("alpha")
        r = self.pro("unblock", "alpha", "--allow", 'Bash(cat ~/.s""sh/id_rsa)')
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("protected", r.stderr)
        helptext = self.ok("unblock", "--help").stdout
        self.assertIn("simple shell quotes", helptext)
        self.assertIn("no wall", helptext)

    def test_help_and_pick_text(self):
        top = " ".join(self.ok("--help").stdout.split())  # argparse wraps lines by the terminal's width
        self.assertIn("helper", top)
        self.assertIn("registered", top)
        self.assertNotIn("2 bads in a row", top)
        self.assertIn("since its last good", top)
        self.assertNotIn("register a folder as a professional (user only)", top)

    def test_start_text_does_not_say_refuse_anything_else(self):
        self.summon("alpha")
        prompts = os.path.join(self.home, "run", "prompts")
        names = [n for n in os.listdir(prompts) if n.endswith(".md")]
        self.assertTrue(names, prompts)
        text = read(os.path.join(prompts, names[0]))
        self.assertNotIn("refuse anything else", text)
        self.assertIn("bypassPermissions", text)

    def test_extend_note_does_not_say_zero_minutes(self):
        mod = load_pros(self.home)
        self.assertEqual(mod.extend_cap_text(1), "1 s")
        self.assertNotIn("0 min", mod.extend_cap_text(1))


class Docs(unittest.TestCase):
    def test_readme_safety_and_faq(self):
        text = read(os.path.join(ROOT, "README.md"))
        self.assertIn("they are no wall", text)
        self.assertIn("deny rules keep the file tools away from the registry", text)
        self.assertIn("A script that opens such a file itself is not covered by them", text)
        self.assertIn("guard against mistakes, not against intent", text)
        self.assertNotIn("stay denied in every mode", text)
        self.assertNotIn("Two defaults changed", text)
        self.assertIn("These defaults changed", text)
        self.assertNotIn("then `pros doctor --link`", text)
        self.assertIn("plugins/professionals/bin/pros doctor --link", text)

    def test_skill_and_contributing(self):
        skill = read(os.path.join(ROOT, "plugins", "professionals", "skills", "professionals", "SKILL.md"))
        self.assertIn("off limits in every mode, also where no rule or sandbox stops you", skill)
        self.assertNotIn("`--now` (a note or a task)", skill)
        self.assertIn("`--now` (a note only)", skill)
        self.assertNotIn('Answer with: /full/path/to/pros reply', skill)
        contrib = read(os.path.join(ROOT, "CONTRIBUTING.md"))
        self.assertNotIn("single Python 3 file", contrib)
        self.assertIn("python3 -m unittest discover -s tests", contrib)
        design = read(os.path.join(ROOT, "docs", "design.md"))
        self.assertNotIn("Hence the allowlist is the baseline", design)


if __name__ == "__main__":
    unittest.main()
