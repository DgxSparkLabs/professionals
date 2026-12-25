# Changelog

## Unreleased

- Known limit: when a professional's session is killed or dies just as a message is handed over, that message can arrive a second time after the restart. The second copy carries a warning: "possible duplicate: this id may already have been acted on before a restart; check before acting" or "previous attempt failed: check what is already done before repeating side effects". Earlier versions do this too.
- Known limit: after such a crash two sessions of the same professional can run at once for a while. Both can get the same task, and a task can get the answer of another task; the right answer may then come only as a note, or not at all. Earlier versions have the same code.
- Known limit: with Claude Code 2.1.358, `pros summon` without `--scope global` fails after 60 s in a folder Claude Code does not trust yet ("not ready"). Start Claude Code once in that folder and trust it, or use `--scope global`. Earlier versions do this too.
- Fixed: a person's answer to a question is delivered after `queue_max_age_s`. A question the hook showed stays open and is not dropped. A question nobody saw may be dropped, and a late `pros reply` still delivers the answer. The asker is not told that the person is busy. When `pros ask` cannot start the professional, the line names the task id and says `pros wait`. After a crash, a reply to the first of two questions from one asker does not mark the second question answered. Tests: `tests/test_candidate4.py`, `tests/test_v085.py`.
- Fixed: a task whose professional waits on a command it started does not time out while the pane is at the prompt. A question the plugin's hook showed a person stays open until that person answers. After a crash, a reply to one asker does not mark another asker's question of the same id answered. Tests: `tests/test_round5fix.py`.
- Fixed: the default home keeps the tmux socket name `professionals`. Another `PRO_HOME` gets its own socket. Stop your professionals before you update when you use an own `PRO_HOME`. `pros summon` does not refuse for a missing sign-in file. `pros doctor` notes that no sign-in was found, and that an API key or a cloud provider is fine. A login screen or first-run screen makes summon say `pros attach` at once and leaves the session up. The sandbox still allows the unsandboxed retry unless `allow_unsandboxed_commands` is false. Doctor no longer claims a Bash allowlist in the default mode. Tests: `tests/test_stranger_fix.py`.

- Fixed: what one asker sent under TASK and what was delivered is one piece of work, and one answer closes all of it. Different askers each get their own answer. A person answers a professional's question with `pros reply TASK`. A professional that read a queued task by hand and answers it is heard. `pros send ASKER --kind reply --task TASK` answers the oldest delivered unanswered question of TASK from that asker. A failed question stays open for a late answer only while no other attempt of it is answered and no question of TASK from that asker was answered after it was delivered. Otherwise the text is an addition. An addition is sent only when that asker already has an answer to TASK. If that asker's question is still queued, the send is refused in one line that says it is not delivered yet, and nothing is sent. If another attempt already answered TASK, the late reply is stored, not delivered, and the line says another professional has already answered TASK. If that asker never asked TASK, the send is refused in one line and nothing is sent. `pros reply TASK` treats the late case the same way, except that any later answer of TASK closes the failed question, and still answers the oldest of them. The mark `addition` crosses to the other machine. A machine whose `pros` does not know that mark shows the addition as an ordinary note, and an old `pros wait` can return the addition in place of the answer. Tests: `tests/test_named_reply.py`, `tests/test_round5.py`.
- Fixed: the README names what a professional may do, explains `--scope global` at the first summon, says that `pros add <dir>` registers a folder for good and is a decision about trust, and says that `pros audit status` on a fresh home prints `no audit data yet; run: pros audit import`. Tests: `tests/test_stranger.py`.
- Fixed: a reply answers the oldest delivered question of that id that is still unanswered, never one still queued unless it was read by hand. What one asker sent under that id and what was delivered is one piece of work: one answer closes all of it. Different askers each get their own answer. A further reply, when no delivered question with that id is still open, is an addition to the asker whose question was answered last, in the same window, delivered like a note. `pros wait` and `pros read` show the answer and the additions in order. The pasted text says "No answer is expected." Pros sends nothing back. `pros reply` and `pros send --kind reply` say that the task is closed and the final message is not sent. A note while the task is open is progress: `pros wait` prints it and keeps waiting. Tests: `tests/test_reply_contract.py`.
- Fixed: `pros send --fresh` and `pros ask --fresh` stopped the idle session before a later refusal, so a refused order left no session. A refused order now leaves the session as it stood. Tests: `tests/test_fresh_refuse.py`.
- Fixed: what one asker sent under that id and what was delivered is one piece of work: one answer closes all of it. Different askers each get their own answer. A further reply, when no delivered question of that id is still open, is an addition. A Stop hook cut off before it wrote idle left the seat busy, so the asker got no answer and queued messages waited. The pump answers once and frees the seat only when the last assistant text says stop_reason end_turn, is newer than the question, no user record follows it, the pane has been quiet for some seconds, and `claude agents` is not busy. A record with no stop_reason is sent only when `claude agents` says idle. A line from the middle of the work is never the answer, and a later question never gets the earlier answer. In doubt it waits. A late Stop hook does not answer again. A recovered status does not count as the answer, and the same status does not go out twice. Words of an earlier turn never answer a question handed over after those words were written. An ordinary answer is not held back when the new record is late or the first line repeats. Recovery sends only a finished text written after the open question. A Stop hook that holds old words leaves the seat busy, so a late record can still be answered once. Tests: `tests/test_stop_cut.py`, `tests/test_round5.py`, `tests/test_latehook.py`.
- Fixed, for a stranger's first run: `pros summon` and `pros ask` say that Claude Code is missing before they refuse for low memory; with no session running, low memory does not advise stopping one. `pros new --purpose` refuses a text `pros validate` would refuse (20 to 300 characters). `pros audit status` with nothing recorded prints `no audit data yet; run: pros audit import` and exits 0. The README names the 1500 MB a session needs, PATH, the root mode, one test file at a time, and that the audit is on by default. Tests: `tests/test_stranger.py`.
- Fixed: `pros send --kind reply` closed the asker's task even when the reply went to a third party. Only a reply to the one who gave the task can close it. The first reply to a task, by `pros reply` or `pros send --kind reply`, is the answer: it closes the task and is handed over at once. After that, a turn's final message goes to nobody; more to say is another reply, which reaches the asker as a note. A turn that was given the task and ends with no reply still uses its final message as the answer. A reply counts only for the question that came before it. Tests: `tests/test_send_reply.py`, `tests/test_reply_after.py`.
- Fixed: `pros summon` of a live professional at a permission dialog ended with 5; it reuses the session again (`reused=yes state=dialog`). The first-run screen still needs a person. `pros ask` stores the task before it starts the professional, so a failed start does not lose the task. Tests: `tests/test_summon.py`, `tests/test_messaging.py`.
- Fixed: a new task told joined sessions and the pi harness to run `pros now`, where that command cannot work. The line is only on a summoned professional's task. Tests: `tests/test_now.py`.
- Fixed: the words of the first-run screen in ordinary pane output were taken for that screen, so nothing was delivered. The real first-run screen, with `❯` before its first choice, still counts; the same words above an ordinary prompt box do not. Tests: `tests/test_newcomer.py`.
- Fixed: the `--job` hint can be run as printed; a refused `--job` no longer blocks the send; a failover keeps the job; the watch box drops the job after the answer; the audit notice names a file that exists from the plugin cache. Tests: `tests/test_job.py`, `tests/test_newcomer.py`.
- Fixed: the README "Why it is safe" said professionals run inside your own Claude Code permissions. They start in `bypassPermissions`; credentials, `deny_paths` and the pros state files stay denied; a stricter mode is `dontAsk`.
- Fixed: a working or idle professional whose pane showed usage-limit words as ordinary output (an answer, a file, a log, a search hit) was taken for a usage limit: delivery stopped and the summoner was alerted. Only Claude Code's own notice line is `limit` now. A line that is exactly that notice still is, even when a file could have printed it. Tests: `tests/test_usage_limit.py`.
- Mixed old and new pumps: an old agent or an old `pros-pump` still treats a grep-style usage-limit line as a limit and can repeat "needs attention: limit". Restart that old agent and any old `pros-pump` session. Until then, a new pump no longer clears a limit alarm flag while those words stay on screen, so the note is not sent again each round. A permission dialog still raises its own alarm. Tests: `tests/test_usage_limit.py`, `tests/test_reply_after.py`.
- Fixed, for a first install: the README names Claude Code, the account it needs, the install line, PATH, and both ways to install. A session at the first-run text-style screen, including the real screen with `❯` before the first choice, is `needs approval`; `pros summon` says so, names `pros attach`, and leaves the session open. `pros doctor` names the missing sandbox program. The audit notice points at a file that exists. Tests: `tests/test_newcomer.py`.
- New: `pros now "WORDS"` lets a professional say in one plain line what it makes and how far it is. The watch box "who is here" shows that line in three columns. An agent whose own command or helpers still run is working, not waiting. Tests: `tests/test_now.py`, `tests/test_watch_who.py`.
- New: `pros send --job "WORDS"` names the job of a task. The watch box never shows words cut from a message: it shows the agent's `pros now` line if newer, else `--job`, else "job not named" and what the register says the agent is for. Text that does not fit ends in "…", and a long name goes on at its hyphen. A task without `--job` still goes out. Tests: `tests/test_job.py`, `tests/test_watch_who.py`.

- Fixed, for professionals on other machines (each with a test in `tests/test_peers.py`):
  - A `peers.json` that could not be read for a moment, or had a wrong entry, made every waiting message fail as "refused", on either side, and
    an answer given meanwhile was never sent. Such messages now wait and are sent again. A home that is really not listed is still refused.
  - `NAME@NAME`, the long form of `NAME`, left the task open after its answer, which ended in a false timeout.
  - A professional added here with the name of a peer, while a message for that peer waited, stopped every delivery pass of this home.
  - A line from ssh that is not UTF-8 ended `pros send` with an error and stopped the delivery passes.
  - `pros receive` ended without an answer on some malformed input, so the sender would have tried again for ever; it now refuses it.
  - A message refused after its `pros send` had been killed was dropped without telling the sender.
  - A message that the other side had stored but not queued (its `pros receive` died in between) counted as delivered and was never read. The
    second copy now queues it.
  - An answer that the other side refused counted as given. `pros reply` now fails and the task stays open; the asker of an answer refused
    later, or of an automatic one, is told. The 2 MB limit counts the text, not its ASCII escapes: 1 million Hebrew letters, not 333,000.
  - Another machine could answer, or end, a task that was never sent to it, and could have an answer sent to a third place (`reply_to`).
  - A machine that hangs held up every delivery of this home for up to 25 s at each try. Waiting messages are now tried in their own process.
  - A note or an answer was left unread when the session it waited for died. It now starts the professional again.
  - Text that is not UTF-8 was taken by the other side and could never be delivered there. The bad bytes now arrive as `?`.
  - Advice that could not work across machines ("summon it again", `pros withdraw` of a task that is already there) says what does work.
- Fixed: Claude Code 2.1.355 asks "Trust this repository?" when a professional's folder lies in a git repository. `pros` did not know the
  wording and waited until its time was up. It answers when the repository itself is the registered folder; for a folder inside a
  larger repository it does not answer and says why.
- New: professionals on other machines. `PRO_HOME/peers.json` names other homes and how ssh reaches them; `pros send`, `ask`, `reply`, `wait`,
  `withdraw` and `list` then work with `NAME` (the professional of that home) or `NAME@HOME` (a helper beside it). `pros receive --from HOME` is
  the one command the other home's ssh key may run. A message is stored and queued here before it is sent, sent again after 5, 10 .. 120 s until
  the other side has stored it, kept in order, and counted once there by its id. A task or an answer starts its sleeping professional; a start
  that fails is told to the sender and tried again every minute. An unknown receiver is refused and the sender told. `--now` works across
  machines: the receiving side decides whether the note can reach the running turn, and its receipt tells the sender. `--fallback` stays for
  one machine. Without a `peers.json` nothing changes. Tests: `tests/test_peers.py` (two homes and a stand-in for ssh, `tests/fake_ssh.py`).
- Fixed: a professional that had the words of the folder trust question in its shown output was reported as waiting for an approval.
- Fixed: each running `pros wait` made its own delivery pass over all sessions every 2 seconds, so eight waits at once kept more than one
  core busy. Waits that run at once share one pass now.
- Fixed: a task sent again after a refused start was stored a second time, so the professional later got the same order twice or three
  times. The copy that still waits is started now, with the later deadline.
- The README names `claude-selfcompact` as the recommended companion plugin and shows the one setting that loads it.
- New: `pros watch [filter ..]` shows every live professional side by side, read-only. A filter is the start of a name, or a pattern with `*`.
  A pane opens when a matching session starts and closes when it ends; the first pane lists who is here and why each one is in its state.
  The view closes when its last watcher leaves. Tests: `tests/test_watch.py`.
- Fixed: a task no longer closes while the professional's own helpers work. A turn that ended with a background subagent or workflow still
  running sent its status line as the final answer. The Stop hook's `background_tasks` list is read now: the message becomes a status and
  the task stays open. `pros wait --help` says that one wait lasts at most `max_ask_wait_s`.
- Fixed: a task also closed early when a helper professional's answer arrived in the second its caller's turn ended: the helper's task was no
  longer open and its answer not read yet, so the caller's progress line became the final answer. An unread answer keeps the task open now.
- Fixed: a task also closed early when the professional queued its own compaction (the `claude-selfcompact` plugin) and ended the turn with a
  progress line. The task stays open until the turn after the compaction.
- Fixed: a session without hooks could stay "not ready" although its prompt was there: the answer of `claude agents` was asked once per
  process and kept. It is asked again after 15 s, and every second while a session starts.
- Fixed: `pros evaluate` refused every task that a professional had sent while it worked on a task of its own ("no task ... here"), so a
  lead could not rate its helpers. It accepts them now; still only the caller or the user may rate a task.
- Faster: waiting no longer burns a processor core. With 8,700 stored messages every look of `pros wait` (five a second) checked the date of
  every message file and copied every message. Now the folder is walked only when its own time changed, and only the messages asked for are
  copied (`all_msgs(task=..., kind=...)`). Measured on that folder: one look 147 ms -> 5 ms of processor time; a 20 s wait 17 s -> about 8 s, the
  rest being the upkeep pass every waiting process runs every 2 s.
- New: `pros send --now --kind note`. A busy professional reads it at its next tool call instead of at the end of its turn, which
  can be an hour. A PostToolUse (and PostToolUseFailure) hook returns it as `additionalContext` in the usual `[pro-msg]` form, with a first
  line that says what it is: a note that changes the running task, or one apart from it. Notes only: a task sent into a running
  turn would leave the running task without its answer, so it is refused (exit 2). A tool call inside a sub-agent does not take the note. A professional waiting in
  `pros wait` or `pros ask` is reached too: its wait ends early with exit 3 and says the awaited task is still open. A command it is running
  (`sleep`) is never interrupted, and the sender is told "queued, not delivered yet". The Stop hook, the idle paste and the new hook claim by
  the same rename under the session lock, so a message arrives once; state, audit events (`via` stays paste or stop-hook), `pros inbox` and
  the `team` queued count stay true. Cost: the hook command tests for a flag file in the shell and starts Python only when a `--now` message
  waits (about 3.4 ms per tool call measured, against 385 ms with Python). Safety: same send rights; at most `urgent_max_queued` (3) urgent messages
  per target (exit 4); never into a session at its context limit or being compacted; sessions started before this version, Pi and joined
  sessions get normal delivery and the sender is told why (SessionStart reports `--caps posttool`). PROTOCOL gains a line that an URGENT hook note is a
  normal peer message, with a real run in mind: a model refused a note because it arrived in a hook. Tests: `tests/test_urgent.py` (the fake
  claude gains `STEP`, `ASKW`, `FAKE_OLDHOOKS` and runs the commands of `hooks.json`).
- Fix: `pros team --tree` left out professionals that had sent each other tasks once the call that started them was older than
  `--since`. They now show, starting at one that no other of them summoned. Tests: `tests/test_tank_features.py`.
- New: tokens per task. `pros audit-trail NAME` (text and `--json`) shows what the agent spent on each task, from the moment the
  task reached it to its reply: `tokens` per row with input, cache_write, cache_read, output and total (text shows output and
  total; cache reads dominate a total). Each assistant message counts once (key message id + request id, also across the files of
  a resumed session). A task still open is counted so far (`open`); messages received mid-task fall in the window; where two
  tasks overlap in time the shared tokens are reported apart (`shared`, with the task ids) and not added to either; a session
  restart adds its transcript; a missing transcript, a harness other than Claude, or a task not delivered yet is `known: false`
  ("not known"), never 0, and one missing file of several marks `partial`. Tokens of tasks the agent sent on (parent link) show
  as `helpers`, never in the parent's total. Transcripts are found by time with a byte search and read forward; nothing is
  cached or written. New file `lib/pros_audit/tasktokens.py`. Tests: `tests/test_task_tokens.py`.
- Fix: a session that hit Claude Code's "Context limit reached" (auto-compact off) was shown as `ready: accepting input`, so its caller
  waited and the work stood still. It now has its own state `ctxfull` (not the usage `limit`): red in `pros team`, `--json` and `--tree`
  with the cause "blocked: context full, being compacted". The pane notice must start the line (or follow a result mark): the same
  words in an agent's text, a quote or the input box do not count. pros itself recovers it from the pump (no new daemon): after
  `ctx_settle_s` (8) of notice and `ctx_quiet_s` (10) of silence it types `/compact` with a keep-instruction (`ctx_keep`), waits, then
  tells the agent to go on with its open task (`ctx_resume`). One attempt at a time (the session lock plus a phase in the state file),
  a repeat tick does nothing, and a session that compacted itself first is left alone. Queued messages are not typed into the full
  session (also not by the Stop hook) and are delivered after. If `/compact` does not start within `ctx_start_s` (45) or end within
  `ctx_compact_timeout_s` (600), the row says "blocked: compaction failed, needs a person (pros attach NAME)" and the summoner gets
  one note; `ctx_rescue: false` only shows the state. `pros wait` names the cause while pros compacts (exit 3 at the timeout) and
  ends with exit 5 when a person is needed. Tests: `tests/test_ctx_limit.py` (the fake claude has `FAKE_CTX_*` switches).
  An answered notice stays on screen above "Compacted", so a notice counts only while no compaction result or new agent bullet is
  below it. Checked on a real session (Claude Code 2.1.354) that filled up several times in one task and finished it.
- Test fix: `tests/test_v070.py` `test_summon_argv_and_ready` no longer needs the provider's `agent` program on the caller's PATH
  (it failed in a systemd user unit); it sets `tool_sandbox: {}` for that test, the argv, guard and ready checks are unchanged.
- Fix: a watcher could shrink a professional's window. A second tmux client (even `attach -f read-only,ignore-size`) in a small pane
  resized the window (seen: 161x3), the input prompt was off screen, and messages to an idle professional stayed queued with no
  error. pros now holds every session window at 200x50 (`window-size manual`), repairs a shrunk one before each delivery, and
  `pros attach` keeps that size. Tests: `tests/test_tank_fixes.py`.
- Fix: undelivered messages are no longer silent. When a free session cannot take a message, pros records why; once a message has
  waited 60 s on a free session, `pros team` shows "free, but N unread message(s) not delivered: <reason>" (`undelivered` in
  `--json`), the event log has `undelivered`, and the sender gets one note. Tests: `tests/test_tank_fixes.py`.
- Fix: a task closed too early. When a professional ended its turn while tasks it had sent to others (under any task id) were still
  open, its final message became the reply and the caller's `pros wait` returned. Now that final message is a `kind=status`
  ("waiting on X"), and the reply comes from the turn that ends after those tasks end (or `pros reply`). A task sent back to a
  professional in the caller's chain never holds the reply, and the deadline still ends a task in every case.
  `start-timing` events log how long each step of a session start took. Tests: `tests/test_tank_fixes.py`.
- New: agents registering agents. A professional may run `pros add` for a folder inside its own folder (or an `--add-root` the user
  set on its entry, or config `agent_add_roots`), and `pros remove` for the ones it registered. Flags that widen trust or
  permissions stay the user's, a folder with hooks, MCP servers or allow rules stays the user's, and the new entry inherits its
  parent's mode, allow list, deny paths, harness, plugins and sub-agent setting. Limits: `max_depth` (registration depth) and
  `agent_add_max` (default 8 per parent); config `agent_add: false` turns it off. Each one is logged (`agent_add`).
- New: `summon_window_s` (default 3600) is the window `summon_budget_per_hour` counts in; `summon_budget` is an alias that wins.
- New: memory guard. A new session is refused with exit 4 while MemAvailable is below `min_free_mb` (default 1500; 0 turns it off).
- New: `pros add|enable --session kept|fresh`: with `fresh`, `pros send` and `pros ask` start a new session per task unless
  `--keep`; `kept` (and no setting) is the old behaviour.
- New: plugin dependencies. Config `plugins` (every claude session) and `pros add|enable --plugin plugin@marketplace[=owner/repo]`
  load Claude Code plugins with `--plugin-dir` from the installed copy or the marketplace clone (an unknown marketplace with a repo
  is added once); the user's settings and the folder are not changed. A missing plugin is a warning; the session still starts.
- New: `--deny-subagents on|off` (and config `deny_subagents`) denies the built-in Agent/Task tool, so helpers are made through pros.
- New: `pros team --tree [--color auto|always|never] [--since 2h] [--json]`: the call tree of tasks, each professional with its
  state and cause (tool, command, helper it waits on, background jobs, ready, blocked on a person, stuck, stopped), colored, with
  its session tokens. `pros team` has a TOKENS column and a `>` line for every open task a professional sent ("waiting on X").
  Tests: `tests/test_tank_features.py`.
- New: `pros withdraw TASK` takes back a task the sender no longer wants. A task still queued is removed from the queue and failed with "withdrawn by sender" (the sender gets a "dropped" note); one already delivered runs on, and the session is not touched (`runs on`, exit 0); an unknown or finished task exits 1 with the reason. It never waits on a busy session. Tests: `tests/test_withdraw.py`.
- Fix: a queued task now has a maximum queue age, `queue_max_age_s` in `config.json` (default 21600, six hours; 0 turns it off). A task
  still queued that long after it was created fails with "queued too long, never delivered", and its sender gets a "dropped" note.
  Without this, an order left in a queue for days could be delivered into a new, unrelated session. A task past its deadline but under
  the max age still stays queued with the one "not delivered yet" note, and a `--fallback` task still re-runs on its fallback. A
  restarted session drops over-age queued tasks instead of adopting them. Tests: `tests/test_stuck_wait.py`.
- Fix: a task's deadline now starts when the task is delivered to the seat, not when it was queued. Before, a task queued behind a
  long turn could pass its deadline while it waited and was dropped, so the sender thought it was being worked. Now a queued task
  never expires for waiting. When its original deadline passes, the sender gets one progress note ("not delivered yet"), and
  `pros msgs` keeps showing it as `queued`. A task with `--fallback` still re-runs on the fallback at the deadline. A restarted
  session takes over queued tasks of any age. Tests: `tests/test_stuck_wait.py`.
- Fix: the Pi deny guard now resolves a tool's `path` or `file_path` against the folder (collapses `./` and `../`, follows symlinks) and compares it with the resolved deny entries. A folder's relative deny entry such as `secret.txt` was guarded only by its absolute spelling, so a relative read passed.
- Stuck waits (map: `docs/stuck_wait_map.md`): a Pi turn that ends with an error and no text now fails its task at once and tells
  the sender with the error text (before: the caller waited for the deadline note); with `--fallback` the task re-runs there. The
  queued, never delivered tasks of a dead session are re-run (failover) or dropped with a note, not left to their deadline. A
  restarted session takes over its name's queued tasks from queues no live session reads. `pros send|ask --deadline SECONDS`.
  `max_queue` (default 0, no limit) refuses a task to a full queue, or sends it to `--fallback`. Every note that ends a task has an
  `outcome`, and `ask`/`wait` print `final: done|failed|timeout|dropped|open (reason)`. Deadline-extension, tool-denial and
  "died, summon to resend" notes no longer end a wait as if the task failed (the task lives on). A task's own `--deadline`
  also sets how long its final message is taken as the reply. Tests: `tests/test_stuck_wait.py`, `tests/test_v070.py`.
- Card 1732: `pros summon NAME --fresh` or `--harness X` on a session that is still alive printed `ready ... reused=yes` and
  exit 0, so the caller thought a new session or another harness was running. It now fails with exit 5 and names
  `pros stop NAME`. A plain summon, or the same harness, still reuses the live session. Tests: `tests/test_summon_live_flags.py`.
- Speed: every command read every stored message 4 to 7 times, and a waiting `pros ask` did so again at every look, so a reply
  took seconds once thousands of messages were kept. A file is now read again only when it changed; a private cache
  (`run/msgs-cache.json`, 0600) is never the truth, and holds no deleted or pruned message. Tests: `tests/test_msg_scan.py`.
- Speed: `pros team` and `pros pick` walked every message twice for each verdict, and `team` and `inbox` read all messages 2 and 3
  times: now once each. Tests: `tests/test_verdict_titles.py`.
- A pi session gets the full text of a message up to 32 KB instead of the `Long message ... pros read` pointer over 2 KB: a pi
  session without a shell could not read it and never answered. Other harnesses are unchanged. Tests: `tests/test_v080.py`.
- Card 1606: `pros team` and `pros list` show `needs approval` when a session waits on a permission, folder trust or imports
  dialog (before: a bare `dialog`), and the footer explains it. A joined session's tmux pane is now read too, so its dialog
  shows (before: `working` or `ready`). `waiting` (a command it started still runs) is unchanged. Tests: `tests/test_v080.py`.

## 0.9.4

- Card 1594: `pros audit-trail NAME` (every task: request, reply, verdicts, time taken, refused tools), `pros lessons NAME`
  (bad/neutral reasons and failed evaluations grouped into a PROPOSED `LESSONS.proposed.md`; never edits a prompt), and
  `pros inbox` prints one line of unrated replies instead of a rate line per task. Denied calls are kept per task.

## 0.9.3

- Tests: the audit tests (the suite's known 24 failures + 2 errors) now pass inside a professional session too: they
  built their environment by hand and kept `PRO_SELF`; they share `helpers.user_env()`, which drops every session variable.
- Spec: the audit's user-only gate states its `setsid` limit (same Unix user; a detached process is not a descendant).

## 0.9.2

- Safety: a Cursor model on Pi (`guard: none`) ran its tools in Cursor's own agent, unseen by the pros guard. pros now
  points the provider at a per-session wrapper (`CURSOR_AGENT_PATH`) that starts the agent in bwrap: `/` read-only,
  writes only in its folder and Cursor's own dirs, protected paths, the pros home, Pi's auth and `.env`/key files hidden.
  Shown as `guard: sandbox`; no bwrap or no agent refuses the summon; `harnesses.pi.tool_sandbox: {}` opts out.
- A Pi session is told to answer with its final message (pros already sends it as the reply), never with a shell
  command: seen live, a Cursor model hung 10 minutes on Shell calls for `pros reply` and `echo ok`.

## 0.9.1

- Safety: the user-only gate (`unblock`, `audit`, `add` and the rest) could be lifted inside a professional session by
  unsetting `PRO_SELF` and pointing `PRO_TMUX_SOCKET` at a server that does not exist (seen: `pros unblock` added a rule).
  The ancestry check now counts any tmux server pros started, whatever the environment says, when it serves
  the same pros home (a symlink to it counts; a test's temporary home does not).

## 0.9.0

- The pump loop (`pros pump --loop`, the `pros-pump` tmux session) re-execs itself when its script changes on disk.
  Seen live: a task timed out with `target state: idle` while its professional waited on its own suite, a case 0.8.7
  extends; the timeout came from a loop started hours before 0.8.7 and still running the code it loaded then.

## 0.8.9

- A denial note never suggests an interpreter wildcard (seen live: `--allow 'Bash(python3 *)'` for a `python3 -c` one-liner
  that only read a file). A call that only reads one file gets `use Read on FILE`; other inline code or a bare runner
  gets no rule (put it in a script, allow just that script); `pros unblock NAME` without `--allow` refuses to guess one.

## 0.8.8

- The 0.8.7 deadline rule also covers a professional still in its turn when it shows activity in the last 2 minutes (a
  hook, or a write to its transcript: tool calls and results): the deadline moves, one note, same `deadline_extend_max_s`
  cap. A turn quiet for longer still gets the timeout note (`target state: working`); one quiet for `stuck_min` is stuck.
  A task sent with `--fallback` is never extended: its fallback still runs in parallel at the deadline.

## 0.8.7

- A task timed out with "target state: idle" while its professional had ended its turn and waited on a test run in a
  background shell (pane: "1 shell still running"). Such a professional is not idle: at the deadline pros moves the
  deadline by `deliver_deadline_s` (up to `deadline_extend_max_s`, default 7200 s, past the first one) and tells the
  sender once; after the cap the timeout note says `target state: waiting`. One still in its turn keeps the timeout note.
- `pros pick`: when the only professionals with verdicts on the kind are busy, it names them (`busy: NAME (working; ...)`,
  JSON `busy`) and picks none, instead of an arbitrary free one.

## 0.8.6

- Verdicts are used (card 1563, learn and grow). `pros pick --for "<kind of job>"` returns the best free professional for
  that kind from its verdicts, with a one-line reason: recent good before neutral before bad (each verdict halved per
  7 days), ties to the description that fits the job best, then to the fewest busy minutes in 24 h; `--json` gives the ranking. Two bad verdicts on a kind since the last
  good one there keep a professional from being picked for that kind until a good one. `pros rate --kind K` names the kind;
  older verdicts match by their reason, task id and task title.
- `pros team` prints a `good at / weak at` line per professional from its verdict reasons (`--json`: `good_at`, `weak_at`).

## 0.8.5.1

- A professional whose record pros dropped while its pane still lived (the wrong "gone" fixed in 0.8.5) could not be
  reached: `pros send` said "not running; starting it", then "duplicate session". Summon (and so send and its wake) now
  adopts a live pane with no record: it takes back the dropped record (pros keeps a copy under `run/dropped/`) or
  rebuilds it from the program's own argv and its history row, writes an `adopt` history row (the run shows open again),
  and delivers there. A second session is never started; a live pane pros cannot rebuild fails with how to attach or close it.

## 0.8.5

- A summon right after a professional's program exited started nothing: the exited pane stays open for 20 s
  (`[pro: exited N]`) and tmux refused the new session ("duplicate session"). pros now closes an exited pane before it
  starts the new run; a live session is still reused. The new run keeps the model and thinking it was summoned with
  (checked live on two voice pros: `--model claude-opus-5-5 --effort high` after the restart, transcript model the same).
- A live professional was taken for exited when its screen showed the text `[pro: exited` (a grep of pros, a test it
  wrote): summon dropped its record as "died" and tried to start it again. Only the shell's own last line
  `[pro: exited N]` counts now.
- A restart resent tasks answered long before. One reply closed only one message of a task, so add-ons sent under the same
  task id stayed open. A reply now closes every delivered message of its task, and a restart never resends a task
  message older than the professional's last reply to that task; only the task in flight is resent.

## 0.8.4

No professional on a model nobody chose (card 1586: professionals were seen on Fable).

- Model precedence ends in a built-in default `opus` (after `--model`, the entry, the persona and config `model`). Before, with none of them, pros passed no `--model` and the session ran on Claude Code's own default, which the `fable` block never saw.
- The pump reads the model each Claude session really runs on, from its transcript: `pros team` shows it (`--json` `seen_model`; in brackets in the table when it differs, with `(blocked)`). A blocked model the user did not store on that professional sends one note to the user and the summoner; the session is not stopped.
- Tests: `tests/test_v084.py`.

## 0.8.3

Worker verdicts are hard to forget (audit-24h: the lead's log of what each worker is good at stayed empty).

- `pros rate <name> good|neutral|bad "why" [--task T]`: neutral and a positional why are new; the verdict names its task (default: that professional's last DONE task for you). `--note` still works.
- While a task you sent has a DONE reply and no verdict, `pros inbox` and `pros read` of the reply print `rate: pros rate NAME good|neutral|bad "why" --task T`. Professionals are not nudged; they use `pros evaluate`.
- `pros evaluate` also logs its verdict there (passed=good, partial=neutral, failed=bad), so it counts as a rating; it does not change session scoring.
- `pros team` shows each professional's last verdict (`verdict` column, `--json` field `verdict`).
- Tests: `tests/test_v083.py`.

## 0.8.2

Unblock restarts keep the run, and automatic unblock never widens past a script.

- An unblock restart (automatic or `pros unblock`) keeps the model, thinking and harness the live session was summoned with. Before, it passed no model, so the entry, persona or config model won (seen live: a `--model claude-sonnet-5-5` professional came back on opus).
- `auto_unblock` names the script for an interpreter call (`Bash(python3 tools/check.py *)`, not `Bash(python3 *)`) and never adds a too-wide rule by itself: bare `Bash` (a call that starts with `$(...)` or a path-less word) or a runner with no script (`python3 -c ...`, `bash`). Those denials get the usual note with the `pros unblock --allow` line, and the user decides. Rules already on an entry are not touched.
- `pros team --json`: a joined (ad hoc) session's `waiting` row keeps its `task`, as 0.8.1 did for professionals (found by the Pi/Grok review trial).
- Every other start pros makes by itself keeps the asked model and thinking too: a wake on send after the session died or was reaped, a re-run, `pros summon` of a dead one (history rows carry `asked_model`/`asked_thinking`). `pros stop`/`disable` resets to the defaults; an explicit `--model` wins.
- Allow ceiling: a folder added with `--allow` rules keeps them as its ceiling; auto-unblock adds nothing there (the note says so) until the user runs `pros unblock`. A module run gets `Bash(python3 -m mod *)`. Rules pros adds are also listed in the entry's `auto_allow`.
- Re-add: `pros add <dir> --allow ...` sets the allow list to the rules given (before: merged into the old list, so a wide auto rule survived until remove + add); `--allow` or `--refresh` drops the rules auto-unblock added, unless `--keep-auto-rules`. The output lists the rules and what was dropped. `tests/test_v060.py` `test_refresh_updates_allow_list` now expects the set list instead of the merged one (it asserted the old merge).
- A re-add of a changed folder without `--refresh` printed `updated` (or `nothing changed`) and left it `changed`; it now says `NAME is still changed ... pros add DIR --refresh`.
- Fix: a denial seen while an earlier auto-unblock restart still held its lock was dropped (no rule, no note); the pump now retries it on a later pass.
- Guard mark: `pros team` and `pros list` show `guard` (`pros`, `paths`, `none`, `unknown`); a Pi professional on a `cursor/` model (harness field `unguarded_models`) is `guard: none`, because Cursor's agent runs its tools where the pros guard never sees them. `pros add`/`enable` warn. No other behaviour change.
- Docs: the harness trial table (`docs/harness-trials.md`, card 1589).
- Tests: `tests/test_v082.py`.

## 0.8.1

Delivery cap without the pump wait (spec 064 T113) and no reply noise from a waiting professional.

- `max_blocks`: when the cap ends a chain of Stop-hook deliveries and messages wait, the Stop hook starts `pros deliver-idle <session>` (internal), which pastes the next one as soon as the session is idle at its prompt. Before, it waited for the next pump pass (up to `pump_interval_s`, 5 s): every ~10th back-to-back voice turn paid that. The "hit the delivery cap" note is gone; the capped turn's final message now still goes out as the auto-reply.
- A professional whose turn ends while a command it started still runs (`waiting`) sends its final message as `kind=status`: in the inbox, never pasted or woken, not returned by `pros ask`/`pros wait`; the task stays open and the next turn end or `pros reply` answers it.
- Hook dedupe (the same hook fired twice) adds the transcript size to its key: two consecutive turns with an identical payload were taken for twins and the second Stop hook was dropped.
- `pros team --json` (card 1601): a `waiting` row keeps its `task` id (before: only `busy` rows had one), and working/waiting rows add `title`, the first line of that task's message, cut at 120 characters.
- Spec 4.8. Tests: `tests/test_v081.py`. The stub `claude` no longer fires UserPromptSubmit on a Stop-hook continuation (Claude Code does not); that reset the block count, so `test_block_cap_then_pump_finishes` never reached the cap before.

## 0.8.0

Ad hoc professionals and three live states (task adhoc-1126, card 1606).

- `pros join <name>`: any plain Claude Code session (for example the lead) joins the bus under a name. It sends as that name; professionals message it with `pros send|ask <name>`; replies, tasks and summoner notes reach it by themselves. Delivery: Stop hook when busy; while idle the new `asyncRewake` Stop hook `pros hook listen` (wakes the model with the message, exit 2), or a paste into its tmux pane (pane checked to still hold the joined process). `pros leave` (or the session's end) moves unread mail to the user's inbox. Not on the list: never summoned or started.
- `pros team` / `pros list`: `working`, `waiting` (turn over, a command it started still runs: checked in the process tree, not guessed) and `ready`. JSON rows add `activity` and `bg`. A waiting professional is not idle-reaped and not replaced by `--fresh`.
- Config `adhoc_listen_s` (default 3300). hooks.json gains the listener. Spec 4.7, R6a.
- Tests: `tests/test_v080.py`; the stub `claude` exports `CLAUDE_CODE_SESSION_ID`/`CLAUDE_PID`, runs typed `RUN <pros args>`, starts `BG <n>` background shells and emulates asyncRewake (`FAKE_REWAKE=1`).

## 0.7.1

A second name for the same folder (spec 026, 064 T200).

- `pros add <folder already registered> --name b` now registers `b` as a second entry for that folder, with its own `pro_id`, history, live session `pro-b` and session ids; the two names never share a session. Before, it said "already registered" and ignored `--name`.
- `pros add <dir>` with no `--name`, or with the name the folder already has, behaves as before: nothing changes, or the given flags update that one entry.
- Test: `tests/test_v071.py`. Updated: `tests/test_registry.py` `test_same_path_twice_changes_nothing` asserted the old ignore-`--name` behaviour; it now checks the repeat add with no name and with the same name.

## 0.7.0

pros is harness-agnostic (task harness-1126): a professional can run on Claude Code or on the Pi agent with any model Pi has.

- Harness registry: built-ins `claude` (unchanged behaviour) and `pi` (`~/.local/node/bin/pi --mode rpc`, `~/.local/node/bin` put in front of the session's PATH). Config `harnesses` overrides or adds; new `pros harness list [--json]` and, user only, `pros harness add|remove`.
- Per professional: `pros add <dir> --harness H --model M --thinking T` and `pros enable <name> --harness/--thinking` store `harness`, `model`, `thinking` on the entry; `pros summon --harness/--thinking` for one run. On claude `--thinking` is `--effort`.
- Pi messaging path is an RPC bridge (`pros bridge`, in the tmux pane): busy/idle from `agent_start`/`agent_settled`, final text as the auto-reply, queued messages delivered as RPC prompts, dialogs cancelled. send/ask/reply/inbox/task ids work across claude and pi both ways.
- Pi sessions under `PRO_HOME/pi-sessions`, resumed by id (`--session-id`), forked with `--fork`, only within the harness that made them.
- Models: the no-Fable block (`blocked_models`) applies to claude only; on pi the model comes from the entry or summon, else Pi's own config. Persona and config models are not passed to pi.
- Deny rules on pi: a per-session Pi extension blocks Pi tool calls that name a protected path, counted in DENIED with the usual note. Known limit: Pi's cursor provider runs tools inside Cursor's own agent, out of reach of that extension; Cursor's own permission config applies.
- Caller evaluations: new `pros evaluate <task> passed|partial|failed|inconclusive` (the task's caller or the user) records an audit evaluation; new `pros evaluations [name]` (anyone) shows verdicts per professional with harness, model and thinking. The session protocol tells every caller to read them before choosing and to evaluate every answer.
- `pros team` has HARNESS and MODEL columns; `pros show` prints the harness line.
- New `skills/professionals/worker-brief.md` (worker brief template, with Grok-medium real-work and Luna-max grunt-work examples); SKILL.md, README, spec 4.6 updated. Tests: `tests/test_v070.py` with a stand-in Pi, `tests/fake_pi.py`.

## 0.6.1

Automatic unblock (task unblock-auto-1126): a denied call no longer waits for someone to run `pros unblock`.

- The pump applies the unblock itself for a new denied call that no deny rule caused: it adds the suggested rule to the entry, restarts the professional with its history (open task resent once), tells it to retry, and sends the summoner one line. It runs in a process of its own (`pros auto-unblock`, hidden), since the pump can run inside the session being restarted.
- Deny-rule hits (credentials, `DEFAULT_DENY`, `deny_paths`, pros state) stay blocked and are reported as before. A rule already on the entry is not applied again (no restart loop): the usual note goes out.
- Switch: config `auto_unblock` (default `true`); per professional `pros add <dir> --auto-unblock on|off` and `pros enable <name> --auto-unblock on|off` (user only); `pros show` prints it.
- Audit: `registry_change` gains change `unblocked` (actor `pump` for automatic, `user` for `pros unblock`); `docs/spec/audit/schemas/event-v1.json` updated.
- Tests: `tests/test_v061.py`. Two 0.6.0 tests of the manual path now set `auto_unblock: false`, since the default changed.

## 0.6.0

Professionals run in `bypassPermissions` by default (task bypass-1126): professionals were stuck on denied `wc -l`, heredocs and a Write in their own home.

- Default mode `bypassPermissions` for every professional, marketplace or folder (`DEFAULTS.default_mode`). A stricter mode only when the user sets it: `pros summon --mode`, the entry's mode (`pros add <dir> --mode`, new `pros enable <name> --mode`; `--mode ''` clears it), or `default_mode` in config. In bypass the persona `tools:` narrowing to the safe list is skipped (Claude Code ignores allow rules there); it stays the path for stricter modes. As root, where Claude Code refuses bypass, an unchosen default falls back to `dontAsk` with a note.
- Deny rules are unchanged in every mode: credentials (`DEFAULT_DENY`), config and entry `deny_paths`, pros state files, sandbox `denyRead`.
- No first-run dialog: bypass settings files set `skipDangerousModePermissionPrompt: true` (settings reference: honoured in user, local, managed settings "and files passed with `--settings`").
- Unblock system: the pump reads each live professional's transcript and sends one note per new denied call (tool + exact command or path) to the summoner, and to the user when the summoner is a professional, with the rule that blocked it and the fix. New `pros unblock <name> [--allow RULE]` (user only) adds the rule to the entry's allow list, restarts the live session with its history (settings rewritten, open task resent once, marked possible duplicate) and tells the professional to retry. Rules or denials touching a protected path are refused with exit 4 (`protected`); `pros add --allow` refuses them too.
- Models: `pros add --model` and `pros enable --model` store a model on the entry (only `summon --model` existed, per run). New config `blocked_models` (default `["fable"]`): a matching model is refused (exit 4, `model_blocked`) unless the user stored exactly that model on the professional's entry.
- Marketplace entries' `allow` list is now used when building their settings (it was ignored).
- Fix: `pros add <dir> --refresh --allow R` (and `--deny`, `--mode`) did not update a registered folder's entry. They now do, with or without `--refresh`; only `--refresh` re-reads the files' hash, so a changed folder still needs review.
- `pros team --help` explains the DENIED column; `pros team` prints the unblock hint when a denial is counted. `pros show` prints the mode.
- Spec 4.5 "Permission model", R6, README, design notes and the core SKILL.md updated. Tests: `tests/test_v060.py`; `tests/fixtures/audit/schema.json` knows the new state keys. Tests that asserted the old `dontAsk` default now pin `default_mode: dontAsk` to keep covering the strict path.

## 0.5.4

Docs and version only; no code change. Task 311: one live session per professional.

- Decision: not adding `max_sessions` (N sessions per name). The registry, queue, `pros wait`, audit trace and the `max_live` cap are all keyed by one session per name, so N sessions is far more than a small change and needs its own security review (see `docs/design.md`). Default behaviour is unchanged.
- Documented the supported ways to batch: for parallel work name several professionals (register the same folder under other names) and send to each; for a serial batch where each item needs a clean context, `pros send|ask --fresh` per item (an idle session is replaced; a busy one is refused with exit 5, so wait for the answer, then send the next). README section "Batches and parallel work".
- Test: `tests/test_v054.py` keeps that README section and the design note in place.

## 0.5.3

Docs and version only; no code change.

- Three generic monitoring roles added to the marketplace (commit 82ffe8d): `access-researcher` (official, permitted ways to read a platform, with limits, terms and fallbacks), `source-scout` (finds and vets public sources for a topic, with trial questions), `editorial-investigator` (traces a claim or trend to its origin and gives a verdict with sources).
- Upgrade note: message pruning (0.5.2) is on by default with a 30-day retention (`msg_retention_days`; 0 keeps everything). See "Upgrading from 0.3.x" in the README.

## 0.5.2

Fixes from the delegation pilot.

- `pros send|ask --fresh`: the task runs on a new session. An idle session with nothing queued is replaced; a busy one is refused with exit 5 and left alone. Fixes coverage dropping as one session takes more repos (the fresh-per-task rule is now one flag).
- Message store pruning: `pros prune [--days N]` (user only) and the pump (at most hourly) delete every message of a task that finished (all answered or failed) more than `msg_retention_days` ago, default 30; 0 keeps everything. Open and unread messages are never touched; audit events keep their own retention.
- `pros sessions` counted 0 tasks for a live session (counts were written only when it ended); it now counts answered, failed and timed-out tasks live, and counts a task that was queued before the session started (wake on send) when it was delivered in that session.
- `pros doctor --link` refusals print their message and exit 2 (the arguments were swapped: it printed `pros: 2` and exited 1).
- The imports-dialog start failure for a project-scope summon names `--scope global` as the way out.
- Auto-reply (used when the professional's `pros reply` is refused) now appends the text of every file the session wrote with the Write tool in that turn (read from its transcript, capped at 24 KB), so a spec written to a file is no longer lost behind a one-line summary.
- Persona `exhaustive-researcher` gains Edit (it had Write only and could not fix its own slips). A session is told which tools it was granted and to say so when one is missing. `reliability-reviewer` stays read-only on purpose.
- Tests: `tests/test_v052.py`; `tests/fake_claude.py` gains `WRITE` and records user turns in its transcript.
- Checked and already fixed by 0.4.0/0.5.x: `pros wait` on a queued task blocks until the answer (test only; no code change).
- Not changed: one live session per professional name (design note in `docs/design.md`); Grep/Glob missing in some fresh sessions is a Claude Code side effect that `pros` cannot see from outside (the allow rules always contain both).

## 0.5.1

- Config switches `wake_on_send` and `failover` (both default true; set false in `$PRO_HOME/config.json`). `wake_on_send: false` makes `pros send` and `pros ask` refuse (exit 5) when the target is not running, as before 0.4.0. `failover: false` turns the 0.5.0 re-run off (same as `max_attempts: 1`).
- A failover re-run now tells the new session: "previous attempt failed: check what is already done before repeating side effects".
- README and this file: "Upgrading from 0.3.x".

## 0.5.0

- Failover: when the professional holding a task dies, or the task passes its deadline while the target is gone, stuck, in a dialog or at a usage limit, `pros` re-runs the task on a fresh session of the same professional (the broken one is stopped first), or on a fallback the sender named with `pros send|ask --fallback <name>`. With a fallback, a deadline miss re-runs even when the target is only busy; without one, a busy target keeps the timeout note and the late reply.
- At most `max_attempts` runs per task (config.json, default 2 including the first; 1 turns failover off and keeps the 0.4.0 behaviour). When no attempt is left the task fails with one final note; a later manual summon does not resend it.
- The re-run is a new message: same task id and sender, `attempt`, `retry_of`, `fo_via`; its header ends `via=<name> attempt=<n>`; with a fallback the chain ends in the fallback. It is stored and queued before the failed attempt is closed (store-first), and started by a separate `pros summon` with a clean environment, so the allowlist and the caps apply: a refused start keeps it queued and the note says why.
- The sender gets one note per failed attempt. The note is progress: it does not end `pros wait`/`ask`, which follow the re-run (also to a fallback). The first reply wins; a later reply from another attempt is stored, not delivered.
- `--fallback` is refused with exit 4 when the name is not allowlisted or is already in the chain, or when the sender has `may_summon: false`; with exit 2 when it names the target or the sender.
- `pros wait` returns the final note instead of `stuck: gone` when the pump wrote it in the same pass.
- Audit (additive, event schema stays v1, store stays v2): `msg_created` has optional `attempt`, `retry_of`, `via_pro` (pseudonymised in redacted exports); `msg_failed` has reasons `recipient_died` and `deadline_missed`; the derived tree puts a re-run in its first attempt's tree, and `pros audit trace` shows `failover: {attempt, of, via}` (query schema: optional field). Event data is stored as JSON and no derived column was added, so no store migration is needed (the store stays at version 2). An older `pros` importing these events would quarantine them (its allowlist predates the fields); upgrade before importing.

## 0.4.0

- Wake on message: `pros send` to an allowlisted professional that is not running starts it, as `ask` already did, instead of exit 5. The caps are checked first and still refuse with exit 4 before anything is stored. Otherwise the message is stored and queued before the start, so a start that fails keeps it queued (for the next start, or until its deadline sends the usual timeout note). `--no-wake` keeps the old refusal.
- Resend counter: after a restart each unanswered task is resent once (`resends` on the message, `max_resends` in config.json, default 1). A further restart, or a passed deadline, fails the task with one note to the sender instead of redelivering it again; before, a crash loop redelivered it on every start.
- `pros wait` and `ask` return the newest real reply to the latest ask of a task id: a late reply now wins over the deadline notice (exit 0 instead of 5), and a reused task id no longer returns an earlier ask's reply. The notice is returned only when no real reply exists.
- A wait ends with exit 5 (`stuck: <reason>`) when its target is stuck (busy with no activity for `stuck_min`), instead of waiting to the timeout; the audit `wait_end` outcome is `pending_target_stuck`.
- `pros audit status` before the first `pros audit import` prints one line ("no audit data yet; run: pros audit import") and exits 5, without a traceback.
- A failed start no longer fails the messages queued for that professional.
- Audit fixture `ask_delegation.json` updated for the late-reply wait (it now exits 0 and reads the reply; the inbox is empty). Only the records this change affects were taken from a fresh `tests/audit_fixtures.py` run, because a full rerun shifts timings that the golden cards and contract fixtures are pinned to; `schema.json` is unchanged (a full rerun yields the same schema).

## 0.3.1

- README section "Audit data on your machine": what the default metadata capture records, where it is stored, file modes, retention, and how to turn it off, export and purge.
- A one-time notice on stderr the first time capture writes in a given `$PRO_HOME` (marker `audit/notice-shown`). It is printed only for the operator's own terminal calls, never inside a professional session or hook, and never on stdout.
- Default retention for audit events is now 90 days (was 400). Still configurable; nothing is deleted on a timer.

## 0.3.0

- Audit release (step G): `tests/test_audit_release.py` runs the release acceptance scenario through the real `pros` process (delegation, pending wait, late reply, operator partial verdict entered on the dashboard, resumed transcript, CLI and dashboard JSON byte-equal, 140/80/220/30 tokens, reimport after restart, redacted export without planted strings); `tests/test_audit_release_supplementary.py` adds crash between capture and import, fork duplicates, missing ids, overlapping tasks, denied access, retention, failed migration, disk pressure, and the documented backup and restore. Operations guide: `docs/audit-operations.md` (enable, inspect, disable, back up, restore, purge, same-user limitation).
- `pros audit import` on a full disk or an unwritable or newer store exits 5 with one line instead of a traceback; committed batches stay and unread spool files are kept.
- Runtime message files and session state under `$PRO_HOME/run/` are written 0600 in 0700 directories (they hold full task bodies); `run/log/events.log` is created 0600.
- Audit dashboard and management (step F1): `pros audit serve [--manage]` serves a static loopback dashboard (overview, professional drill-down, trace with delegation tree, waits, timeline and spend, quality and coverage) with the same JSON as the CLI; management (capture mode, retention, verdict entry, saved reports, export preview, purge) needs `--manage` and the owner token and is recorded as audit events.
- Saved reports and analysis (steps F2, F3): `pros audit report save|run|list|show|export|delete` (versioned definitions, reproducible local snapshots, redacted CSV and self-contained HTML), `pros audit compare --by revision`, `pros audit analyze` (task-class rubrics, benchmark datasets, stratified summaries, optional GEE when statsmodels is installed). The dashboard's saved reports use the same definitions as the CLI; purging the reports class also removes old snapshots.
- Audit capture (step D1): `pros` appends allowlisted events (messages, deliveries, waits, spawns, stops, failures with time, registry changes) to a private spool under `$PRO_HOME/audit/`; a single importer loads them idempotently into a private SQLite store. Capture never blocks or breaks a command; `capture_mode: off` in config.json or `PRO_AUDIT=off` turns it off. Registry entries now carry a stable `pro_id`.
- Audit usage and backfill (step D2): `pros audit import` reads the transcripts of known sessions (deduplicated by message id + request id, fork and resume copies counted once, verified joins only from delivery headers), rebuilds the derived tables, and can backfill the surviving history once. Store schema v2 (additive): `pro_name`, `source_meta`, `header_seen`, `exchange_conflict`, `session_residual` view.
- Audit queries (step D3): `pros audit status|summary|trace|explain|serve` with `--json`, snapshot ids and a coverage block on every answer; a loopback HTTP adapter with an owner token.
- Audit verdicts and export (step D4): `pros audit verdict` records an owner-only evaluation (criteria, opaque evidence refs, rubric versions, supersession; status must agree with the criteria; the effective verdict honours the report cutoff). `pros audit export` previews, then writes a redacted export (JSONL, CSV or self-contained HTML) with per-export pseudonyms that keep joins and a manifest; `--raw` is a separate, typed-confirmation mode.
- Audit integration (step E): one `pros audit` parser for reads, import, verdicts and export (owner only); the importer projects `audit_evaluation` events into evaluations in its own transaction; export coverage reads `source_meta` and its token sums match the trace; an end-to-end test drives spool, import, trace, verdict, reimport and redacted export through the real store.
- Five messaging professionals: `whatsapp-engineer`, `telegram-engineer`, `linkedin-messaging-engineer`, `instagram-messaging-engineer`, `facebook-messenger-engineer` (official versus unofficial routes, limits, ban risk, sessions, consent gates).
- Summoning a folder professional prints a warning when another live Claude session already runs in that folder.
- A session id held by two live processes (a double resume) is treated as live elsewhere: `pros` forks instead of resuming, and `pros doctor` reports it. `claude agents --json` rows are de-duplicated by pid.
- A folder's content hash now also covers files pulled in by `@` imports in CLAUDE.md/AGENTS.md that lie outside the folder (depth 3, 256 KB each, 20 files). Folders with such imports show `changed` once after upgrading; re-add with `--refresh`.

## 0.2.0

- Allowlist: only professionals you added (`pros add`, `pros enable`) can be summoned or messaged; the registry is checksummed and a change made outside `pros` blocks everything until you review it (`pros doctor --repair`).
- Folder professionals: `pros add <dir>` turns any folder with a `CLAUDE.md` into a professional. Content is hashed; a changed folder must be re-added with `--refresh`; hooks and MCP servers need `--trust-code`.
- Sessions: a professional resumes its last session, keeps a history (`pros sessions`), and can be pinned with `pros keep`.
- `pros ask` starts an allowlisted professional that is not running instead of failing with "summon it first".
- `pros ask --task ID`: asking again with the same id and the same text returns the stored answer and sends nothing new.
- The "allow external imports" dialog that appears for a CLAUDE.md with `@` imports outside the folder is answered only for folders you registered (unchanged, and without hooks or MCP unless `--trust-code`). Anywhere else the summon stops and tells you to run `pros attach`.
- Public spec sheet in `docs/spec/`.

## 0.1.0

- First release: `pros` command, core skill, ten professionals, tmux message bus.
