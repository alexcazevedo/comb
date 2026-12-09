---
id: 07
status: done
model: opus
depends_on: []
max_attempts: 3
files: [scripts/comb_policy.py, tests/test_comb_policy.py]
---
## Goal
Add `scripts/comb_policy.py` with `check`, `render`, `confirm` and `approve`, so a launch policy's completeness and approval are decided by exit codes, not prose.

## Context
A launch policy is a Markdown file. Its YAML frontmatter is the single source of truth; its body is rendered from the frontmatter and never hand-written. Tone reference (optional, outside the repo): `~/.comb/runs/youtube-cuts-m2/launch-policy.md`.

Follow `scripts/comb_sdd.py` conventions: PEP 723 header with `PyYAML==6.0.3`, stdlib otherwise, `argparse` subcommands, errors as `comb-policy: <msg>` on stderr with exit 2. Parse frontmatter with `comb_sdd.frontmatter()`: import `comb_sdd` from the script's own directory via `sys.path`. Every scalar then arrives as a string, ids such as `01` keep their zero, and duplicate keys raise. Write atomically: temp file in the same directory, then `os.replace`.

Emit frontmatter canonically: fixed key order, one key per line, every value as `json.dumps(value, ensure_ascii=False)` (valid YAML). Put a comment line `# N <name>` before each section's keys. `render`, `confirm` and `approve` always rewrite the whole file as canonical frontmatter plus `render_body(fields)`.

The probes rule mirrors `scripts/comb_wait.py`'s validation. Copy it; do not import or edit that file. Tests live in `tests/test_comb_policy.py` (unittest, `subprocess` against the CLI, temp dirs only, like `tests/test_comb_sdd.py`). To build a valid fixture, a test writes canonical frontmatter by hand, runs `render`, then `check`.

## Interface
CLI `python3 scripts/comb_policy.py <cmd>`. Exit 2: missing file, no frontmatter, YAML error or bad usage.
- `check <policy>`: exit 0 complete, 1 incomplete.
  - Exit 1 prints `incomplete: <policy>`, then one line per problem (`section <N> <name>: <key>: <reason>`, `meta: <key>: <reason>`, `body: <reason>`), then `ask: <section numbers with problems, ascending, space-separated>` (may be empty).
  - Exit 0 prints these five lines:
    - `complete: <policy>`
    - `ledger: <run_dir>/ledger.json`
    - `guard init: --cents <total_cents> --seconds <deadline_seconds> --calls <max_calls>`
    - `reserve: opus=<n> sonnet=<n> haiku=<n> frontier=<n> local=0`
    - `timeout: paid=<n> local=<n>`
  - Both exits also print `warning: <text>` lines, without changing the exit code, when:
    - Σ planned×reserve_cents > total_cents
    - planned.frontier < len(milestones) × (2 if ui≠none else 1)
    - ui≠none and browser_origins is empty
- `render <policy>`: rewrites the file canonically. If any key is missing or has the wrong type: exit 1, print the problems, leave the file untouched. Idempotent.
- `confirm <policy> --section N` (N 1–6, repeatable): removes N from `unconfirmed` and rewrites. If that section's keys are invalid: exit 1 and print the problems.
- `approve <policy> --via in-session|named`: check must pass. Sets `status` approved, `approved_at` (local ISO-8601 with offset, seconds) and `approved_via`; rewrites; prints `approved: <policy> <approved_at> (<via>)`. Already approved → print, exit 0, no change.

Frontmatter keys, in this order. All are required; any other key is a `meta` problem. Ints arrive as decimal strings.
- meta:
  - `comb_launch_policy`: 1
  - `status`: draft or approved; draft ⇒ `approved_at` and `approved_via` are ""
  - `approved_at`
  - `approved_via`: in-session or named
  - `run_dir`: absolute, not equal to or inside `target`
  - `mode`: prototype, mvp or production
  - `ui`: none, lean, crafted or polished
  - `unconfirmed`: unique subset of 1–6. Each listed N becomes `section N <name>: not confirmed by the operator`.
  - `notes`: list of strings
- 1 scope:
  - `target`: absolute path; need not exist
  - `gate`: `[A-Za-z0-9_-]+`
  - `tickets`: non-empty, unique, each `[A-Za-z0-9][A-Za-z0-9._-]*`
  - `milestones`: non-empty unique strings
  - `delegated_decisions`: unique strings, may be empty
- 2 money:
  - `total_cents`: int ≥1
  - `reserve_cents`: exactly opus, sonnet, haiku, frontier; each int ≥1 and ≤ total_cents
  - `planned`: same four keys; ints ≥0
- 3 time:
  - `deadline_seconds`: int ≥1
  - `max_calls`: int ≥1
  - `timeout_seconds`: exactly paid, local; ints ≥1 and ≤ deadline_seconds
- 4 models:
  - `models`: exactly the four tiers; each `[A-Za-z0-9][A-Za-z0-9._:/@-]*`
- 5 permissions:
  - `tools`: non-empty, unique, no whitespace
  - `executables`: unique, no whitespace, may be empty
  - `network`: unique strings, may be empty
  - `browser_origins`: unique, each `https?://[^/\s]+` or `file:///\S+`, may be empty
  - `not_authorized`: non-empty unique strings
- 6 preflight:
  - `probes`: absolute path, not inside target. The file exists and holds a JSON object: each label matches `[a-zA-Z0-9_-]{1,48}` and is not `repository`; each value is a non-empty list of non-empty strings.
  - `preflight_wait_seconds`: int ≥1 and < deadline_seconds
- body: must equal `render_body(fields)` exactly, else `body: out of date, run: comb_policy.py render <policy>`. Checked only when the fields are valid.

Body sections, in order:
1. `# Launch policy — <target basename>`
2. A status line. Draft: not in force until approved in-session or named at invocation. Approved: when and how.
3. `## Scope`
4. `## Limits (ledger: <run_dir>/ledger.json)`, a table of `| limit | value | guard flag |` rows:
   - `| total cost ceiling | US$ 50.00 | init --cents 5000 |`
   - deadline and dispatch count rows
   - one per-call row per tier, plus `| per-call ceiling, local check | US$ 0.00 | run --reserve 0 |`
   - both timeouts

   Then the planned-minimum arithmetic in one sentence.
5. `## Paid dispatch — the only permitted route`:
   - `claude -p … --model <id> --max-budget-usd <≤ reservation>`, started through `comb_guard.py run`
   - Agent tool barred for paid work
   - stop partial before the first paid call if the cap does not bind
   - a model table
6. `## Permitted tools`
7. `## Not authorized`: the list, then "Any of these blocks the ticket and its descendants; independent work continues; nobody is asked.", then the delegated decisions or "No decision reserved to the operator is delegated."
8. `## Preflight`
9. `## Evidence and report`: `<run_dir>/evidence/`, plus REPORT.md in the checkout
10. `## Notes`, only when notes is non-empty

Formats: money `US$ 12.50`; durations `N hours`, `N min` or `N s`, in the largest exact unit (`1 hour`).

Python names (ticket 08 extends this file):
- `SECTIONS`: "1"–"6" and "meta" → key tuples
- `SECTION_NAMES`: scope, money, time, models, permissions, preflight
- `TIERS = ("opus", "sonnet", "haiku", "frontier")`
- `load_policy(path) -> (fields, body)`
- `validate(fields) -> list[(section, key, message)]`, without the body check
- `emit(fields) -> str`: the frontmatter, including both `---` lines; accepts ints or digit strings
- `render_body(fields) -> str`
- `write_policy(path, fields)`
- `probe_problems(path) -> list[str]`

## Checks (run in order — cheapest first)
1. `python3 -m py_compile scripts/comb_policy.py`
2. `python3 -m unittest discover -s tests -p 'test_comb_policy.py' -v`
3. `python3 -m unittest discover -s tests`
4. `python3 scripts/comb_policy.py check /nonexistent/launch-policy.md; test $? -eq 2`

## Done when
- Tests cover:
  - complete → 0 with the `guard init:` line
  - unconfirmed section → 1 with `ask:`; `confirm` clears it
  - zero total and reserve > total
  - missing key and unknown key
  - run_dir inside target
  - probes: missing file and a `repository` label
  - hand-edited body → 1, then `render` → 0
  - duplicate key and prose-only file → 2
  - `approve` sets fields, is idempotent, and refuses an incomplete policy
  - planned-over-total warning
  - `render` idempotent
  - ticket id `01` survives a round trip

## Not included
- `draft`, `save-defaults`, a defaults file, last-policy discovery (ticket 08).
- Skill or README prose. Edits to `comb_guard.py`, `comb_wait.py` or `comb_sdd.py`.
