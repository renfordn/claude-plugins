#!/usr/bin/env python3
"""Turn tasks.md into safe parallel waves. Stdlib only.

  parallel_plan.py check <tasks.md>
  parallel_plan.py waves <tasks.md> [--width N] [--isolate-high-risk] [--json|--table] [--write]
  parallel_plan.py analyze <tasks.md> [--width N] [--isolate-high-risk] [--json]
  parallel_plan.py brief <tasks.md> --base SHA (--slice N | --wave N) --out-dir DIR
                         [--summaries FILE.json] [--red-test N=PATH ...]
  parallel_plan.py verify-branch <base> <branch> --owned f1 f2 ... [--repo DIR]
  parallel_plan.py merge-wave <tasks.md> <pre_wave_sha> --branch N=BRANCH ... [--repo DIR]
"""
import argparse
import json
import posixpath
import re
import subprocess
import sys

try:  # single source of truth: ../hooks/markers.py
    import importlib.util
    import os
    _spec = importlib.util.spec_from_file_location(
        "_markers", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "markers.py"))
    _m = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_m)
    ID = _m.ID
except Exception:  # fallback literal; keep in sync with hooks/markers.py ID
    ID = r"\d+[A-Za-z0-9]*"
SLICE_RE = re.compile(r"^## Slice (" + ID + r"):\s*(.*?)\s*$")
SLICE_ANY_RE = re.compile(r"^##\s+Slice\b", re.IGNORECASE)
FIELD_RE = re.compile(r"^\*\*([A-Za-z ]+):\*\*\s*(.*?)\s*$")
BULLET_RE = re.compile(r"^\s*[-*]\s+(.*?)\s*$")
LIST_FIELDS = {"files": "files", "test files": "test_files", "shared files": "shared_files"}


def _key(n):
    m = re.match(r"(\d+)(.*)", str(n))
    return (int(m.group(1)), m.group(2))


def _num(raw):
    return int(raw) if raw.isdigit() else raw


def _norm_path(p):
    """Canonical repo-relative path; directories keep a trailing '/'."""
    p = p.strip().strip("`").strip()
    p = re.sub(r"\s*\([^)]*\)\s*$", "", p).strip().strip("`").strip()
    if not p:
        return ""
    is_dir = p.endswith("/")
    p = posixpath.normpath(p)
    if p == ".":
        return ""
    return p + "/" if is_dir else p


def _expand_braces(s):
    m = re.search(r"\{([^{}]*)\}", s)
    if not m:
        return [s]
    out = []
    for alt in m.group(1).split(","):
        out.extend(_expand_braces(s[:m.start()] + alt.strip() + s[m.end():]))
    return out


def _split_list(value):
    parts, depth, cur = [], 0, ""
    for ch in value:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    out = []
    for part in parts:
        part = part.strip()
        if not part or part.startswith("(") or part.lower() == "none":
            continue
        for item in _expand_braces(part):
            n = _norm_path(item)
            if n:
                out.append(n)
    return out


def _parse_deps(val, cur):
    val = re.sub(r"\([^)]*\)", "", val)
    for m in re.finditer(r"(" + ID + r")(?:\s*[-\u2013]\s*(" + ID + r"))?", val):
        a, b = m.group(1), m.group(2)
        if b is None:
            cur["depends_on"].append(_num(a))
        elif a.isdigit() and b.isdigit() and int(a) <= int(b):
            cur["depends_on"].extend(range(int(a), int(b) + 1))
        else:
            cur["errors"].append(f"unparseable Depends On range {a}-{b}")


def parse(text):
    slices = []
    cur = None
    in_header = False
    list_field = None
    for line in text.splitlines():
        m = SLICE_RE.match(line)
        if m or SLICE_ANY_RE.match(line):
            cur = {"number": _num(m.group(1)) if m else None,
                   "title": m.group(2) if m else line.strip(),
                   "kind": "feature", "risk_tier": "standard", "depends_on": [],
                   "files": [], "test_files": [], "shared_files": [], "wave": None,
                   "model_tier": None, "_lines": [line],
                   "errors": [] if m else [f"unparseable slice heading: {line.strip()!r}"]}
            slices.append(cur)
            in_header, list_field = True, None
            continue
        if cur is not None:
            cur["_lines"].append(line)
        if cur is None or not in_header:
            continue
        if line.startswith("#"):
            in_header = False
            continue
        f = FIELD_RE.match(line)
        if not f:
            b = BULLET_RE.match(line)
            if b and list_field:
                cur[list_field].extend(_split_list(b.group(1)))
            elif line.strip():
                list_field = None
            continue
        name, val = f.group(1).strip().lower(), f.group(2)
        list_field = LIST_FIELDS.get(name)
        if name == "kind":
            cur["kind"] = val.strip().lower() or "feature"
        elif name == "model tier":
            cur["model_tier"] = val.strip().lower() or None
        elif name == "risk tier":
            cur["risk_tier"] = val.strip().lower()
        elif name == "depends on":
            _parse_deps(val, cur)
        elif list_field:
            cur[list_field].extend(_split_list(val))
        elif name == "wave":
            nums = re.findall(r"\d+", val)
            cur["wave"] = int(nums[0]) if nums else None
    for s in slices:
        s["body"] = "\n".join(s.pop("_lines")).strip()
    return slices


def _owned(s):
    return set(s["files"]) | set(s["test_files"])


def _touched(s):
    return _owned(s) | set(s["shared_files"])


def _editable(s):
    """Files a worker may edit: owned Files + Test Files; a contract slice also its Shared Files."""
    return _owned(s) | (set(s["shared_files"]) if s["kind"] == "contract" else set())


def _blocked_closure(by, done=()):
    """(blocked, skipped): slices carrying **Blocked:** and everything that depends on them."""
    done = set(done)
    blocked = sorted((n for n in by if n not in done
                      and re.search(r"^\*\*Blocked:\*\*", by[n].get("body", ""), re.M)), key=_key)
    out = set(blocked)
    grew = True
    while grew:
        grew = False
        for n in by:
            if n not in done and n not in out and any(d in out for d in by[n]["depends_on"]):
                out.add(n)
                grew = True
    return blocked, sorted(out - set(blocked), key=_key)


def _pconflict(a, b):
    if a == b:
        return True
    return (a.endswith("/") and b.startswith(a)) or (b.endswith("/") and a.startswith(b))


def _sets_conflict(xs, ys):
    return any(_pconflict(x, y) for x in xs for y in ys)


def _index(slices):
    by = {}
    for s in slices:
        if s["number"] in by:
            raise ValueError(f"duplicate slice number {s['number']}")
        by[s["number"]] = s
    return by


def _ancestors(by):
    memo = {}

    def anc(n):
        if n in memo:
            return memo[n]
        memo[n] = set()  # guards recursion; cycles are rejected before use
        out = set()
        for d in by[n]["depends_on"]:
            if d in by:
                out.add(d)
                out |= anc(d)
        memo[n] = out
        return out

    return {n: anc(n) for n in by}


def _find_cycle(by):
    state = {}

    def visit(n, path):
        state[n] = 1
        for d in by[n]["depends_on"]:
            if d not in by:
                continue
            if state.get(d) == 1:
                return path + [n, d]
            if d not in state:
                r = visit(d, path + [n])
                if r:
                    return r
        state[n] = 2
        return None

    for n in sorted(by, key=_key):
        if n not in state:
            r = visit(n, [])
            if r:
                return r
    return None


def check(slices):
    errors = []
    good = []
    for s in slices:
        for e in s.get("errors", []):
            errors.append(f"Slice {s['number']}: {e}" if s["number"] is not None else e)
        if s["number"] is not None:
            good.append(s)
    seen = set()
    for s in good:
        if s["number"] in seen:
            errors.append(f"duplicate slice number {s['number']}")
        seen.add(s["number"])
    if errors:
        return errors
    by = _index(good)
    for s in good:
        n = s["number"]
        for d in s["depends_on"]:
            if d == n:
                errors.append(f"Slice {n}: depends on itself")
            elif d not in by:
                errors.append(f"Slice {n}: unknown dependency Slice {d}")
        if s["kind"] not in ("contract", "validation") and not s["files"]:
            errors.append(f"Slice {n}: no Files listed (non-contract slice must own files)")
    cyc = _find_cycle(by)
    if cyc:
        errors.append("dependency cycle: " + " -> ".join(f"Slice {n}" for n in cyc))
        return errors
    anc = _ancestors(by)
    nums = sorted(by, key=_key)
    for i, a in enumerate(nums):
        for b in nums[i + 1:]:
            if a in anc[b] or b in anc[a]:
                continue
            for x in sorted(_owned(by[a])):
                if any(_pconflict(x, y) for y in _owned(by[b])):
                    errors.append(f"undeclared overlap: {x} owned by Slice {a} and Slice {b} "
                                  "(not ordered by depends_on)")
    contract_paths = {f for s in good if s["kind"] == "contract" for f in _touched(s)}
    for f in sorted({f for s in good for f in s["shared_files"]}):
        who = sorted((s["number"] for s in good if _sets_conflict({f}, _touched(s))), key=_key)
        if len(who) >= 2 and not _sets_conflict({f}, contract_paths):
            errors.append(f"shared file {f} touched by Slices "
                          f"{', '.join(map(str, who))} with no contract slice declaring it")
    return errors


def _conflict(a, b):
    return (_sets_conflict(_owned(a), _owned(b))
            or _sets_conflict(set(a["shared_files"]), _touched(b))
            or _sets_conflict(set(b["shared_files"]), _touched(a)))


def _alone(s, isolate_high_risk=False):
    return s["kind"] in ("contract", "validation") or (isolate_high_risk and s["risk_tier"] == "high-risk")


def _conflict_paths(a, b):
    """Paths on which slices a and b collide (empty when they can share a wave)."""
    pairs = [(_owned(a), _owned(b)), (set(a["shared_files"]), _touched(b)), (set(b["shared_files"]), _touched(a))]
    return sorted({x for xs, ys in pairs for x in xs if any(_pconflict(x, y) for y in ys)})


def _heights(by):
    """Longest dependency chain (in slices) starting at each slice and running to a sink."""
    dependents = {n: [] for n in by}
    for n, s in by.items():
        for d in s["depends_on"]:
            dependents[d].append(n)
    memo = {}

    def h(n):
        if n not in memo:
            memo[n] = 1 + max((h(m) for m in dependents[n]), default=0)
        return memo[n]

    return {n: h(n) for n in by}, dependents


def _schedule(slices, width=4, isolate_high_risk=False, validate=True):
    """Return (waves, held). Ready slices are taken longest-chain-first so a width cap or a
    conflict delays the slices with the most work behind them last, not first."""
    if width < 1:
        raise ValueError("width must be >= 1")
    errs = check(slices) if validate else []
    if errs:
        raise ValueError("; ".join(errs))
    by = _index(slices)
    height, _ = _heights(by)
    done = set()
    remaining = sorted(by, key=_key)
    out, held = [], []
    while remaining:
        ready = sorted((n for n in remaining if all(d in done for d in by[n]["depends_on"])),
                       key=lambda n: (-height[n], _key(n)))
        wave = []
        for n in ready:
            s = by[n]
            idx = len(out)
            if len(wave) >= width:
                held.append({"slice": n, "wave": idx, "reason": "width"})
                continue
            if _alone(s, isolate_high_risk):
                if not wave:
                    wave.append(n)
                else:
                    held.append({"slice": n, "wave": idx, "reason": "alone"})
                continue
            if any(_alone(by[m], isolate_high_risk) for m in wave):
                held.append({"slice": n, "wave": idx, "reason": "alone",
                             "with": [m for m in wave if _alone(by[m], isolate_high_risk)]})
                continue
            clash = [m for m in wave if _conflict(s, by[m])]
            if clash:
                paths = sorted({x for m in clash for x in _conflict_paths(s, by[m])})
                held.append({"slice": n, "wave": idx, "reason": "conflict",
                             "with": sorted(clash, key=_key), "paths": paths})
                continue
            wave.append(n)
        wave.sort(key=_key)
        out.append(wave)
        done.update(wave)
        remaining = [n for n in remaining if n not in done]
    return out, held


def waves(slices, width=4, isolate_high_risk=False):
    return _schedule(slices, width, isolate_high_risk)[0]


def analyze(slices, width=4, isolate_high_risk=False, validate=True):
    """Why a plan is as wide (or narrow) as it is: the critical path, and each slice held back."""
    wv, held = _schedule(slices, width, isolate_high_risk, validate)
    by = _index(slices)
    height, dependents = _heights(by)
    path = []
    n = min((m for m in by if height[m] == max(height.values())), key=_key) if by else None
    while n is not None:
        path.append(n)
        nxt = [m for m in dependents[n] if height[m] == height[n] - 1]
        n = min(nxt, key=_key) if nxt else None
    conflict_paths = {}
    for h in held:
        for x in h.get("paths", []):
            conflict_paths[x] = conflict_paths.get(x, 0) + 1
    return {"slice_count": len(by), "wave_count": len(wv), "width": width,
            "max_width": max((len(w) for w in wv), default=0),
            "average_width": round(len(by) / len(wv), 2) if wv else 0.0,
            "critical_path": path, "critical_length": len(path),
            "slack_waves": len(wv) - len(path), "held": held, "conflict_paths": conflict_paths}


def replan(slices, done, width=4, isolate_high_risk=False):
    """Re-schedule what is left once `done` slices are merged. Done slices drop out of the
    dependency and file-conflict graph; a slice marked **Blocked:** and everything behind it is
    set aside; the remainder is levelled again and compared with its stamped Wave."""
    errs = check(slices)
    if errs:
        raise ValueError("; ".join(errs))
    by = _index(slices)
    done = sorted(set(done), key=_key)
    for n in done:
        if n not in by:
            raise ValueError(f"unknown slice {n}")
        if re.search(r"^\*\*Blocked:\*\*", by[n].get("body", ""), re.M):
            raise ValueError(f"Slice {n} is done but still marked **Blocked:**; remove the marker")
        late = [d for d in by[n]["depends_on"] if d not in done]
        if late:
            raise ValueError(f"Slice {n} cannot be done before its dependencies: "
                             + ", ".join(f"Slice {d}" for d in late))
    blocked, skipped = _blocked_closure(by, done)
    out = set(blocked) | set(skipped)
    live = set(by) - set(done) - out
    rest = [dict(by[n], depends_on=[d for d in by[n]["depends_on"] if d in live])
            for n in sorted(live, key=_key)]
    stamps = [by[n]["wave"] for n in done if by[n]["wave"] is not None]
    nxt = max(stamps) + 1 if stamps else 0
    wv, held = _schedule(rest, width, isolate_high_risk, validate=False) if rest else ([], [])
    changes = []
    for i, w in enumerate(wv):
        for n in w:
            was = by[n]["wave"]
            if was is not None and was != nxt + i:
                changes.append({"slice": n, "was": was, "now": nxt + i})
    return {"done": done, "blocked": blocked, "skipped": skipped, "next_wave": nxt,
            "waves": wv, "ready": wv[0] if wv else [], "changes": sorted(changes, key=lambda c: _key(c["slice"])),
            "analysis": analyze(rest, width, isolate_high_risk, validate=False) if rest else None}


def verify_branch(base, branch, owned, repo="."):
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{branch}"],
                       cwd=repo, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git diff failed")
    allowed = {n for n in (_norm_path(o) for o in owned) if n}
    changed = [f for f in r.stdout.split("\0") if f]
    return [f for f in changed if not _sets_conflict({_norm_path(f)}, allowed)]


def _model(s):
    tier = s.get("model_tier") or "sonnet"
    return "sonnet" if tier == "haiku" and s["risk_tier"] == "high-risk" else tier


def brief_text(s, base, summaries=None, red_test=None):
    """The worker's complete Slice Spec for slice s: parallel rules, then the slice as tasks.md states it."""
    n, title = s["number"], s["title"]
    owned = sorted(_editable(s))
    lines = [f"# Worker brief: Slice {n}: {title}", "",
             f"You are the agent-TDD worker for Slice {n} in an isolated worktree. This file is your complete "
             "Slice Spec. Follow agent-TDD's Red-Green-Refactor workflow and slice discipline.", "",
             "## Parallel rules", "",
             "- Owned files (edit only these): " + ", ".join(owned or ["none"]),
             "- Do not edit README, CHANGELOG, INTEROP, agent files, or any other file. Do not commit.",
             f"- Base commit: {base}. First run `git merge-base --is-ancestor {base} HEAD`; if it fails, stop "
             "and report.",
             f'- TDD evidence: `python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/tdd_check.py" red|green --slice '
             f'"Slice {n}: {title}" --slice-id {n} --base {base} -- <test command>`',
             f"- Stop at green_pause with changes uncommitted. Your report must include `<!--SLICE-ID: {n}-->` "
             "and the lines BASE, WORKTREE, BRANCH."]
    if red_test:
        lines += ["", "## Red test", "",
                  f"A test-author already wrote this slice's Red test: {red_test}. Use it; do not write your "
                  "own Red test for this behavior."]
    hits = {k: v for k, v in sorted((summaries or {}).items())
            if any(_pconflict(_norm_path(k), t) for t in _touched(s))}
    if hits:
        lines += ["", "## File summaries (this slice's files only)", ""]
        lines += [f"- {k}: {v}" for k, v in hits.items()]
    lines += ["", "## Slice (from tasks.md)", "", s["body"], ""]
    return "\n".join(lines)


def merge_wave(slices, base, branches, repo="."):
    """Verify each branch against the slice's owned files, then merge --no-ff in slice order.
    A branch touching other files, or one that conflicts, is left unmerged and listed for re-queue."""
    by = _index([s for s in slices if s["number"] is not None])
    unknown = [n for n in branches if n not in by]
    if unknown:
        raise ValueError("unknown slice " + ", ".join(str(n) for n in unknown))

    def git(*a):
        return subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True)

    head = git("rev-parse", "HEAD")
    if head.returncode != 0 or head.stdout.strip() != git("rev-parse", base).stdout.strip():
        raise RuntimeError(f"HEAD is not the pre-wave sha {base}; merge-wave must start from it")
    if git("status", "--porcelain").stdout.strip():
        raise RuntimeError("working tree is not clean")
    refs = {}
    for n, branch in branches.items():
        local = f"refs/heads/{branch}"
        refs[n] = local if git("rev-parse", "--verify", "--quiet", local).returncode == 0 else branch
        if git("rev-parse", "--verify", "--quiet", f"{refs[n]}^{{commit}}").returncode != 0:
            raise RuntimeError(f"Slice {n}: branch {branch!r} does not exist; nothing was merged")
    merged, requeue = [], []
    for n in sorted(branches, key=_key):
        s, branch, ref = by[n], branches[n], refs[n]
        if git("rev-list", "--count", f"{base}..{ref}").stdout.strip() == "0":
            requeue.append({"slice": n, "branch": branch, "reason": "empty", "files": []})
            continue
        bad = verify_branch(base, ref, sorted(_editable(s)), repo)
        if bad:
            requeue.append({"slice": n, "branch": branch, "reason": "outside-owned", "files": sorted(bad)})
            continue
        m = git("merge", "--no-ff", "-m", f"Merge slice {n}: {s['title']}", ref)
        if m.returncode != 0:
            git("merge", "--abort")
            requeue.append({"slice": n, "branch": branch, "reason": "conflict", "files": []})
            continue
        merged.append({"slice": n, "branch": branch, "merge_sha": git("rev-parse", "HEAD").stdout.strip()})
    return {"merged": merged, "requeue": requeue}


def stamp(text, wave_of):
    lines = text.splitlines()
    out = []
    i = 0
    n = len(lines)
    while i < n:
        m = SLICE_RE.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        num = _num(m.group(1))
        j = i + 1
        while j < n and not lines[j].startswith("#"):
            j += 1
        block = [l for l in lines[i:j] if not re.match(r"^\*\*Wave:\*\*", l)]
        last, in_list = 0, False
        for k, l in enumerate(block[1:], 1):
            f = FIELD_RE.match(l)
            if f:
                last = k
                in_list = f.group(1).strip().lower() in LIST_FIELDS
            elif in_list and BULLET_RE.match(l):
                last = k
            elif l.strip():
                in_list = False
        if num in wave_of:
            block.insert(last + 1, f"**Wave:** {wave_of[num]}")
        out.extend(block)
        i = j
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _format_replan(r):
    lines = [f"done: {', '.join(map(str, r['done'])) or 'none'}  remaining waves: {len(r['waves'])}  "
             f"first wave number: {r['next_wave']}"]
    lines.append("ready now: " + (", ".join(map(str, r["ready"])) or "nothing"))
    for i, w in enumerate(r["waves"]):
        lines.append(f"  wave {r['next_wave'] + i}: " + ", ".join(map(str, w)))
    if r["blocked"]:
        lines.append("blocked: " + ", ".join(map(str, r["blocked"])))
    if r["skipped"]:
        lines.append("skipped (depend on blocked): " + ", ".join(map(str, r["skipped"])))
    for c in r["changes"]:
        lines.append(f"  Slice {c['slice']}: wave {c['was']} -> {c['now']}")
    a = r["analysis"]
    if a:
        lines.append(f"critical path left: {' -> '.join(map(str, a['critical_path']))} "
                     f"({a['slack_waves']} waves beyond that minimum)")
        if a["conflict_paths"]:
            lines.append("files forcing serial order: "
                         + ", ".join(f"{p} (x{c})" for p, c in sorted(a["conflict_paths"].items())))
    return "\n".join(lines)


def _format_analysis(r):
    lines = [f"slices: {r['slice_count']}  waves: {r['wave_count']}  width cap: {r['width']}  "
             f"avg width: {r['average_width']}  max width: {r['max_width']}",
             "critical path: " + " -> ".join(str(n) for n in r["critical_path"])
             + f" ({r['critical_length']} slices; {r['slack_waves']} waves beyond that minimum)"]
    if r["held"]:
        lines.append("held back (ready but not started):")
        for h in r["held"]:
            why = h["reason"]
            if h.get("with"):
                why += " with " + ", ".join(f"Slice {m}" for m in h["with"])
            if h.get("paths"):
                why += " on " + ", ".join(h["paths"])
            lines.append(f"  wave {h['wave']}: Slice {h['slice']} - {why}")
    if r["conflict_paths"]:
        lines.append("files forcing serial order: "
                     + ", ".join(f"{p} (x{c})" for p, c in sorted(r["conflict_paths"].items())))
    return "\n".join(lines)


def _pairs(items, what):
    out = {}
    for it in items:
        k, sep, v = it.partition("=")
        if not sep or not k or not v:
            raise ValueError(f"{what} must look like N=VALUE, got {it!r}")
        out[_num(k)] = v
    return out


def _cmd_brief(a, slices):
    import os
    try:
        red = _pairs(a.red_test, "--red-test")
        summaries = json.load(open(a.summaries)) if a.summaries else {}
    except (ValueError, OSError) as e:
        print(f"brief failed: {e}", file=sys.stderr)
        return 2
    good = [s for s in slices if s["number"] is not None]
    try:
        _set_aside = set(sum(_blocked_closure(_index(good)), []))
    except ValueError as e:
        print(f"brief failed: {e}", file=sys.stderr)
        return 2
    if a.slice_id is not None:
        want = [s for s in good if s["number"] == _num(a.slice_id)]
        if not want:
            print(f"Slice {a.slice_id} not found in {a.tasks}", file=sys.stderr)
            return 1
        if want[0]["number"] in _set_aside:
            print(f"Slice {a.slice_id} is Blocked or depends on a Blocked slice", file=sys.stderr)
            return 1
    else:
        if not any(s["wave"] is not None for s in good):
            print("no Wave stamps in tasks.md: run `parallel_plan.py waves <tasks.md> --write` first",
                  file=sys.stderr)
            return 1
        want = [s for s in good if s["wave"] == a.wave and s["kind"] != "validation"
                and s["number"] not in _set_aside]
    os.makedirs(a.out_dir, exist_ok=True)
    out = []
    for s in want:
        path = os.path.abspath(os.path.join(a.out_dir, f"slice-{s['number']}.md"))
        with open(path, "w") as fh:
            fh.write(brief_text(s, a.base, summaries, red.get(s["number"])))
        out.append({"slice": s["number"], "title": s["title"], "model": _model(s), "file": path,
                    "prompt": f"Read {path} and follow it exactly. It is your complete Slice Spec "
                              f"for Slice {s['number']}."})
    print(json.dumps(out))
    return 0


def _cmd_merge_wave(a, slices):
    try:
        res = merge_wave(slices, a.base, _pairs(a.branch, "--branch"), a.repo)
    except (ValueError, RuntimeError) as e:
        print(f"merge-wave failed: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res))
    return 1 if res["requeue"] else 0


def _width(v):
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError("width must be an integer >= 1")
    if n < 1:
        raise argparse.ArgumentTypeError("width must be >= 1")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(prog="parallel_plan.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("tasks")
    w = sub.add_parser("waves")
    w.add_argument("tasks")
    w.add_argument("--width", type=_width, default=4)
    fmt = w.add_mutually_exclusive_group()
    fmt.add_argument("--json", action="store_true")
    fmt.add_argument("--table", action="store_true")
    w.add_argument("--write", action="store_true")
    w.add_argument("--isolate-high-risk", action="store_true")
    an = sub.add_parser("analyze")
    an.add_argument("tasks")
    an.add_argument("--width", type=_width, default=4)
    an.add_argument("--isolate-high-risk", action="store_true")
    an.add_argument("--json", action="store_true")
    rp = sub.add_parser("replan")
    rp.add_argument("tasks")
    rp.add_argument("--done", nargs="*", type=_num, default=[])
    rp.add_argument("--width", type=_width, default=4)
    rp.add_argument("--isolate-high-risk", action="store_true")
    rp.add_argument("--json", action="store_true")
    rp.add_argument("--write", action="store_true")
    v = sub.add_parser("verify-branch")
    v.add_argument("base")
    v.add_argument("branch")
    v.add_argument("--owned", nargs="*", default=[])
    v.add_argument("--repo", default=".")
    b = sub.add_parser("brief")
    b.add_argument("tasks")
    b.add_argument("--base", required=True)
    pick = b.add_mutually_exclusive_group(required=True)
    pick.add_argument("--slice", dest="slice_id")
    pick.add_argument("--wave", type=int)
    b.add_argument("--out-dir", required=True)
    b.add_argument("--summaries")
    b.add_argument("--red-test", action="append", default=[], metavar="N=PATH")
    mw = sub.add_parser("merge-wave")
    mw.add_argument("tasks")
    mw.add_argument("base")
    mw.add_argument("--branch", nargs="+", required=True, metavar="N=BRANCH")
    mw.add_argument("--repo", default=".")
    a = ap.parse_args(argv)

    if a.cmd == "verify-branch":
        try:
            bad = verify_branch(a.base, a.branch, a.owned, a.repo)
        except RuntimeError as e:
            print(f"verify-branch failed: {e}", file=sys.stderr)
            return 1
        for f in bad:
            print(f"outside owned files: {f}")
        return 1 if bad else 0

    with open(a.tasks) as fh:
        text = fh.read()
    slices = parse(text)
    if a.cmd == "brief":
        return _cmd_brief(a, slices)
    if a.cmd == "merge-wave":
        return _cmd_merge_wave(a, slices)
    if a.cmd == "check":
        errs = check(slices)
        for e in errs:
            print(e)
        return 1 if errs else 0

    if a.cmd == "replan":
        try:
            r = replan(slices, a.done, a.width, a.isolate_high_risk)
        except ValueError as e:
            print(str(e).replace("; ", "\n"), file=sys.stderr)
            return 1
        if a.write:
            wave_of = {s["number"]: s["wave"] for s in slices if s["wave"] is not None}
            wave_of.update({n: r["next_wave"] + i for i, w in enumerate(r["waves"]) for n in w})
            for n in r["blocked"] + r["skipped"]:
                wave_of.pop(n, None)
            new = stamp(text, wave_of)
            if new != text:
                with open(a.tasks, "w") as fh:
                    fh.write(new)
        print(json.dumps(r) if a.json else _format_replan(r))
        return 0

    if a.cmd == "analyze":
        try:
            r = analyze(slices, a.width, a.isolate_high_risk)
        except ValueError as e:
            print(str(e).replace("; ", "\n"), file=sys.stderr)
            return 1
        if a.json:
            print(json.dumps(r))
        else:
            print(_format_analysis(r))
        return 0

    try:
        result = waves(slices, a.width, a.isolate_high_risk)
    except ValueError as e:
        print(str(e).replace("; ", "\n"), file=sys.stderr)
        return 1
    if a.write:
        wave_of = {n: i for i, wv in enumerate(result) for n in wv}
        new = stamp(text, wave_of)
        if new != text:
            with open(a.tasks, "w") as fh:
                fh.write(new)
    if a.json:
        print(json.dumps(result))
    else:
        by = _index(slices)
        print("wave | slices")
        for i, wv in enumerate(result):
            print(f"{i} | " + ", ".join(f"{n} ({by[n]['title']})" for n in wv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
