#!/usr/bin/env python3
"""Stand-in for the `claude` CLI, good enough to drive `pros` in tests.

Subcommands: --version, agents --json, plugin validate <dir>.
Session mode (what `pro summon` starts inside tmux): draws a prompt box like the
real TUI, accepts bracketed pastes + Enter, fires the same hooks (via `pros hook`)
and obeys commands found in the message body, one per line:
  ECHO <text>        reply text
  SHOW <text>        draw <text> as ordinary pane output (a log line, a grep hit, an answer)
  LIMITNOW           draw the usage-limit banner on a session that is already running, with the input box and status bar still visible
  SLEEP <n>          stay busy n seconds
  SEND <who> <text>  pro send (async)
  ASK <who> <text>   pro ask --wait 5, appends its output to the reply
  FINAL <text>       final message of the turn (auto-reply source)
  WRITE <path> <txt> a Write tool call is recorded in the transcript
  NOREPLY            do not call pro reply
  CRASH              exit abruptly
  BG <n>             start a background Bash command (a shell like Claude Code's, under shell-snapshots/) that runs n seconds
  STEP <n>           n tool calls of 0.4 s; each runs the PostToolUse hook of hooks.json like Claude Code (log STEP i, POSTHOOK rc, MIDCTX id kind)
  ASKW <s> <who> <t> pros ask --wait <s>; logs ASKW <exit> <output>
FAKE_OLDHOOKS=1: a session started with the older hook set (no PostToolUse hook, SessionStart without --caps).
A typed prompt `RUN <pros args>` runs pros with those args (a plain session joining the bus: RUN join lead).
Env switches: FAKE_REWAKE=1 emulate the asyncRewake Stop hook of hooks.json (`pros hook listen` in the background; exit 2 wakes
the session with its stderr, without a prompt hook), FAKE_TRUST=1 trust dialog first (FAKE_TRUST_REPO=<dir>: the form for a repository), FAKE_IMPORTS=1 external-imports dialog, FAKE_FIRSTRUN=1 first-run text-style screen, FAKE_LOGIN=1 login-method screen, FAKE_FAIL=1 exit at once,
FAKE_LIMIT=1 usage-limit banner, FAKE_CTX_FULL=1 (or a file $FAKE_DIR/<session>.fillctx) the context-limit notice and a refusal of everything but /compact
(logs COMPACT <text> on /compact, CTXREJECT <text> on any other input; FAKE_CTX_COMPACT_S=n how long a compaction runs, FAKE_CTX_COMPACT_FAIL=1 the notice
stays after it, FAKE_CTX_SELF=n the session compacts itself after n seconds, as a self-compact plugin would; every other typed text logs TYPED <text>), FAKE_NOHOOKS=1 never call hooks, FAKE_IGNORE_ENTER=n|all swallow the first n (or every) Enter.
FAKE_RECORD_DELAY=n writes the assistant record n seconds after Stop (default 0.2). FAKE_PANE_WORKING=1 keeps the pane on working through that Stop; without it the pane clears before Stop.
  STEP <n>           n tool calls (0.4 s each); each runs the PostToolUse hook of hooks.json like Claude Code (log STEP i, POSTHOOK rc, MIDCTX id kind)
  ASKW <s> <who> <t> pros ask --wait <s>; logs ASKW <exit> <output>
FAKE_OLDHOOKS=1: a session started with the older hook set (no PostToolUse, SessionStart without --caps).
Logs go to $FAKE_DIR/<session>.log: START, ACT <id> [dup], MIDTURN <text>.
"""
import json
import os
import select
import subprocess
import sys
import termios
import time
import threading
import tty

CTX_NOTICE = "  \u23bf  Context limit reached \u00b7 /compact or /clear to continue"  # as captured from a real session (2.1.354)
FAKE_DIR = os.environ.get("FAKE_DIR", "/tmp")
PRO = os.environ.get("FAKE_PRO", "pros")
ARGV = sys.argv[1:]


def main():
    if ARGV[:1] == ["--version"]:
        print("2.1.322 (Claude Code)")
        return 0
    if ARGV[:2] == ["agents", "--json"]:
        if os.environ.get("FAKE_AGENTS_FAIL"):
            return 1
        out = []
        for f in os.listdir(FAKE_DIR) if os.path.isdir(FAKE_DIR) else []:
            if f.endswith(".status"):
                n, row = f[:-7], {}
                row = {"name": n, "status": open(os.path.join(FAKE_DIR, f)).read().strip()}
                try:
                    pid = int(open(os.path.join(FAKE_DIR, n + ".pid")).read())
                    os.kill(pid, 0)
                    row["sessionId"] = open(os.path.join(FAKE_DIR, n + ".sid")).read().strip()
                except (OSError, ValueError):
                    if os.path.exists(os.path.join(FAKE_DIR, n + ".pid")):
                        continue  # the process is gone: not listed
                out.append(row)
        out += json.loads(os.environ.get("FAKE_AGENTS_EXTRA") or "[]")  # extra rows: other live sessions (pid, cwd, sessionId)
        print(json.dumps(out))
        return 0
    if ARGV[:2] == ["plugin", "validate"]:
        if "claude-invalid" in open(os.path.join(ARGV[2], ".claude-plugin", "plugin.json")).read():
            print("invalid manifest")
            return 1
        print("ok")
        return 0
    return Session().run()


class Session:
    def __init__(self):
        a = ARGV
        self.name = a[a.index("-n") + 1] if "-n" in a else "fake"
        self.logf = os.path.join(FAKE_DIR, self.name + ".log")
        self.statusf = os.path.join(FAKE_DIR, self.name + ".status")
        self.buf, self.out, self.working, self.paste = "", [], False, None
        self.midturn = []
        ie = os.environ.get("FAKE_IGNORE_ENTER", "0")
        self.ignore_enter = -1 if ie == "all" else int(ie)
        self.sid = "fake-" + self.name
        if "--resume" in a:
            self.sid = a[a.index("--resume") + 1]
            if "--fork-session" in a:
                self.sid = a[a.index("--session-id") + 1] if "--session-id" in a else "fork-" + self.name
        elif "--session-id" in a:
            self.sid = a[a.index("--session-id") + 1]
        self.resuming = "--resume" in a
        self.rewake, self.listener = [], None
        os.environ["CLAUDE_CODE_SESSION_ID"], os.environ["CLAUDE_PID"] = self.sid, str(os.getpid())  # Claude Code exports both to its Bash tool
        slug = "-fake-" + self.name
        self.transcript = os.path.join(os.path.expanduser("~"), ".claude", "projects", slug, self.sid + ".jsonl")
        os.makedirs(os.path.dirname(self.transcript), exist_ok=True)
        with open(self.transcript, "a") as f:
            f.write(json.dumps({"start": time.time(), "resumed": self.resuming}) + "\n")
        for ext, val in ((".pid", str(os.getpid())), (".sid", self.sid)):
            with open(os.path.join(FAKE_DIR, self.name + ext), "w") as f:
                f.write(val)
        info = {"argv": a, "env": {k: v for k, v in os.environ.items() if k.startswith("PRO_")}, "cwd": os.getcwd()}
        for flag in ("--settings", "--append-system-prompt-file"):
            if flag in a:
                try:
                    info[flag] = open(a[a.index(flag) + 1]).read()
                except OSError:
                    pass
        with open(os.path.join(FAKE_DIR, self.name + ".argv.json"), "w") as f:
            json.dump(info, f)
        with open(os.path.join(FAKE_DIR, self.name + ".argvs.jsonl"), "a") as f:
            f.write(json.dumps(info) + "\n")
        self.log("START")

    def log(self, line):
        with open(self.logf, "a") as f:
            f.write(line + "\n")

    def stamp(self):
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % int((time.time() % 1) * 1000)

    def write_asst(self, content, stop, mid=None):
        msg = {"role": "assistant", "content": content}
        if mid:
            msg["id"] = mid
        if not os.environ.get("FAKE_NO_STOP_REASON"):
            msg["stop_reason"] = stop
        with open(self.transcript, "a") as tf:
            tf.write(json.dumps({"type": "assistant", "timestamp": self.stamp(), "message": msg}) + "\n")

    def write_user(self, content):
        with open(self.transcript, "a") as tf:
            tf.write(json.dumps({"type": "user", "timestamp": self.stamp(),
                                 "message": {"role": "user", "content": content}}) + "\n")

    def status(self, s):
        with open(self.statusf, "w") as f:
            f.write(s)

    def hook(self, event, payload):
        if os.environ.get("FAKE_NOHOOKS"):
            return ""
        payload = dict(payload, session_id=self.sid, transcript_path=self.transcript)
        if event == "stop" and os.environ.get("FAKE_KILL_STOP") and not os.path.exists(os.path.join(FAKE_DIR, "stop-ok")):
            # Kill before the hook can write state, as a cancelled Stop hook does.
            p = subprocess.Popen([sys.executable, PRO, "hook", event], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            p.kill()
            p.communicate()
            self.log("STOPKILLED")
            return ""
        r = subprocess.run([sys.executable, PRO, "hook", event], input=json.dumps(payload), capture_output=True, text=True)
        return r.stdout

    def session_start(self):
        """SessionStart as Claude Code runs it: the command of hooks/hooks.json (so its flags are the real ones); FAKE_OLDHOOKS: the older hook set."""
        if os.environ.get("FAKE_NOHOOKS"):
            return
        if os.environ.get("FAKE_OLDHOOKS"):
            self.hook("sessionstart", {})
            return
        root = os.path.dirname(os.path.dirname(PRO))
        cmd = json.load(open(os.path.join(root, "hooks", "hooks.json")))["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        payload = {"session_id": self.sid, "transcript_path": self.transcript, "hook_event_name": "SessionStart"}
        subprocess.run(["sh", "-c", cmd], input=json.dumps(payload), capture_output=True, text=True, env=dict(os.environ, CLAUDE_PLUGIN_ROOT=root))

    def draw(self, extra=None):
        w = "\x1b[2J\x1b[H"
        lines = self.out[-8:]
        if extra:
            lines.append(extra)
        if getattr(self, "full", False):
            lines.append(CTX_NOTICE)
        w += "\n".join(lines) + "\n"
        w += "-" * 60 + " %s\n" % self.name
        w += "\x1b[39m❯\xa0%s\n" % self.buf
        w += "-" * 70 + "\n"
        w += "  ⏸ manual mode on%s\n" % (" · esc to interrupt" if self.working else "")
        sys.stdout.write(w.replace("\n", "\r\n"))
        sys.stdout.flush()

    def read_input(self, timeout):
        """Collect keystrokes for up to timeout seconds; returns a list of submitted texts."""
        subs, end = [], time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                return subs
            r, _, _ = select.select([sys.stdin], [], [], min(left, 0.1))
            if not r:
                if self.rewake and not self.working and not subs:
                    return [("REWAKE", self.rewake.pop(0))]
                continue
            data = os.read(sys.stdin.fileno(), 4096).decode("utf-8", "replace")
            i = 0
            while i < len(data):
                if data.startswith("\x1b[200~", i):
                    self.paste, i = "", i + 6
                elif data.startswith("\x1b[201~", i):
                    self.buf += (self.paste or "").replace("\r\n", "\n").replace("\r", "\n")
                    self.paste, i = None, i + 6
                elif data[i] == "\x1b":
                    i += 1
                    while i < len(data) and not data[i].isalpha() and data[i] != "~":
                        i += 1
                    i += 1
                elif self.paste is not None:
                    self.paste += data[i]
                    i += 1
                elif data[i] == "\x15":  # Ctrl-U clears the input line
                    self.buf = ""
                    i += 1
                elif data[i] in "\r" and self.buf.strip() and self.ignore_enter != 0:
                    self.ignore_enter -= 1 if self.ignore_enter > 0 else 0  # swallowed Enter
                    i += 1
                elif data[i] in "\r":
                    if self.buf.strip():
                        subs.append(self.buf)
                        self.buf = ""
                    i += 1
                else:
                    self.buf += data[i]
                    i += 1
            if not self.working:
                self.draw()
            if subs and not self.working:
                return subs
        return subs

    def listen(self):
        payload = json.dumps({"session_id": self.sid, "transcript_path": self.transcript})
        r = subprocess.run([sys.executable, PRO, "hook", "listen"], input=payload, capture_output=True, text=True)
        if r.returncode == 2:
            self.log("REWAKE " + (r.stderr.split()[1][3:] if r.stderr.startswith("[pro-msg") else r.stderr[:40]))
            self.rewake.append(r.stderr)

    def run(self):
        if os.environ.get("FAKE_FAIL") or (os.environ.get("FAKE_FAIL_RESUME") and self.resuming):
            print("fatal: fake startup failure")
            return 3
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setraw(fd)
        try:
            sys.stdout.write("\x1b[?2004h")
            if os.environ.get("FAKE_FIRSTRUN"):
                sys.stdout.write("\x1b[2J\x1b[HLet's get started.\r\nChoose the text style that looks best:\r\n\r\n")
                sys.stdout.write("\u276f 1. Dark mode\r\n  2. Light mode\r\n")
                sys.stdout.flush()
                time.sleep(3600)
            if os.environ.get("FAKE_LOGIN"):
                sys.stdout.write("\x1b[2J\x1b[HLogin\r\n\r\nSelect login method:\r\n\r\n")
                sys.stdout.write("\u276f 1. Claude account with subscription\r\n")
                sys.stdout.write("  2. Anthropic Console account\r\n")
                sys.stdout.write("  3. 3rd-party platform\r\n\r\nEsc to cancel\r\n")
                sys.stdout.flush()
                time.sleep(3600)
            if os.environ.get("FAKE_TRUST"):
                self.trust()
            if os.environ.get("FAKE_IMPORTS"):
                self.imports()
            if os.environ.get("FAKE_LIMIT"):
                sys.stdout.write("\x1b[2J\x1b[HYou've hit your usage limit. Resets at 5pm\r\n")
                sys.stdout.flush()
                time.sleep(3600)
            self.session_start()
            self.status("idle")
            self.full, self.self_at = bool(os.environ.get("FAKE_CTX_FULL")), None
            if self.full:
                self.self_at = time.time() + float(os.environ.get("FAKE_CTX_SELF", "0") or 0) if os.environ.get("FAKE_CTX_SELF") else None
            self.draw()
            while True:
                self.ctx_tick()
                for text in self.read_input(0.5):
                    if isinstance(text, tuple):
                        self.turn(text[1], False, rewake=True)
                    elif self.full:
                        self.full_input(text)
                    else:
                        if "[pro-msg" not in text and not text.startswith("RUN "):
                            self.log("TYPED " + text.splitlines()[0][:80])
                        self.turn(text, False)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    def ctx_tick(self):
        """Context-limit emulation: a trigger file fills the context; a self-compacting session empties it on its own."""
        trig = os.path.join(FAKE_DIR, self.name + ".fillctx")
        if not self.full and os.path.exists(trig):
            os.unlink(trig)
            self.full = True
            self.self_at = time.time() + float(os.environ["FAKE_CTX_SELF"]) if os.environ.get("FAKE_CTX_SELF") else None
            self.draw()
        if self.full and self.self_at is not None and time.time() >= self.self_at:
            self.self_at = None
            self.log("SELFCOMPACT")
            self.compact()

    def compact(self):
        self.working = True
        self.status("busy")
        self.draw("Compacting conversation\u2026")
        end = time.time() + float(os.environ.get("FAKE_CTX_COMPACT_S", "2"))
        while time.time() < end:
            self.read_input(0.2)  # keys typed meanwhile are dropped
        self.working = False
        self.status("idle")
        if os.environ.get("FAKE_CTX_COMPACT_FAIL"):
            self.draw("Error during compaction")
        else:
            self.full = False
            self.out += [CTX_NOTICE, "\u276f /compact Keep: the open task", "  \u23bf  Compacted (ctrl+o to see full summary)", "  \u23bf  Referenced file notes.md"]
            self.draw()  # a real session keeps the old notice on screen above the compaction's result

    def full_input(self, text):
        if text.startswith("/compact"):
            self.log("COMPACT " + text[:80])
            self.compact()
        else:
            self.log("CTXREJECT " + text.splitlines()[0][:80])
            self.draw()

    def imports(self):
        pointer = 0  # starts on "No" (first option), like the real dialog
        opts = ["No, disable external imports", "Yes, allow external imports"]  # real Claude Code 2.1.322 order (captured 11-12)
        while True:
            sys.stdout.write("\x1b[2J\x1b[H Allow external CLAUDE.md file imports?\r\n This project's CLAUDE.md imports files outside the working directory.\r\n\r\n")
            for i, o in enumerate(opts):
                sys.stdout.write(" %s%d. %s\r\n" % ("\u276f " if i == pointer else "  ", i + 1, o))
            sys.stdout.flush()
            r, _, _ = select.select([sys.stdin], [], [], 30)
            data = os.read(sys.stdin.fileno(), 64).decode() if r else ""
            if "\x1b[B" in data:
                pointer = min(1, pointer + 1)
            elif "\x1b[A" in data:
                pointer = max(0, pointer - 1)
            elif "\r" in data:
                if pointer == 1:  # "Yes, allow external imports"
                    return
                sys.exit(1)

    def trust(self):
        pointer = 0
        while True:
            repo = os.environ.get("FAKE_TRUST_REPO")
            opts = ["No, exit", "Yes, I trust this " + ("repository" if repo else "folder")]
            sys.stdout.write("\x1b[2J\x1b[H " + ("Trust this repository?\r\n\r\n %s\r\n\r\n" % repo if repo else "Quick safety check: is this a project you trust?\r\n\r\n"))
            for i, o in enumerate(opts):
                sys.stdout.write(" %s%s\n" % ("❯ " if i == pointer else "  ", o))
            sys.stdout.write("\n Enter to confirm\r\n")
            sys.stdout.flush()
            r, _, _ = select.select([sys.stdin], [], [], 30)
            data = os.read(sys.stdin.fileno(), 64).decode() if r else ""
            if "\x1b[B" in data:
                pointer = 1
            elif "\r" in data:
                if pointer == 1:
                    return
                sys.exit(1)

    def post_tool(self, cur):
        """PostToolUse as Claude Code runs it: the command of hooks/hooks.json through the shell, the tool result as JSON on stdin; the
        additionalContext of its output is what the model reads next, so the messages in it are acted on now.  FAKE_OLDHOOKS: a session
        started with the older hook set, which has no such hook."""
        if os.environ.get("FAKE_NOHOOKS") or os.environ.get("FAKE_OLDHOOKS"):
            return
        root = os.path.dirname(os.path.dirname(PRO))
        hooks = json.load(open(os.path.join(root, "hooks", "hooks.json")))["hooks"]
        for ev in ("PostToolUse",):
            for entry in hooks.get(ev, []):
                for h in entry["hooks"]:
                    payload = {"session_id": self.sid, "transcript_path": self.transcript, "hook_event_name": ev, "tool_name": "Bash",
                               "tool_input": {"command": "true"}, "tool_response": {"stdout": "", "stderr": ""}, "tool_use_id": "toolu_fake"}
                    r = subprocess.run(["sh", "-c", h["command"]], input=json.dumps(payload), capture_output=True, text=True,
                                       env=dict(os.environ, CLAUDE_PLUGIN_ROOT=root))
                    self.log("POSTHOOK %d" % r.returncode)
                    try:
                        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""
                    except (ValueError, KeyError):
                        ctx = ""
                    if ctx:
                        with open(os.path.join(FAKE_DIR, self.name + ".midctx"), "a") as cf:
                            cf.write(ctx + "\n=====\n")
                        self.log("MIDCTX " + " ".join(x for x in ctx.split() if x.startswith("id=") or x.startswith("kind=")).replace("id=", "")[:80])
                        for part in ctx.split("\n---\n"):
                            self.exec_msg(part, cur, main=False)

    def exec_msg(self, text, cur, main=True):
        """Obey the commands of one message (the turn's prompt or one delivered by a PostToolUse hook).  cur = the turn's reply list and final text."""
        import re
        import shlex
        m = re.search(r"\[pro-msg id=(m-[0-9a-f]+) from=(\S+) to=(\S+) task=(\S+) kind=(\S+)", text)
        reply, noreply = (cur["reply"] if main else []), False
        if m:
            mid, frm, to, task, kind = m.groups()
            self.log("ACT %s%s" % (mid, " dup" if "possible duplicate" in text else ""))
            self.log("TEXT %s %d" % (mid, len(text)))
            self.log("NOW %s" % ("yes" if ' now "' in text else "no"))
            cmds = {"ECHO", "SHOW", "LIMITNOW", "SLEEP", "SEND", "ASK", "STEP", "ASKW", "FINAL", "WRITE",
                    "TEXTHOLD", "THINKEND", "TOOLHOLD", "PERMIT", "NOREPLY", "CRASH", "BG"}
            raw_lines, lines, i = text.splitlines()[1:], [], 0
            while i < len(raw_lines):
                cmd0, _, rest0 = raw_lines[i].partition(" ")
                if cmd0 == "FINAL":  # a final message may continue on the next lines, until the next command or the delivery footer
                    parts = [rest0]
                    i += 1
                    while i < len(raw_lines) and raw_lines[i].partition(" ")[0] not in cmds and not raw_lines[i].startswith(
                            ("When you begin", "(peer task", "This task has no job line", "(possible duplicate",
                             "(previous attempt failed", "No answer is expected")):
                        parts.append(raw_lines[i])
                        i += 1
                    lines.append("FINAL " + "\n".join(parts))
                    continue
                lines.append(raw_lines[i])
                i += 1
            for line in lines:
                cmd, _, rest = line.partition(" ")
                if cmd == "ECHO":
                    reply.append(rest)
                elif cmd == "SHOW":  # SHOW <text>: ordinary output on the pane, as a log, a file or a search hit
                    self.out.append(rest)
                    self.draw()
                    self.log("SHOW " + rest[:80])
                elif cmd == "LIMITNOW":  # a real usage-limit notice in a session that is already running
                    self.out.append("You've hit your usage limit. Resets at 5pm")
                    self.draw()
                    self.log("LIMITNOW")
                elif cmd == "SLEEP":
                    self.midturn += self.read_input(float(rest))
                elif cmd == "SEND":
                    who, _, t = rest.partition(" ")
                    subprocess.run([sys.executable, PRO, "send", who, t], capture_output=True, text=True)
                elif cmd == "ASK":
                    who, _, t = rest.partition(" ")
                    r = subprocess.run([sys.executable, PRO, "ask", who, t, "--wait", "5"], capture_output=True, text=True)
                    reply.append("ask-exit=%d %s" % (r.returncode, (r.stdout + r.stderr).replace("\n", " ")[:200]))
                elif cmd == "STEP":  # STEP <n>: n tool calls of 0.4 s; each one runs the PostToolUse hook, as Claude Code does after a tool
                    for i in range(int(rest)):
                        time.sleep(0.4)
                        self.log("STEP %d" % (i + 1))
                        self.post_tool(cur)
                elif cmd == "ASKW":  # ASKW <secs> <who> <text>: pros ask --wait <secs>; the exit code and output are logged
                    secs, who, t = rest.split(" ", 2)
                    r = subprocess.run([sys.executable, PRO, "ask", who, t, "--wait", secs], capture_output=True, text=True)
                    self.log("ASKW %d %s" % (r.returncode, (r.stdout + r.stderr).replace("\n", " ")[:400]))
                    self.post_tool(cur)
                elif cmd == "FINAL":
                    cur["final"] = rest
                elif cmd == "WRITE":  # WRITE <path> <text>: a Write tool call lands in the transcript (and on disk)
                    wp, _, wt = rest.partition(" ")
                    tid = "toolu_write"
                    self.write_asst([{"type": "tool_use", "id": tid, "name": "Write",
                                      "input": {"file_path": wp, "content": wt.replace("\\n", "\n")}}], "tool_use")
                    self.write_user([{"type": "tool_result", "tool_use_id": tid, "content": "ok"}])
                elif cmd == "TEXTHOLD":  # TEXTHOLD <s> <text>: a line of text is on record, the next tool call is still being written
                    secs, _, words = rest.partition(" ")
                    self.write_asst([{"type": "text", "text": words}], "tool_use")
                    self.working = False
                    self.status("busy")
                    self.draw()
                    self.read_input(float(secs))
                    self.working = True
                    self.draw()
                elif cmd == "THINKEND":  # THINKEND <s> <text>: end_turn on a thinking record; the text of that message comes later
                    secs, _, words = rest.partition(" ")
                    self.write_asst([{"type": "thinking", "thinking": "plan"}], "end_turn", "msg_think")
                    self.working = False
                    self.status("busy")
                    self.draw()
                    self.read_input(float(secs))
                    self.write_asst([{"type": "text", "text": words}], "end_turn", "msg_think")
                    self.working = True
                    self.draw()
                elif cmd == "TOOLHOLD":  # TOOLHOLD <s>: a long tool call; the pane goes quiet while the transcript still has the open call
                    tid = "toolu_hold"
                    self.write_asst([{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": "sleep 30"}}], "tool_use")
                    self.working = False
                    self.status("busy")
                    self.draw()
                    self.read_input(float(rest))
                    self.write_user([{"type": "tool_result", "tool_use_id": tid, "content": "ok"}])
                    self.working = True
                    self.status("busy")
                    self.draw()
                    self.log("TOOLHOLD")
                elif cmd == "PERMIT":  # PERMIT <s>: a tool permission dialog (card 1606) stays on screen <s> seconds or until Enter
                    sys.stdout.write("\r\n Bash command\r\n   rm build.log\r\n Do you want to proceed?\r\n ❯ 1. Yes\r\n   2. No\r\n\r\n Esc to cancel\r\n")
                    sys.stdout.flush()
                    end = time.time() + float(rest)
                    while time.time() < end:
                        r, _, _ = select.select([sys.stdin], [], [], max(0.0, end - time.time()))
                        if r and "\r" in os.read(sys.stdin.fileno(), 64).decode(errors="replace"):
                            break
                    self.draw()
                elif cmd == "NOREPLY":
                    noreply = True
                elif cmd == "CRASH":
                    os._exit(9)
                elif cmd == "BG":
                    snap = os.path.join(FAKE_DIR, "shell-snapshots", "snapshot-bash-fake.sh")
                    os.makedirs(os.path.dirname(snap), exist_ok=True)
                    open(snap, "a").close()
                    p = subprocess.Popen(["/bin/bash", "-c", "source %s 2>/dev/null || true && sleep %s && pwd -P >/dev/null" % (snap, rest)],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    threading.Thread(target=p.wait, daemon=True).start()  # reaped when it ends, as Claude Code does
                    with open(self.transcript, "a") as tf:
                        tf.write(json.dumps({"type": "user", "toolUseResult": {"backgroundTaskId": "bg%d" % p.pid}}) + "\n")
            if kind == "task" and not noreply:
                body = " | ".join(reply) or "done"
                subprocess.run([sys.executable, PRO, "reply", task, body], capture_output=True, text=True)
            elif reply and not main:
                cur["reply"].extend(reply)  # a mid-turn note's ECHO lines join the reply of the turn it reached

    def turn(self, text, active, rewake=False):
        import re
        import shlex
        while True:
            self.working = True
            self.status("busy")
            self.out.append("> " + text.splitlines()[0][:70])
            late = float(os.environ.get("FAKE_LATE", 0))
            if not late:
                self.draw()
                self.write_user(text)
            else:
                w, self.working = self.working, False
                self.draw()
            if not rewake:
                out = self.hook("userpromptsubmit", {"prompt": text})
            if late:  # prompt hook done; record and spinner follow `late` seconds later
                time.sleep(late)
                self.working = True
                self.draw()
                self.write_user(text)
            rewake = False
            if text.startswith("RUN "):
                r = subprocess.run([sys.executable, PRO] + shlex.split(text[4:]), capture_output=True, text=True)
                self.log("RUN %d %s" % (r.returncode, (r.stdout + r.stderr).replace("\n", " ")[:300]))
            cur = {"reply": [], "final": ""}
            self.cur = cur
            self.exec_msg(text, cur)
            for t in self.midturn:
                self.log("MIDTURN " + t[:40])
            self.midturn = []
            if not cur["final"] and os.environ.get("FAKE_CHATTY"):
                cur["final"] = os.environ["FAKE_CHATTY"]
            # Anthropic's hooks page: the transcript is written asynchronously and may lack the final message at Stop.
            ended = cur["final"] or " | ".join(cur["reply"]) or "done"
            delay = float(os.environ["FAKE_RECORD_DELAY"]) if "FAKE_RECORD_DELAY" in os.environ else 0.2
            late_record = bool(os.environ.get("FAKE_LATE_RECORD") or delay)
            hold_pane = bool(os.environ.get("FAKE_PANE_WORKING"))
            if not late_record:
                self.write_asst(ended, "end_turn")
            # Late record stays the default. The pane stays on working through Stop only when a test asks.
            if not hold_pane:
                self.working = False
                self.draw()
            # No FINAL means the Stop hook carries no answer, so a NOREPLY turn stays open, as the old fake did.
            out = self.hook("stop", {"stop_hook_active": active, "last_assistant_message": cur["final"]})
            if delay:
                time.sleep(delay)
            if late_record:
                self.write_asst(ended, "end_turn")
            try:
                d = json.loads(out) if out.strip() else {}
            except ValueError:
                d = {}
            if d.get("decision") == "block":
                text, active = d["reason"], True
                rewake = True  # a Stop-hook continuation fires no UserPromptSubmit in Claude Code (it would reset the block count)
                continue
            self.working = False  # a test that held the pane working through Stop ends the turn now
            self.status("idle")
            self.draw()
            if os.environ.get("FAKE_REWAKE") and not os.environ.get("FAKE_NOHOOKS"):
                self.listener = threading.Thread(target=self.listen, daemon=True)
                self.listener.start()
            return


if __name__ == "__main__":
    sys.exit(main())
