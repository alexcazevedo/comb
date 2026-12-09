#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["PyYAML==6.0.3"]
# ///
"""Check, render, confirm and approve a comb launch policy. Exit codes decide, not prose."""

import argparse
import json
import os
import re
import shlex
import stat
import sys
import tempfile
from datetime import datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comb_sdd  # noqa: E402  sibling script: duplicate-key-safe, string-only frontmatter loader
import yaml  # noqa: E402

TIERS = ("opus", "sonnet", "haiku", "frontier")
SECTION_NAMES = {"1": "scope", "2": "money", "3": "time", "4": "models", "5": "permissions", "6": "preflight"}
SECTIONS = {  # iteration order is the canonical key order
    "meta": ("comb_launch_policy", "status", "approved_at", "approved_via", "run_dir", "mode", "ui",
             "unconfirmed", "notes"),
    "1": ("target", "gate", "tickets", "milestones", "delegated_decisions"),
    "2": ("total_cents", "reserve_cents", "planned"),
    "3": ("deadline_seconds", "max_calls", "timeout_seconds"),
    "4": ("models",),
    "5": ("tools", "executables", "network", "browser_origins", "not_authorized"),
    "6": ("probes", "preflight_wait_seconds"),
}
KEYS = tuple(key for keys in SECTIONS.values() for key in keys)
SECTION_OF = {key: section for section, keys in SECTIONS.items() for key in keys}
INTS = ("comb_launch_policy", "total_cents", "deadline_seconds", "max_calls", "preflight_wait_seconds")
MAPS = {"reserve_cents": TIERS, "planned": TIERS, "timeout_seconds": ("paid", "local"), "models": TIERS}
LISTS = {  # key: (must be non-empty, pattern each item must match, what a mismatching item is told)
    "unconfirmed": (False, None, None),
    "notes": (False, None, None),
    "tickets": (True, r"[A-Za-z0-9][A-Za-z0-9._-]*", "is not a ticket id"),
    "milestones": (True, None, None),
    "delegated_decisions": (False, None, None),
    "tools": (True, r"\S+", "contains whitespace"),
    "executables": (False, r"\S+", "contains whitespace"),
    "network": (False, None, None),
    "browser_origins": (False, r"https?://[^/\s]+|file:///\S+", "is not an http(s)://host origin or file:///path"),
    "not_authorized": (True, None, None),
}
CHOICES = {"status": ("draft", "approved"), "mode": ("prototype", "mvp", "production"),
           "ui": ("none", "lean", "crafted", "polished")}
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f  ]")
YAML_UNSAFE = re.compile("[\x7f-\x9f  ﻿￾￿]")
RANK = {section: rank for rank, section in enumerate(("meta", *SECTION_NAMES, "body"))}
POSITION = {key: index for index, key in enumerate(KEYS)}
TIER_USE = {"opus": "opus-tier ticket", "sonnet": "sonnet-tier ticket", "haiku": "haiku-tier ticket",
            "frontier": "frontier review or escalation"}
HOW = {"in-session": "in session", "named": "named at invocation"}


def whole(value):
    """An integer field: a decimal string as parsed, or an int built in code. None otherwise."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        return int(value)
    return None


def quote(text):
    return json.dumps(text, ensure_ascii=False)


def within(path, root):
    """True when path is root or inside it, lexically or after resolving symlinks."""
    pairs = [(os.path.normpath(path), os.path.normpath(root))]
    try:
        pairs.append((os.path.realpath(path), os.path.realpath(root)))
    except (OSError, ValueError):
        pass
    return any(p == r or p.startswith(r.rstrip(os.sep) + os.sep) for p, r in pairs)


def aware_time(text):
    try:
        return datetime.fromisoformat(text).tzinfo is not None
    except ValueError:
        return False


def money(cents):
    return f"US$ {cents // 100}.{cents % 100:02d}"


def duration(seconds):
    if seconds and seconds % 3600 == 0:
        return f"{seconds // 3600} hour" + ("" if seconds == 3600 else "s")
    if seconds and seconds % 60 == 0:
        return f"{seconds // 60} min"
    return f"{seconds} s"


def ordered(problems):
    """Meta first, then sections 1-6, then body; section-level lines before key lines; key order within."""
    return sorted(problems, key=lambda p: (RANK.get(p[0], len(RANK)),
                                           POSITION.get(p[1], len(KEYS)) if p[1] else -1))


def problem_line(section, key, message):
    head = f"section {section} {SECTION_NAMES[section]}" if section in SECTION_NAMES else section
    return f"{head}: {key}: {message}" if key else f"{head}: {message}"


def shape_reasons(key, value):
    """Why a value cannot be rendered at all: wrong type or wrong mapping keys."""
    if key in INTS:
        return [] if whole(value) is not None else ["expected a whole number"]
    if key in MAPS:
        names = MAPS[key]
        if not isinstance(value, dict) or set(value) != set(names):
            return ["expected exactly " + ", ".join(names)]
        if key == "models":
            return [f"{name}: expected a string" for name in names if not isinstance(value[name], str)]
        return [f"{name}: expected a whole number" for name in names if whole(value[name]) is None]
    if key in LISTS:
        item_ok = (lambda x: isinstance(x, str) or whole(x) is not None) if key == "unconfirmed" else (
            lambda x: isinstance(x, str))
        return [] if isinstance(value, list) and all(map(item_ok, value)) else ["expected a list of strings"]
    return [] if isinstance(value, str) else ["expected a string"]


def shape_problems(fields):
    """Missing keys, unknown keys and wrong types: the problems that make render refuse."""
    problems = [("meta", key, "unknown key") for key in fields if key not in SECTION_OF]
    for key in KEYS:
        if key not in fields:
            problems.append((SECTION_OF[key], key, "missing"))
        else:
            problems.extend((SECTION_OF[key], key, reason) for reason in shape_reasons(key, fields[key]))
    return ordered(problems)


def probe_problems(path):
    """comb_wait.py's probes rule, copied: a JSON object of labels to non-empty argument lists."""
    try:
        checks = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [f"{path} does not exist"]
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        return [f"{path} is not a readable JSON file ({exc})"]
    if not isinstance(checks, dict):
        return [f"{path} must hold a JSON object of probe labels to argument lists"]
    problems = []
    for label, argv in checks.items():
        if label == "repository":
            problems.append('label "repository" is reserved for the built-in repository check')
        elif not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", label):
            problems.append(f"label {quote(label)} must match [a-zA-Z0-9_-]{{1,48}}")
        if not isinstance(argv, list) or not argv or not all(isinstance(x, str) and x for x in argv):
            problems.append(f"probe {quote(label)} must be a non-empty list of non-empty strings")
    return problems


def validate(fields):
    """Every problem except the body check, as (section, key, message); key is "" for section-level lines."""
    problems = shape_problems(fields)
    broken = {key for _, key, _ in problems}
    v = {key: fields[key] for key in KEYS if key in fields and key not in broken}
    n = {key: whole(v[key]) for key in INTS if key in v}

    def add(key, message):
        problems.append((SECTION_OF[key], key, message))

    for key, value in v.items():  # every string renders as one Markdown line
        texts = value.values() if isinstance(value, dict) else value if isinstance(value, list) else [value]
        for text in texts:
            if isinstance(text, str) and CONTROL.search(text):
                add(key, f"{quote(text)} contains a line break or control character")
    for key, allowed in CHOICES.items():
        if key in v and v[key] not in allowed:
            add(key, "expected one of " + ", ".join(allowed))
    if n.get("comb_launch_policy", 1) != 1:
        add("comb_launch_policy", "expected 1")
    if v.get("status") == "draft":
        for key in ("approved_at", "approved_via"):
            if v.get(key, ""):
                add(key, "must be empty while status is draft")
    elif v.get("status") == "approved":
        if "approved_via" in v and v["approved_via"] not in ("in-session", "named"):
            add("approved_via", "expected in-session or named")
        if "approved_at" in v and not aware_time(v["approved_at"]):
            add("approved_at", "expected an ISO-8601 time with offset")

    for key in ("run_dir", "target", "probes"):
        if key in v and not os.path.isabs(v[key]):
            add(key, "expected an absolute path")
    target = v.get("target", "")
    for key in ("run_dir", "probes"):
        if os.path.isabs(target) and os.path.isabs(v.get(key, "")) and within(v[key], target):
            add(key, "must not be the target or inside it")
    if os.path.isabs(v.get("probes", "")):
        for message in probe_problems(v["probes"]):
            add("probes", message)

    seen = set()
    for item in v.get("unconfirmed", []):
        number = whole(item)
        if number is None or not 1 <= number <= 6:
            add("unconfirmed", f"{quote(item)} is not a section 1-6")
        elif number in seen:
            add("unconfirmed", f"section {number} is listed twice")
        else:
            seen.add(number)
            problems.append((str(number), "", "not confirmed by the operator"))
    for key, (required, pattern, told) in LISTS.items():
        if key not in v or key == "unconfirmed":
            continue
        items = v[key]
        if required and not items:
            add(key, "must not be empty")
        for item in sorted({item for item in items if items.count(item) > 1}):
            add(key, f"duplicate {quote(item)}")
        for item in items:
            if not item.strip():
                add(key, "blank item")
            elif pattern and not re.fullmatch(pattern, item):
                add(key, f"{quote(item)} {told}")
    if "gate" in v and not re.fullmatch(r"[A-Za-z0-9_-]+", v["gate"]):
        add("gate", f"{quote(v['gate'])} must match [A-Za-z0-9_-]+")
    for tier in TIERS if "models" in v else ():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@-]*", v["models"][tier]):
            add("models", f"{tier}: {quote(v['models'][tier])} is not a model id")

    for key in ("total_cents", "deadline_seconds", "max_calls", "preflight_wait_seconds"):
        if n.get(key) == 0:
            add(key, "must be at least 1")
    total, deadline = n.get("total_cents"), n.get("deadline_seconds")
    for key, ceiling, ceiling_key in (("reserve_cents", total, "total_cents"),
                                      ("timeout_seconds", deadline, "deadline_seconds")):
        for name in MAPS[key] if key in v else ():
            amount = whole(v[key][name])
            if amount < 1:
                add(key, f"{name} must be at least 1")
            elif ceiling and amount > ceiling:
                add(key, f"{name} {amount} exceeds {ceiling_key} {ceiling}")
    wait = n.get("preflight_wait_seconds")
    if wait and deadline and wait >= deadline:
        add("preflight_wait_seconds", f"must be less than deadline_seconds {deadline}")
    return ordered(problems)


def policy_warnings(fields):
    """Advice that never changes an exit code. Skips whatever is too malformed to compare."""
    def counts(key):
        value = fields.get(key)
        if isinstance(value, dict) and all(whole(value.get(tier)) is not None for tier in TIERS):
            return {tier: whole(value[tier]) for tier in TIERS}
        return None

    planned, reserve, total = counts("planned"), counts("reserve_cents"), whole(fields.get("total_cents"))
    ui, milestones = fields.get("ui"), fields.get("milestones")
    out = []
    if planned and reserve and total is not None:
        need = sum(planned[tier] * reserve[tier] for tier in TIERS)
        if need > total:
            out.append(f"planned minimum {money(need)} exceeds the total ceiling {money(total)}")
    if planned and isinstance(ui, str) and isinstance(milestones, list):
        floor = len(milestones) * (2 if ui != "none" else 1)
        if planned["frontier"] < floor:
            out.append(f"planned frontier {planned['frontier']} is below {floor}: "
                       "one review per milestone, two when ui is not none")
    if isinstance(ui, str) and ui != "none" and fields.get("browser_origins") == []:
        out.append(f"ui is {ui} but browser_origins is empty")
    return out


def dump(value):
    """JSON is valid YAML; escape the few characters YAML 1.1 reads as line breaks or rejects."""
    return YAML_UNSAFE.sub(lambda m: f"\\u{ord(m[0]):04x}", json.dumps(value, ensure_ascii=False))


def canonical(key, value):
    """One value as written: digit strings become ints, mappings take their fixed key order."""
    if key in INTS:
        return value if whole(value) is None else whole(value)
    if key in MAPS and isinstance(value, dict):
        names = [name for name in MAPS[key] if name in value] + [name for name in value if name not in MAPS[key]]
        if key == "models":
            return {name: value[name] for name in names}
        return {name: value[name] if whole(value[name]) is None else whole(value[name]) for name in names}
    if key == "unconfirmed" and isinstance(value, list) and all(whole(item) is not None for item in value):
        return sorted(whole(item) for item in value)
    return value


def emit(fields):
    """Canonical frontmatter with both --- lines: known keys only, in KEYS order, one per line."""
    lines = ["---"]
    for section, keys in SECTIONS.items():
        present = [key for key in keys if key in fields]
        if present and section in SECTION_NAMES:
            lines.append(f"# {section} {SECTION_NAMES[section]}")
        lines.extend(f"{key}: {dump(canonical(key, fields[key]))}" for key in present)
    return "\n".join([*lines, "---"]) + "\n"


def render_body(fields):
    """The Markdown body, derived from the frontmatter alone. Requires fields without shape problems."""
    p = {key: canonical(key, fields[key]) for key in KEYS}
    total, deadline, calls = p["total_cents"], p["deadline_seconds"], p["max_calls"]
    reserve, planned, timeout, models = p["reserve_cents"], p["planned"], p["timeout_seconds"], p["models"]
    need = sum(planned[tier] * reserve[tier] for tier in TIERS)
    terms = " + ".join(f"{planned[tier]} {tier} × {money(reserve[tier])}" for tier in TIERS)
    margin = (f"leaving {money(total - need)} of the {money(total)} ceiling for retries and escalations"
              if need <= total else f"{money(need - total)} over the {money(total)} ceiling")
    if p["status"] == "approved":
        status = f"Approved at {p['approved_at']} ({HOW.get(p['approved_via'], p['approved_via'])})."
    else:
        status = "Draft: not in force until the operator approves it in-session or names this file at invocation."
    network = "; ".join(["the model provider, reached only through the paid dispatch route above", *p["network"]])
    origins = " and ".join(f"`{origin}`" for origin in p["browser_origins"])
    out = [
        f"# Launch policy — {PurePosixPath(p['target']).name or p['target']}",
        "",
        status,
        "",
        "## Scope",
        f"- Target checkout: `{p['target']}` (must have a committed HEAD).",
        "- Tickets: " + ", ".join(f"`{ticket}`" for ticket in p["tickets"]) + f" only, gate `{p['gate']}`. "
        "Acceptance criteria: each ticket's `## Checks` and `## Done when`, plus `PRODUCT.md` "
        "`## Success demo`, frozen at the baseline commit.",
        "- Authorized milestones:",
        *(f"  - {milestone}" for milestone in p["milestones"]),
        f"- Rigor: `mode: {p['mode']}`, `ui: {p['ui']}`.",
        "",
        f"## Limits (ledger: {os.path.join(p['run_dir'], 'ledger.json')})",
        "| limit | value | guard flag |",
        "|---|---|---|",
        f"| total cost ceiling | {money(total)} | init --cents {total} |",
        f"| deadline | {duration(deadline)} from init | init --seconds {deadline} |",
        f"| maximum dispatch count (every guarded process, paid or local) | {calls} | init --calls {calls} |",
        *(f"| per-call ceiling, {TIER_USE[tier]} | {money(reserve[tier])} | run --reserve {reserve[tier]} |"
          for tier in TIERS),
        "| per-call ceiling, local check | US$ 0.00 | run --reserve 0 |",
        f"| per-process timeout, paid call | {duration(timeout['paid'])} | run --seconds {timeout['paid']} |",
        f"| per-process timeout, local check | {duration(timeout['local'])} | run --seconds {timeout['local']} |",
        "",
        f"Planned minimum: {terms} = {money(need)}, {margin}.",
        "",
        "The guard debits the full reservation before each call starts, so real spend stays within every "
        "ceiling. When the ledger cannot cover the next reservation the run ends partial: no renewal, "
        "no second ledger.",
        "",
        "## Paid dispatch — the only permitted route",
        "Every paid call is `claude -p … --model <id> --max-budget-usd <≤ reservation>`, started through "
        "`comb_guard.py run`; `--max-budget-usd` never exceeds that call's reservation. The Agent tool "
        "(host-native subagents) has no enforceable dollar cap and is barred for paid work. If "
        "`--max-budget-usd` turns out not to bind on this account (for example under a subscription), "
        "stop partial before the first paid call.",
        "",
        "| use | model id |",
        "|---|---|",
        *(f"| ticket `model: {tier}` | `{models[tier]}` |" for tier in TIERS[:3]),
        f"| frontier reviewer or escalation (the only frontier profile allowed) | `{models['frontier']}` |",
        "",
        "## Permitted tools",
        "- Tools: " + ", ".join(f"`{tool}`" for tool in p["tools"]) + ".",
        "- Local executables: " + (", ".join(f"`{name}`" for name in p["executables"]) or "none") + ".",
        f"- Network: {network}. Nothing else.",
        f"- Browser: an isolated headless profile, origins {origins} only." if origins else "- Browser: none.",
        "",
        "## Not authorized",
        *(f"- {item}" for item in p["not_authorized"]),
        "",
        "Any of these blocks the ticket and its descendants; independent work continues; nobody is asked.",
        "",
        *(["Delegated operator decisions (the run decides these without asking):",
           *(f"- {decision}" for decision in p["delegated_decisions"])]
          if p["delegated_decisions"] else ["No decision reserved to the operator is delegated."]),
        "",
        "## Preflight",
        f"- Probes: `{p['probes']}`, run by `comb_wait.py` together with the committed-HEAD check.",
        f"- Wait at most {duration(p['preflight_wait_seconds'])} for the committed HEAD and every probe, "
        "then exit partial naming what is missing.",
        "",
        "## Evidence and report",
        f"- Review evidence and screenshots: `{os.path.join(p['run_dir'], 'evidence')}/`.",
        "- `REPORT.md` in the checkout: completed and blocked tickets, reviewer decisions, commits, "
        "reservations versus measured cost.",
    ]
    if p["notes"]:
        out += ["", "## Notes", *(f"- {note}" for note in p["notes"])]
    return "\n".join(out) + "\n"


def load_policy(path):
    """Return (fields, body): the frontmatter mapping, every scalar a string, and the exact text after it."""
    with open(path, encoding="utf-8", newline="") as stream:
        text = stream.read()
    fields = comb_sdd.frontmatter(text, str(path))
    end = text.splitlines().index("---", 1)
    return fields, "".join(text.splitlines(keepends=True)[end + 1:])


def write_policy(path, fields):
    """Atomically replace path with emit(fields) + render_body(fields). The directory must exist."""
    problems = shape_problems(fields)
    if problems:
        raise comb_sdd.PlanError("cannot render: " + "; ".join(problem_line(*p) for p in problems))
    path = Path(path)
    text = emit(fields) + render_body(fields)
    handle, temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def check_report(policy, fields, body):
    """(exit code, output lines) for `check`; approve reuses it."""
    problems = validate(fields)
    if not problems and body != render_body(fields):
        problems = [("body", "", f"out of date, run: comb_policy.py render {policy}")]
    if problems:
        asked = sorted({section for section, _, _ in problems if section in SECTION_NAMES}, key=int)
        lines = [f"incomplete: {policy}", *(problem_line(*p) for p in problems), " ".join(["ask:", *asked])]
    else:
        p = {key: canonical(key, fields[key]) for key in KEYS}
        lines = [
            f"complete: {policy}",
            f"ledger: {os.path.join(p['run_dir'], 'ledger.json')}",
            f"guard init: --cents {p['total_cents']} --seconds {p['deadline_seconds']} --calls {p['max_calls']}",
            "reserve: " + " ".join(f"{tier}={p['reserve_cents'][tier]}" for tier in TIERS) + " local=0",
            f"timeout: paid={p['timeout_seconds']['paid']} local={p['timeout_seconds']['local']}",
        ]
    return (1 if problems else 0), lines + [f"warning: {text}" for text in policy_warnings(fields)]


def cmd_check(args):
    code, lines = check_report(args.policy, *load_policy(args.policy))
    print("\n".join(lines))
    return code


def cmd_render(args):
    fields, _ = load_policy(args.policy)
    problems = shape_problems(fields)
    if problems:
        print("\n".join([f"not rendered: {args.policy}", *(problem_line(*p) for p in problems)]))
        return 1
    write_policy(args.policy, fields)
    print(f"rendered: {args.policy}")
    return 0


def cmd_confirm(args):
    fields, _ = load_policy(args.policy)
    chosen = sorted(set(args.section), key=int)
    if isinstance(fields.get("unconfirmed"), list):
        fields["unconfirmed"] = [item for item in fields["unconfirmed"] if str(whole(item)) not in chosen]
    shape = shape_problems(fields)  # a rewrite needs every key renderable, whichever section it is in
    blocking = [p for p in validate(fields) if p[0] in chosen or p in shape]
    if blocking:
        print("\n".join([f"not confirmed: {args.policy}", *(problem_line(*p) for p in blocking)]))
        return 1
    write_policy(args.policy, fields)
    print("\n".join(f"confirmed: section {number} {SECTION_NAMES[number]}" for number in chosen))
    return 0


def cmd_approve(args):
    fields, body = load_policy(args.policy)
    code, lines = check_report(args.policy, fields, body)
    if code:
        print("\n".join(lines))
        return 1
    if fields["status"] != "approved":
        fields.update(status="approved", approved_via=args.via,
                      approved_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        write_policy(args.policy, fields)
    print(f"approved: {args.policy} {fields['approved_at']} ({fields['approved_via']})")
    return 0


# ---- draft and save-defaults -------------------------------------------------------------------

DEFAULT_KEYS = ("reserve_cents", "timeout_seconds", "models", "preflight_wait_seconds")
DEFAULTS_BODY = ("Personal defaults for comb:full-autonomous-run.\n"
                 "Limits, timeouts and models only \u2014 grants never live here.\n")
SHELL_BASICS = {"test", "[", "grep", "ls", "cat", "cd", "echo", "sed", "awk", "wc", "find", "true", "false",
                "head", "tail", "sort", "diff", "printf", "mkdir", "rm", "cp", "mv", "touch", "env", "sh", "bash"}
BUILTIN = {
    "reserve_cents": {"opus": 400, "sonnet": 250, "haiku": 100, "frontier": 400},
    "timeout_seconds": {"paid": 2700, "local": 900},
    "models": {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5",
               "frontier": "claude-fable-5-2"},
    "tools": ["Read", "Edit", "Write", "Grep", "Glob", "Bash"],
    "preflight_wait_seconds": 600,
    "not_authorized": [
        "git push, any remote, pull requests, publishing, uploads, messages to anyone",
        "Installs or edits outside the worktrees and the run directory (no brew, no global installs, "
        "no shell profile, no Claude settings)",
        "MCP servers and the operator's own browser profile",
        "New dependencies beyond PRODUCT.md, scope changes, edits to acceptance criteria, spending past a ceiling",
        "Billable calls from product code or tests",
    ],
    "network": [], "browser_origins": [], "delegated_decisions": [], "notes": [],
}
BUILTIN_PROBES = {"claude": ["claude", "auth", "status"]}
READ_ERRORS = (OSError, UnicodeError, yaml.YAMLError, comb_sdd.PlanError, ValueError)


def default_runs_dir():
    return os.environ.get("COMB_RUNS_DIR") or os.path.expanduser("~/.comb/runs")


def default_defaults_file():
    return os.environ.get("COMB_LAUNCH_DEFAULTS") or os.path.expanduser("~/.comb/launch-defaults.md")


def round_up(value, step):
    return max(step, -(-value // step) * step)


def check_commands(text):
    """The backticked numbered items under ## Checks."""
    block = re.search(r"^## Checks\b[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return re.findall(r"^\s*\d+\.\s+`([^`\n]+)`", block[1], re.M) if block else []


def command_words(command):
    """Best effort: the bare executable name that starts each shell segment (shortcut, not a shell parser)."""
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return []
    segments, current = [], []
    for token in tokens:
        if token in (";", "&&", "||", "|"):
            segments.append(current)
            current = []
        else:
            current.append(token)
    segments.append(current)
    words = []
    for segment in segments:
        while segment and (segment[0] == "!" or re.match(r"[A-Za-z_][A-Za-z0-9_]*=", segment[0])):
            segment = segment[1:]
        if segment and not (segment[0].startswith("-") or re.search(r"[$(/]", segment[0])):
            words.append(segment[0])
    return words


def read_fields(path):
    """Frontmatter of path, or {} when it cannot be read or parsed."""
    try:
        return load_policy(path)[0]
    except READ_ERRORS:
        return {}


def last_policy(runs_dir, target):
    """Fields of the newest policy in runs_dir whose target is the same checkout, else {}."""
    found = []
    try:
        for path in Path(runs_dir).glob("*/launch-policy.md"):
            fields = read_fields(path)
            try:
                same = Path(fields.get("target", "")).resolve() == target and os.path.isabs(fields["target"])
                found.append((path.stat().st_mtime, str(path), fields)) if same else None
            except (OSError, KeyError, TypeError, ValueError):
                continue
    except OSError:
        return {}
    return max(found)[2] if found else {}


def valid_values(fields, keys):
    """The canonical values of keys when every one is present and renders; else {}."""
    if any(key not in fields or shape_reasons(key, fields[key]) for key in keys):
        return {}
    return {key: canonical(key, fields[key]) for key in keys}


def read_defaults(path, warnings):
    if not os.path.exists(path):
        return {}
    try:
        fields = load_policy(path)[0]
    except READ_ERRORS as exc:
        warnings.append(f"defaults {path} unreadable, ignored ({exc})")
        return {}
    out = {}
    for key in fields:
        if key not in DEFAULT_KEYS:
            warnings.append(f"defaults key {key} ignored: only {', '.join(DEFAULT_KEYS)} are read from {path}")
        else:
            got = valid_values(fields, [key])
            if got:
                out.update(got)
            else:
                warnings.append(f"defaults key {key} ignored: not a valid value")
    return out


def draft_fields(target, gate, tickets, ui, mode, run_dir, taken, last, defaults):
    """Assemble every key; returns (fields, {key: source}). taken holds the values copied from --from."""
    scoped = [t for t in tickets.values() if t.gate == gate and t.status in ("todo", "doing")]
    ids = [t.id for t in scoped]
    commands = [c for t in scoped for c in check_commands(t.text)]
    executables = ["git"]
    for command in commands:
        for word in command_words(command):
            if word not in SHELL_BASICS and word not in executables:
                executables.append(word)
    milestones = [f"{gate} gate complete (after ticket {ids[-1]})"]
    planned = {tier: sum(1 for t in scoped if t.model == tier) for tier in TIERS[:3]}
    planned["frontier"] = len(milestones) * (2 if ui != "none" else 1)
    repo = {"comb_launch_policy": 1, "status": "draft", "approved_at": "", "approved_via": "",
            "run_dir": str(run_dir), "mode": mode, "ui": ui, "target": str(target), "gate": gate,
            "tickets": ids, "milestones": milestones, "planned": planned, "executables": executables}
    last_keys = ("reserve_cents", "timeout_seconds", "models", "tools", "not_authorized",
                 "preflight_wait_seconds")
    last_ok = {key: value for key in last_keys for value in [valid_values(last, [key]).get(key)]
               if value is not None}
    sources = [("from", taken), ("repo", repo), ("last", last_ok), ("defaults", defaults), ("builtin", BUILTIN)]
    fields, origin = {}, {}
    for key in KEYS:
        for name, values in sources:
            if key in values:
                fields[key], origin[key] = values[key], name
                break
    fields["probes"] = str(Path(run_dir) / "probes.json")
    origin["probes"] = "from" if "probes" in taken else "last" if last.get("probes") else "builtin"
    reserve, timeout = fields["reserve_cents"], fields["timeout_seconds"]
    need = sum(whole(fields["planned"][tier]) * whole(reserve[tier]) for tier in TIERS)
    frontier = whole(fields["planned"]["frontier"])
    calls = sum((1 + len(check_commands(t.text))) * int(_attempts(t)) for t in scoped)
    computed = {"total_cents": round_up(-(-need * 125 // 100), 1000),
                "deadline_seconds": round_up(whole(timeout["paid"]) * (len(fields["tickets"]) + frontier), 3600),
                "max_calls": round_up(calls + 2 * frontier + 10, 10)}
    for key, value in computed.items():
        if key in taken:
            fields[key], origin[key] = taken[key], "from"
        else:
            fields[key], origin[key] = value, "computed"
    fields["unconfirmed"] = []
    fields["notes"] = []
    origin["unconfirmed"] = origin["notes"] = "builtin"
    return {key: fields[key] for key in KEYS}, origin


def _attempts(ticket):
    found = re.search(r"^max_attempts:\s*(\d+)", ticket.text, re.M)
    return found[1] if found else 1


def cmd_draft(args):
    target = Path(args.target).resolve()
    runs = Path(args.runs_dir or default_runs_dir()).resolve()
    gate = args.gate
    if not re.fullmatch(r"[A-Za-z0-9_-]+", gate):
        raise comb_sdd.PlanError(f"gate {gate!r} must match [A-Za-z0-9_-]+")
    if within(runs, target):
        raise comb_sdd.PlanError(f"runs directory {runs} is inside the target {target}")
    tickets = comb_sdd.load_tickets(target)
    comb_sdd.validate_graph(tickets)
    if not any(t.gate == gate and t.status in ("todo", "doing") for t in tickets.values()):
        raise comb_sdd.PlanError(f"gate {gate} has no todo or doing tickets")
    product = comb_sdd.frontmatter((target / "PRODUCT.md").read_text(encoding="utf-8"), "PRODUCT.md")
    mode, ui = product.get("mode"), product.get("ui", "none")
    if mode not in CHOICES["mode"] or ui not in CHOICES["ui"]:
        raise comb_sdd.PlanError("PRODUCT.md needs mode: " + "|".join(CHOICES["mode"])
                                 + " and, when present, ui: " + "|".join(CHOICES["ui"]))
    if args.slug is not None:
        slug = args.slug
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", slug):
            raise comb_sdd.PlanError(f"slug {slug!r} must be a plain directory name")
        if (runs / slug).exists():
            raise comb_sdd.PlanError(f"{runs / slug} already exists")
    else:
        base = re.sub(r"[^a-z0-9]+", "-", f"{target.name}-{gate}".lower()).strip("-") or "run"
        slug, number = base, 1
        while (runs / slug).exists():
            number += 1
            slug = f"{base}-{number}"
    run_dir = runs / slug

    warnings = []
    defaults = read_defaults(args.defaults or default_defaults_file(), warnings)
    last = last_policy(runs, target)
    args_from = read_fields(args.from_file) if args.from_file else {}
    probes_text = json.dumps(BUILTIN_PROBES, indent=2) + "\n"
    last_probes = last.get("probes", "")
    if last and os.path.isabs(last_probes) and not probe_problems(last_probes):
        probes_text = Path(last_probes).read_text(encoding="utf-8")
    else:
        last.pop("probes", None)

    def build(taken):
        return draft_fields(target, gate, tickets, ui, mode, run_dir, taken, last, defaults)

    taken, from_probes = {}, None
    pending = args_from.get("unconfirmed")  # sections the source never confirmed are asked again
    pending = ({whole(x) for x in pending} if isinstance(pending, list) and all(whole(x) is not None for x in pending)
               else set())
    base, _ = build({})
    for number, keys in SECTIONS.items():
        if number == "meta" or not args_from or any(key not in args_from for key in keys):
            continue
        if int(number) in pending:
            continue
        if number == "1" and (not os.path.isabs(args_from["target"])
                              or Path(args_from["target"]).resolve() != target):
            continue
        candidate = {**base, **{key: args_from[key] for key in keys if key != "probes"}}
        if number == "6":
            source = args_from["probes"]
            if not os.path.isabs(source) or probe_problems(source):
                continue
        if any(shape_reasons(key, candidate[key]) for key in keys if key != "probes"):
            continue
        if any(s == number and key not in ("", "probes") for s, key, _ in validate(candidate)):
            continue
        for key in keys:
            if key == "probes":
                from_probes = Path(args_from["probes"]).read_text(encoding="utf-8")
                taken["probes"] = str(run_dir / "probes.json")
            else:
                taken[key] = canonical(key, args_from[key])
    fields, origin = build(taken)
    if from_probes is not None:
        probes_text = from_probes
    fields["unconfirmed"] = [n for n in SECTION_NAMES if not all(key in taken for key in SECTIONS[n])]
    problems = shape_problems(fields)
    if problems:
        raise comb_sdd.PlanError("cannot draft: " + "; ".join(problem_line(*p) for p in problems))

    run_dir.mkdir(parents=True)
    (run_dir / "probes.json").write_text(probes_text, encoding="utf-8")
    policy = run_dir / "launch-policy.md"
    write_policy(policy, fields)
    print(f"draft: {policy}")
    print(f"probes: {run_dir / 'probes.json'}")
    print(" ".join(["ask:", *fields["unconfirmed"]]))
    for number, name in SECTION_NAMES.items():
        print(f"section {number} {name}: " + " ".join(f"{key}={origin[key]}" for key in SECTIONS[number]))
    for text in [*warnings, *policy_warnings(fields)]:
        print(f"warning: {text}")
    return 0


def cmd_save_defaults(args):
    fields, body = load_policy(args.policy)
    code, lines = check_report(args.policy, fields, body)
    if code:
        print("\n".join(lines))
        return 1
    path = Path(args.defaults or default_defaults_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
            stream.write(emit({key: fields[key] for key in DEFAULT_KEYS}) + DEFAULTS_BODY)
        os.chmod(temp, stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
    print(f"defaults: {path}")
    return 0


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="exit 0 when complete; 1 lists the problems and the sections to ask") \
        .add_argument("policy")
    sub.add_parser("render", help="rewrite the file as canonical frontmatter plus the rendered body") \
        .add_argument("policy")
    confirm = sub.add_parser("confirm", help="record that the operator confirmed whole sections")
    confirm.add_argument("policy")
    confirm.add_argument("--section", required=True, action="extend", nargs="+", metavar="N",
                         choices=tuple(SECTION_NAMES))
    approve = sub.add_parser("approve", help="record the operator's approval of a complete policy")
    approve.add_argument("policy")
    approve.add_argument("--via", required=True, choices=("in-session", "named"))
    draft = sub.add_parser("draft", help="write a pre-filled draft policy and probes.json in a fresh run dir")
    draft.add_argument("--target", required=True)
    draft.add_argument("--gate", default="default")
    draft.add_argument("--slug")
    draft.add_argument("--from", dest="from_file")
    draft.add_argument("--runs-dir")
    draft.add_argument("--defaults")
    save = sub.add_parser("save-defaults", help="write personal defaults from a complete policy")
    save.add_argument("policy")
    save.add_argument("--defaults")
    args = cli.parse_args(argv)
    commands = {"check": cmd_check, "render": cmd_render, "confirm": cmd_confirm, "approve": cmd_approve,
                "draft": cmd_draft, "save-defaults": cmd_save_defaults}
    try:
        return commands[args.command](args)
    except (OSError, UnicodeError, yaml.YAMLError, comb_sdd.PlanError) as exc:
        print(f"comb-policy: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
