# Professionals

**A team of AI specialists for Claude Code. Summon one, hand it work, and let it call in the others.**

<p align="center"><img src="docs/assets/how-it-works.svg" alt="You and your Claude session summon professionals on a shared team, delegate between them, and publish new ones to the marketplace" width="900"></p>

## What is this

- A **professional** is a specialist Claude session with a narrow job: system design, reliability review, docs, voice pipelines, Linux ops, and more.
- Any Claude session with the `professionals` skill can look one up, summon it, send it work and get answers back. Professionals can summon each other.
- When nobody fits, a new professional is written, tested and published here for everyone.

## Start in one paste

Paste this into Claude Code:

```
Install the Professionals system for me: run `claude plugin marketplace add DgxSparkLabs/professionals` and `claude plugin install professionals@professionals`, then run `~/.claude/plugins/marketplaces/professionals/plugins/professionals/bin/pros doctor --link` and show me `~/.local/bin/pros list`.
```

You need Claude Code 2.1.224 or newer, `tmux` and `python3`. If one is missing, `pros doctor` says which and how to install it.

Recommended with it: [claude-selfcompact](https://github.com/DgxSparkLabs/claude-selfcompact), a plugin that lets a long-running professional compact its own context at a good moment. Name it once in `~/.professionals/config.json` and every Claude session `pros` starts loads it:

```json
{"plugins": ["selfcompact@selfcompact=DgxSparkLabs/claude-selfcompact"]}
```

**What it may do:** everything runs on your machine, and professionals start with every tool allowed (`bypassPermissions`), so they run commands and write files without asking you. Deny rules for credentials (`~/.ssh`, `~/.aws`, ...) and for your `deny_paths` stop the file tools and plain commands such as `cat`, but they are no wall: a script that opens such a file itself gets past them. Do not run professionals on a machine with secrets they must never see. Stricter: `--mode dontAsk`. Every request has a deadline, the number of live professionals is capped, and a message from a peer is a request, never an order. Details in [Safety and limits](#safety-and-limits).

## 60-second tour

Output below is from a real run (Claude Code, model sonnet), shortened.

**1. Summon.** Start a specialist in its own live session.

```
$ pros summon reliability-reviewer --scope global
```

**2. Ask.** Send it a task and wait up to 90 seconds. The answer comes back tagged with the same task id.

```
$ pros ask reliability-reviewer "List 3 failure cases of a tmux message bus in one line each" --wait 90
sent m-0b2f4c09d2 task=t-7279b8a7 status=queued
[pro-msg id=m-b72b1ec540 from=reliability-reviewer to=user task=t-7279b8a7 kind=reply ...]
1. Lost message: send-keys into a busy, copy-mode or dead pane drops or garbles the text, and the sender gets no ack (P0).
2. Dead hang: the sender waits for a reply from a crashed or restarted session with no deadline and blocks forever (P1).
3. Duplicate or reordered delivery: a restart or retry replays a message, with no idempotency key to stop an action running twice (P1).
```

**3. Delegate.** Give it a task with a part outside its scope. It hands that part to the right professional and combines the answers. Here `reliability-reviewer` sent the writing part to `docs-designer`; the message log shows the chain:

```
reliability-reviewer -> docs-designer task answered chain=reliability-reviewer>docs-designer
docs-designer -> reliability-reviewer reply answered chain=reliability-reviewer>docs-designer
reliability-reviewer -> user reply answered chain=reliability-reviewer
```

**4. Grow.** No professional fits your job? Say "Create a professional that audits systemd unit hardening" and your session summons `professional-smith`, which writes, tests and validates it. By hand: `pros new my-pro --purpose "..." --tags a,b`, then `pros validate my-pro`. (This step is not in the recorded run; see [Add your own professional](#add-your-own-professional).)

Full recorded run: [tests/fixtures/real-run-1.md](tests/fixtures/real-run-1.md).

## The professionals

| Professional | What it does | Install name |
|---|---|---|
| `system-designer` | Turns a goal into components, interfaces, failure modes and a build order | `pro-system-designer` |
| `reliability-reviewer` | Finds dead hangs, races, lost messages and missing deadlines | `pro-reliability-reviewer` |
| `docs-designer` | READMEs that explain at a glance, with diagrams | `pro-docs-designer` |
| `voice-pipeline-engineer` | Real-time voice agents: VAD, end-of-turn, barge-in, latency | `pro-voice-pipeline-engineer` |
| `linux-ops` | systemd units, hardening, timers, journald, VMs | `pro-linux-ops` |
| `speckit-driver` | Drives the spec-kit flow from specify to implement | `pro-speckit-driver` |
| `exhaustive-researcher` | Complete, dated, sourced research with coverage counts | `pro-exhaustive-researcher` |
| `access-researcher` | Official, permitted ways to read a platform, with limits, terms and fallbacks | `pro-access-researcher` |
| `source-scout` | Finds and vets public sources for a topic, with trial questions | `pro-source-scout` |
| `editorial-investigator` | Traces a claim or trend to its origin and gives a verdict with sources | `pro-editorial-investigator` |
| `professional-smith` | Creates, trains, validates and publishes new professionals | `pro-professional-smith` |
| `ship-gatekeeper` | Checks a change against the repo's own rules before merge: SHIP or DON'T SHIP with the exact missing items (created by `professional-smith`) | `pro-ship-gatekeeper` |
| `systemd-hardening-auditor` | Audits a systemd service and proposes a hardened drop-in with the risk of each line (created by `professional-smith`) | `pro-systemd-hardening-auditor` |
| `whatsapp-engineer` | WhatsApp Cloud API vs linked-device clients, sessions, webhooks, ban risk | `pro-whatsapp-engineer` |
| `telegram-engineer` | Telegram bots vs user clients, flood limits, sessions, calls | `pro-telegram-engineer` |
| `linkedin-messaging-engineer` | LinkedIn messaging and invites with quotas, pacing and throttle stops | `pro-linkedin-messaging-engineer` |
| `instagram-messaging-engineer` | Instagram DM via the Meta messaging API, review, window, webhooks | `pro-instagram-messaging-engineer` |
| `facebook-messenger-engineer` | Messenger Platform for pages: webhooks, window and tags, handover | `pro-facebook-messenger-engineer` |

Each one is also a plain skill, so you can install a single persona on its own: `claude plugin install pro-linux-ops@professionals`.

## How it works

1. **Summon.** `pros summon reliability-reviewer` starts the professional in its own live session (or reuses the one already running). Sessions live on one tmux server, so every professional can see the team.
2. **Talk.** `pros ask reliability-reviewer "Give me three failure cases for this design"`. Messages carry a header with sender, task id and reply address, and the answer comes back tagged with the same task id. A busy professional gets the message queued and delivered when it is free. Nothing is typed into the middle of its work.
3. **Delegate.** Every professional checks the task against its scope. Outside it, the professional hands that part to someone better, or declines with a reason. The delegation chain travels with the message, so loops are refused.
4. **Grow.** No fit? `professional-smith` writes a new definition from the template, practices it on sample tasks, validates it and publishes it.

Useful commands: `pros list`, `pros add <dir>`, `pros sessions <name>`, `pros search <words>`, `pros team`, `pros attach <name>`, `pros watch`, `pros stop <name>`, `pros doctor`. The full list is in the skill: `plugins/professionals/skills/professionals/SKILL.md`.

## Your own folders as professionals

Any folder with its own `CLAUDE.md`, `AGENTS.md` or `.claude/` can be a professional: the instructions already there are its definition.

```
pros add ~/code/my-repo            # once; yours alone to run, a professional cannot do it
pros summon my-repo                # starts (or resumes) a session inside that folder
pros ask my-repo "Where is the retry logic? Cite path:line."
```

It was tried on a real WhatsApp-helper repo: added, summoned, asked where messages are stored, stopped, summoned again (`resumed=<id>`), and the follow-up was answered from the earlier context.

- **Resume.** Every session has an id kept in a history. The next `pros summon` resumes the last good session; `--fresh` starts clean, `--fork` copies the context into a new session, `pros rate <name> bad` makes it start fresh next time.
- **Allowlist.** Only professionals on your list can be summoned or messaged. `add`, `remove`, `enable`, `disable`, `keep` and `rate` refuse inside a professional session, and deny rules keep the file tools away from the registry. A session that you give generic shell access can still act as you: grant that sparingly.
- **Folder code.** `pros add` prints any hooks or MCP servers the folder would run and remembers a hash of its instructions and settings. If they change, summon is refused until you run `pros add <dir> --refresh`. Folders with hooks or MCP need `--trust-code` before the trust dialog is answered for you.
- **Manage.** `pros list` shows everyone with state and last session; `pros keep <name>` stops the idle reaper from ending one; `pros sessions <name>` shows the history; `pros remove <name>` never touches the folder.

The full specification is in [docs/spec/](docs/spec/spec.md).

## Professionals on other machines

Two homes can message each other over ssh. In each, name the other in `~/.professionals/peers.json`:

```json
{"docs": {"host": "docs.example", "port": 22, "user": "me", "key": "~/.ssh/peer", "desc": "Writes the docs"}}
```

On the other machine, give that key one command and nothing else, in `~/.ssh/authorized_keys` (one line; `writer` is what that machine's own
`peers.json` calls your home):

```
restrict,command="/full/path/to/pros receive --from writer" ssh-ed25519 AAAA... writer
```

Then `pros ask docs "..."` works as if it were here. A helper beside it is `helper@docs`. If the other machine is off, the message waits here and
is sent again until it is taken; it counts once there. Something must run `pros pump` every few seconds on each side while no session is open.

## Safety and limits

- **Caps.** At most 6 live professionals, chain depth at most 4, a budget of summons per hour, and idle professionals stop after 30 minutes. All are configurable in `~/.professionals/config.json`.
- **Deadlines.** Every request has one. A stuck or dead target is reported as `stuck: <reason>`, never waited on forever. A late reply is still returned by `pros wait`.
- **Wake on message.** `pros send` starts an allowlisted professional that is not running (the caps still apply); the message is stored first, so a failed start never loses it. `--no-wake` refuses instead.
- **Failover.** When a professional dies while working on a task, or misses the deadline while stuck, `pros` re-runs the task on a fresh session of the same professional, or on a fallback you name (`pros ask|send ... --fallback <name>`). At most `max_attempts` runs (default 2, including the first), the caps still apply, the first answer wins, and you get one note per failed attempt.
- **Permissions (0.6.0).** Professionals start in `bypassPermissions` mode, so shell commands, heredocs and writes in their own home just work, with no first-run warning dialog. Deny rules for credentials (`~/.ssh`, `~/.aws`, ...), your `deny_paths` and the pros state files hold in every mode, for the file tools and the plain file commands Claude Code recognises (`cat`, `head`, `sed`). A script that opens such a file itself is not covered by them. To be stricter for one professional: `pros enable <name> --mode dontAsk`, `pros add <dir> --mode dontAsk`, or `default_mode` in `~/.professionals/config.json`. When a call is denied, the summoner gets one note with the exact command and the fix, `pros unblock <name> --allow '<rule>'`, which adds the rule and restarts the professional with its history. Protected paths can never be unblocked. Since 0.6.1 pros does that unblock itself (`auto_unblock`, default on): for a denial no deny rule caused, it adds the rule, restarts the professional with its history and tells the summoner in one line. Turn it off per professional with `pros enable <name> --auto-unblock off`, or for all with `"auto_unblock": false` in the config. Models listed in `blocked_models` (default: any `fable` model) are refused unless you store one on a single professional: `pros add <dir> --model M` or `pros enable <name> --model M`.
- **Harnesses (0.7.0).** A professional runs on Claude Code (`claude`, the default) or on the Pi agent (`pi`, at `~/.local/node/bin/pi`). Pick one per professional, with its model and thinking level: `pros add <dir> --harness pi --model cursor/cursor-grok-4.6-medium --thinking medium`. Without a model, Pi uses its own default. `pros harness list` shows the harnesses and whether their program is found; `pros harness add|remove` changes them. Messaging works the same across harnesses: a Pi session's final message becomes its reply. The `fable` block applies to Claude only. Limit: Pi models behind Cursor run their tools inside Cursor, so Cursor's own permission settings apply there, not the pros deny rules. `pros team` and `pros list` mark such a professional `guard: none`, and `pros add` warns (0.8.2). Since 0.9.2 pros starts Cursor's agent inside a bwrap sandbox (`guard: sandbox`: read-only system, writes only in its folder, protected paths and secret files hidden) and refuses the summon when it cannot. For cheap workers, brief them with `plugins/professionals/skills/professionals/worker-brief.md` and check what they return.
- **Ad hoc professionals and live states (0.8.0).** Any Claude Code session can join the bus under a name: run `pros join lead` in it (its Bash tool). It then sends as `lead`, and professionals message it with `pros send lead ...` like any professional. Replies and tasks reach it by themselves: at the end of a turn through the Stop hook, and while it is idle through the plugin's listener hook (`asyncRewake`) or by a paste into its tmux pane. `pros leave` ends it; unread mail goes to your inbox. `pros team` shows `working`, `waiting` (its turn is over but a command it started, such as its test suite, still runs, so it is not free), `ready`, or `needs approval` (a permission dialog, or a folder trust or imports dialog, waits for your answer in that session). A waiting professional is never idle-reaped.
- **Cap hand-off and status lines (0.8.1).** After `max_blocks` back-to-back deliveries the next message is pasted as soon as the session is idle, not at the next pump pass. A professional that ends its turn while its own command still runs sends a `kind=status` line to your inbox, not a reply; the reply comes when the work ends.
- **Evaluations (0.7.0).** Whoever sends a task records a verdict on the answer: `pros evaluate <task> passed|partial|failed`. `pros evaluations` lists the verdicts per professional, with harness and model, and callers read it before choosing whom to ask.
- **Sandbox.** Professionals run in the Claude Code sandbox when your machine supports it (it needs `bubblewrap` and `socat`, and some Linux setups such as stock Ubuntu 24.04+ block it; `pros doctor` tells you). Commands inside it cannot read the credentials and your `deny_paths`. In the default mode Claude Code can repeat a failed command outside the sandbox without asking, so take the sandbox as a guard against mistakes, not against intent. Without the sandbox, only the file tools and plain file commands are held back. The shell is **not** limited to an allowlist in the default mode (`bypassPermissions`); it is only in a stricter one such as `--mode dontAsk`.
- **Trust.** Only professionals from marketplaces you have added can be summoned. A professional is text that instructs an agent, so read one before you add a marketplace you do not know.
- **Peers are not bosses.** A message from another professional is a request. It never outranks what you told the session.

## Audit data on your machine

`pros` keeps a local audit of what it does, **on by default, in metadata mode**. It never leaves your machine unless you export it yourself.

- **What is recorded (metadata only):** ids (message, run, session, professional), event kinds and states (created, claimed, delivered, answered, failed, refused, spawn, stop), counts and sizes (body bytes, attempts, chain length, token counts), times and deadlines, hashes of project and transcript paths, and, when you enter them, verdicts, rubric ids and criteria outcomes. Full field list: [docs/spec/audit/events.md](docs/spec/audit/events.md). **Message text, prompts, replies, tool arguments or results, file paths and stack text are never recorded** (content capture does not exist in this release).
- **Where:** `$PRO_HOME/audit/` (`~/.professionals/audit/` by default). The directory is mode 0700; the spool files, `audit.db` and the owner token are mode 0600.
- **Retention:** 90 days by default for events (change it with `pros audit serve --manage`, Retention). Nothing is deleted on a timer; the setting is the default cutoff of a purge.
- **Turn capture off:** `export PRO_AUDIT=off`, or put `"capture_mode": "off"` in `$PRO_HOME/config.json`. `pros` then records nothing new. A one-time notice on stderr tells you this the first time capture starts in a home.
- **Look at it:** `pros audit status`, `pros audit summary`, `pros audit import`, `pros audit serve` (loopback dashboard).
- **Export:** `pros audit export --preview` shows what would be written; `pros audit export --out DIR --yes` writes a redacted export (`--format jsonl|csv|html`).
- **Purge:** `pros audit serve --manage`, open the printed URL, Manage, Purge (type `purge` to confirm). To delete everything: turn capture off, then delete the `$PRO_HOME/audit/` directory.

Operations guide: [docs/audit-operations.md](docs/audit-operations.md). Privacy rules: [docs/spec/audit/privacy.md](docs/spec/audit/privacy.md).

## Add your own professional

1. Ask your session: "Create a professional that audits systemd unit hardening." It summons `professional-smith`, which does the rest.
2. Or by hand: `pros new my-pro --purpose "..." --tags a,b`, edit `skills/my-pro/SKILL.md` (use `templates/professional/` as the guide), run `pros validate my-pro`, then `pros publish my-pro`.
3. You publish through a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md).

## FAQ

**Does this cost extra?** Each professional is a full Claude Code session, so it uses your usage. Idle ones stop after 30 minutes and personas default to the `sonnet` model.

**Does it run in the cloud?** No. Every session runs on your own machine.

**Can I watch a professional work?** Yes. `pros attach <name>` prints the tmux command to join its session. `pros watch` shows all of them side by side, read-only; `pros watch ra` only names that start with `ra`, `pros watch '*-lead'` only names that end with `-lead`.

**What if tmux is missing?** `pros doctor` tells you and shows the install line for your system.

**Does it work without the paste?** Yes. Run the two `claude plugin` commands yourself, then `pros doctor --link`.

## License

MIT. See [LICENSE](LICENSE).

## Upgrading from 0.3.x

Two defaults changed. Both can be turned off in `~/.professionals/config.json` (`$PRO_HOME/config.json`).

- **Batches and parallel work (0.5.4).** There is one live session per professional name, so tasks sent to one name run one after another. For parallel work, register the same folder under several names (`pros add <dir> --name a`, then `pros add <dir> --name b`; since 0.7.1 the second name is its own entry with its own sessions) and send to each. For a serial batch where every item must start with a clean context, send each item with `--fresh` (`pros ask <name> --fresh ...`): an idle session is replaced, a busy one is refused with exit 5, so wait for the answer before sending the next. `max_live` still caps sessions overall.
- **Message pruning is on by default (0.5.2, noted in 0.5.3).** Retention is 30 days (`msg_retention_days` in `config.json`; 0 turns pruning off). Messages of finished tasks older than that are deleted by the pump and by `pros prune`; open and unread messages are never touched.
- **0.5.2.** `pros send|ask --fresh` runs a task on a new session (an idle, empty one is replaced; a busy one is refused with exit 5). `pros prune` and the pump delete the messages of tasks finished more than `msg_retention_days` ago (default 30, 0 keeps everything). Summoning in a project whose `CLAUDE.md` imports outside files now says to use `--scope global`.
- **Wake on send (0.4.0).** `pros send` to an allowlisted professional that is not running now starts it, as `pros ask` already did; before, it exited 5. Turn off for all calls with `{"wake_on_send": false}`, or per call with `--no-wake`. With it off, `pros ask` also refuses instead of summoning.
- **Failover (0.5.0).** A task whose professional dies, or misses its deadline while broken, is re-run once on a fresh session (or on a `--fallback` you named). The first attempt may have partly done the work, so the re-run can repeat side effects; the new session is told so in its message. Turn off with `{"failover": false}` (or `{"max_attempts": 1}`).
