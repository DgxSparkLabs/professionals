# Stuck waits: what covers each case

Map of `plugins/professionals/bin/pros` before this change (0.9.4 plus Unreleased), and the gaps this branch fills.

| Case | Already covered by | Gap |
|---|---|---|
| A wait with no end | `pros ask --wait` and `pros wait --timeout` are cut to `max_ask_wait_s` (100 s); every task message has a deadline of `deliver_deadline_s` (600 s), shortened to the parent's deadline minus 20 s | The task deadline cannot be set per send |
| Target gone during a wait | `wait_for_inner` returns exit 5 when the target has no live session; the pump fails over injected tasks of a dead session (`try_failover` / `fail_last_attempt`) or sends "died while handling" | Queued (not yet delivered) tasks of a dead session stay queued with no note until their deadline, then a "timeout" note |
| Target out of context (`ctxfull`) | `classify_pane` sees Claude Code's own notice; the pump compacts the session once (`ctx_tick`) and tells it to go on; `describe_target` names the cause; the wait ends (exit 5) only when pros gave up or `ctx_rescue` is false | The deadline failover does not re-run a `ctxfull` target (it is not in `BROKEN`) |
| Target stuck, limit, dialog | `live_state` gives `stuck` after `stuck_min` without activity; the wait ends (exit 5) on stuck or limit, and after 20 s of a dialog; the pump tells the summoner once; at the deadline `deadline_failover` re-runs on a broken target | None |
| Target busy at the deadline | `extend_deadline` moves it while the turn is active or a started command runs (up to `deadline_extend_max_s`), with one note; otherwise a "timeout" note | The extension note ended a waiting `ask`/`wait` with exit 5, as if the task had failed |
| Long queue ("queue full") | Nothing limits a queue; a queued task waits for delivery and does not expire at its deadline (the deadline starts at delivery; the sender gets one "not delivered yet" note when the first deadline passes), but one queued longer than `queue_max_age_s` (default six hours) is dropped; `deadline_failover` re-runs a queued task only with `--fallback` | No limit, and the caller is not told how many tasks are ahead |
| Session restart | `resend_unanswered` resends an injected task once after a (re)start (`max_resends`), else a "not resent" note; `restart_unblocked` keeps the queue; `stop_session` fails queued tasks with "was stopped; not delivered" | Tasks queued under a session name that the new session does not use (a planned `pro-NAME` queue, a project-scoped restart) are never delivered: no note until the deadline |
| Pi turn ends with `stopReason: error` | Bridge `turn_failed` (card 1747) marks the task so the next answer is not blocked | The caller waits until the deadline (600 s) for a "timeout" note; the error text is lost; `--fallback` is not used |
| `--fallback` | Used on death, stuck stop, and the deadline | Not used on a Pi turn error, a queue limit, or a queued task of a dead session |
| Final state for the caller | Exit codes 0 / 3 / 5 and a note text | No single line that says done / failed / timeout / dropped with a reason |

## Added on this branch

- `--deadline SECONDS` on `pros send` and `pros ask` (default: `deliver_deadline_s`).
- Pi turn error: the task fails at once. The waiting caller gets a note "failed: ... <error text>". With `--fallback`, the task is re-run there instead.
- Dead session: its queued tasks are re-run (failover, which uses `--fallback`) or failed with a "dropped: <reason>" note to each sender.
- Restart: a new session takes over queued tasks for its name from queues that no live session reads. The deadline starts at delivery, so a task is not dropped for its deadline here; one older than `queue_max_age_s` is dropped with a "dropped" note.
- `queue_max_age_s` (config, default 21600 = six hours, 0 = no limit): a task still queued that long after it was created fails with "queued too long, never delivered" and a "dropped" note, so an old order never lands in an unrelated session. A `--fallback` task is re-run there first.
- `max_queue` (config, default 0 = no limit): a task to a target with that many queued tasks goes to `--fallback`, or is refused (exit 5, "dropped: queue full").
- Every note that ends a task carries `outcome` (failed / timeout / dropped); its text is the reason. A deadline-extension note no longer ends a wait. `pros ask` and `pros wait` print one stderr line: `final: done|failed|timeout|dropped|open (reason)` (`open`: the wait ended while the task lives on). Denial and "died, summon to resend" notes are progress, not final; a task's own `--deadline` also sets its auto-reply window.
- `describe_target` shows the queue position and a restart resend.
