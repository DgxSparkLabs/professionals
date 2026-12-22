"""Tokens per task (`pros audit-trail`): what one agent spent on one task, from the moment the task reached it to its reply.

Input: task windows (task, start, end, open) of one agent, that agent's sessions (id, started, ended, harness) and a function that
finds the transcript files of a session. Output: per task a block with input, cache_write, cache_read, output and total.
Rules: one assistant message counts once (key message.id + requestId, first wins, also across files: a resumed session copies old
history); a message belongs to the task windows that contain its time; if two windows contain it the tokens go to `shared`, not to
either task, so nothing is counted twice and the output says the split is not possible; a task still open is counted so far;
a missing transcript or a harness other than Claude is "not known" (known false, numbers null), never 0.
Reading: a transcript is time ordered, so the file is searched by bytes for the first line of the window and read forward to its end;
the whole file is never read. Nothing is written anywhere (no cache). Only counts and ids are used, never text."""
import bisect
import json
import os

from . import usage as U

KINDS = ("input", "cache_write", "cache_read", "output")
BACK = 262144  # bytes read before the found position: lines of a session are nearly, not exactly, in time order
SLACK = 120.0  # seconds past a window end before the forward read stops


def _ts_of(line):
    try:
        r = json.loads(line)
    except ValueError:
        return None
    return U.parse_ts(r.get("timestamp")) if isinstance(r, dict) else None


def seek_start(f, size, t0):
    """Byte offset from which to read so every line stamped >= t0 is ahead (bisect over the file; a few KB of reads)."""
    lo, hi = 0, size
    while hi - lo > BACK:
        mid = (lo + hi) // 2
        f.seek(mid)
        f.readline()  # the rest of a cut line
        ts, pos = None, f.tell()
        for _ in range(40):
            ln = f.readline()
            if not ln:
                break
            ts = _ts_of(ln)
            if ts is not None:
                break
        if ts is None or ts >= t0:
            hi = mid
        else:
            lo = pos
    return max(0, lo - BACK)


def read_window(path, t0, t1, seen):
    """-> [(time, kinds dict)] of the assistant messages stamped in [t0, t1], keys not in `seen` (updated)."""
    out = []
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(seek_start(f, size, t0))
        for ln in f:
            if b'"usage"' not in ln:
                ts = None
                if b'"timestamp"' in ln[-400:]:
                    ts = _ts_of(ln)
                if ts is not None and ts > t1 + SLACK:
                    break
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if not isinstance(r, dict):
                continue
            ts = U.parse_ts(r.get("timestamp"))
            if ts is not None and ts > t1 + SLACK:
                break
            m = r.get("message") if r.get("type") == "assistant" else None
            if ts is None or not isinstance(m, dict) or not isinstance(m.get("usage"), dict) or not (t0 <= ts <= t1):
                continue
            key = "%s:%s" % (m.get("id"), r.get("requestId")) if m.get("id") and r.get("requestId") else "%s:%s" % (os.path.basename(path), r.get("uuid") or ts)
            if key in seen:
                continue
            seen.add(key)
            i, o, w5, w1, _un, rd = U.split_usage(m["usage"])
            out.append((ts, {"input": i, "cache_write": w5 + w1, "cache_read": rd, "output": o}))
    return out


def segments(specs):
    """Split the time line at every window edge: [(from, to, [task ids])]. A window is closed at both ends."""
    pts = sorted({s["start"] for s in specs} | {s["end"] for s in specs})
    segs = []
    for a, b in zip(pts, pts[1:]):
        segs.append((a, b, [s["task"] for s in specs if s["start"] <= a and s["end"] >= b]))
    return segs


def owners_at(segs, pts, t):
    """The task ids whose window holds time t (a time on an edge belongs to the later segment, the last edge to the last)."""
    i = bisect.bisect_right(pts, t) - 1
    if i >= len(segs):
        i = len(segs) - 1
    return segs[i][2] if 0 <= i < len(segs) and segs[i][0] <= t <= segs[i][1] else []


def zero():
    return {k: 0 for k in KINDS}


def total(d):
    return sum(d[k] for k in KINDS)


def compute(specs, sessions, files_for):
    """specs: [{task, start, end, open}]; sessions: [{id, started, ended, harness}]; files_for(sid) -> [paths].
    -> {task: block}. Block: known, open, input, cache_write, cache_read, output, total, partial, shared (None or {with, tokens, output}), reason."""
    res, own, shared = {}, {}, {}
    rel = {}
    for s in specs:
        rel[s["task"]] = [x for x in sessions if (x.get("started") or 0) <= s["end"] and (x.get("ended") is None or x["ended"] >= s["start"])]
        own[s["task"]], shared[s["task"]] = zero(), {"with": set(), "tok": zero()}
    seen, files_found, unread = set(), {}, {}
    for sid_x in {x["id"] for r in rel.values() for x in r}:
        files_found[sid_x] = list(files_for(sid_x) or [])
    for sess in sessions:
        sid = sess["id"]
        if sess.get("harness", "claude") != "claude" or not files_found.get(sid):
            continue
        sp = [s for s in specs if sess in rel[s["task"]]]
        if not sp:
            continue
        segs = segments(sp)
        pts = [g[0] for g in segs]
        t0, t1 = min(s["start"] for s in sp), max(s["end"] for s in sp)
        for path in files_found[sid]:
            try:
                msgs = read_window(path, t0, t1, seen)
            except OSError:
                unread[sid] = True
                continue
            for ts, k in msgs:
                ids = owners_at(segs, pts, ts)
                if len(ids) == 1:
                    for kk in KINDS:
                        own[ids[0]][kk] += k[kk]
                elif ids:
                    for i in ids:
                        shared[i]["with"].update(x for x in ids if x != i)
                        for kk in KINDS:
                            shared[i]["tok"][kk] += k[kk]
    for s in specs:
        t, r = s["task"], rel[s["task"]]
        usable = [x for x in r if x.get("harness", "claude") == "claude"]
        ok = [x for x in usable if files_found.get(x["id"]) and not unread.get(x["id"])]
        why = ""
        if not r:
            why = "no session of this agent covers the task"
        elif not usable:
            why = "harness %s: no token data" % (r[0].get("harness") or "unknown")
        elif not ok:
            why = "transcript not found"
        b = {"known": not why, "open": bool(s.get("open")), "partial": bool(ok) and (len(ok) < len(r)), "reason": why, "shared": None}
        for kk in KINDS:
            b[kk] = None if why else own[t][kk]
        b["total"] = None if why else total(own[t])
        if not why and shared[t]["with"]:
            b["shared"] = {"with": sorted(shared[t]["with"]), "output": shared[t]["tok"]["output"], "total": total(shared[t]["tok"])}
        res[t] = b
    return res
