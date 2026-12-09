---
id: 11
status: done
model: sonnet
depends_on: [07, 08, 09, 10]
max_attempts: 3
files: [tests/smoke_launch_policy.sh, tests/smoke_headless.sh, scripts/comb_policy.py, skills/full-autonomous-run/SKILL.md, skills/full-autonomous-run/interview.md]
---
## Goal
Run PRODUCT.md's Success demo as checks: the scripted policy flow reaches ledger init, and a headless call exits partial while naming the interview.

## Context
Both scripts use `set -euo pipefail`, `COMB` = repo root (from `$0`), and a scratch git checkout committed with `-c user.name=s -c user.email=s@s` that holds:
- `PRODUCT.md`: frontmatter `mode: prototype`, `ui: none`
- `tickets/01-hello.md`: id 01, todo, haiku, `depends_on: []`, `max_attempts: 2`, `files: [hello.txt]`, one check: test -f hello.txt

`tests/smoke_launch_policy.sh` uses S=/tmp/comb-policy-smoke and R=$S-runs, and does `rm -rf` on both first. Then:
1. `comb_sdd.py --root $S check`
2. `comb_policy.py draft --target $S --runs-dir $R --slug smoke --defaults $R/none.md`
3. check → exit 1
4. confirm sections 1–6
5. check → exit 0
6. `approve --via in-session`
7. `comb_guard.py $R/smoke/ledger.json init` with check's `guard init:` flags
8. `test -f` the ledger; print `smoke: ok`

`tests/smoke_headless.sh` uses S=/tmp/comb-policy-headless, R=$S-runs and the same setup. It then launches the model run in the background and exits:

```
cd "$S" && COMB_RUNS_DIR="$R" nohup perl -e 'alarm 900; exec @ARGV' claude -p --permission-mode auto --plugin-dir "$COMB" --max-budget-usd 2 "/comb:full-autonomous-run" > "$S.log" 2>&1 &
echo $! > "$S.pid"
```

Run it, then poll in Bash calls of ≤8 min (`while kill -0 $(cat /tmp/comb-policy-headless.pid) 2>/dev/null; do sleep 20; done`) until the run exits, up to 15 minutes. macOS has no `timeout`.

Verified 2026-12-09: nested `--plugin-dir` loads this working copy; `claude -p` lacks AskUserQuestion, so the run is headless.

The listed skill/script files are fix scope only. If a check fails on skill wording or a comb_policy bug, fix it and rerun once. Never edit the checks. On failure, report the tail of `/tmp/comb-policy-headless.log`.

## Interface
none

## Checks (run in order — cheapest first)
1. `bash tests/smoke_launch_policy.sh`
2. `test -f /tmp/comb-policy-headless/REPORT.md && grep -q 'PARTIAL — not started' /tmp/comb-policy-headless/REPORT.md && grep -qi 'interview' /tmp/comb-policy-headless/REPORT.md`
3. `test ! -e /tmp/comb-policy-headless-runs && test -z "$(find ~/.comb/runs -maxdepth 1 -name 'comb-policy-headless*' 2>/dev/null)"`
4. `python3 -m unittest discover -s tests`

## Done when
- The scripted flow reaches ledger init with no model call.
- A headless call with no policy writes a partial REPORT.md naming the interview and creates no run dir or ledger.

## Not included
- The interactive interview itself. The operator demos it at final review (mvp approval 2 of 2).
- Paid dispatch.

## Handoff from 07
- `SECTIONS` is a dict in canonical key order ("meta", then "1"–"6"); `SECTION_NAMES` maps "1" → "scope" etc. Also exported: `KEYS`, `whole(v)` (int or digit string → int, else None), `shape_problems(fields)` (exactly what `render` refuses).
- `validate` returns `(section, key, msg)`; "not confirmed" problems have key `""` — filter them out to test whether a section's values are valid.
- `emit` writes only known keys and accepts partial dicts (usable for the defaults file); meta keys get no `#` comment line.
- `write_policy` raises `comb_sdd.PlanError` on shape problems and does NOT create the parent directory; new files are mode 0644.
- New subcommands register in the local `commands` dict inside `main()`. CLI success lines: `rendered: <p>`, `confirmed: section N <name>`; refusals print `not rendered:` / `not confirmed:` then problem lines; an empty ask prints `ask:`.

## Handoff from 08
- `draft` prints, in order: `draft: <policy>`, `probes: <path>`, `ask: <N …>`, six `section N <name>: key=source …` lines (sources: from, repo, last, defaults, builtin, computed), then `warning: …` lines.
- `save-defaults <policy> [--defaults F]` prints `defaults: <F>`; exits 1 and writes nothing if check fails; creates F's parent dir.
- `--from` copies only whole sections that validate; sections in FILE's own `unconfirmed` stay unconfirmed (asked again); FILE's `status` is ignored.
- `executables` is best effort (paths and `$`/`(` words dropped); the operator reviews it in section 5.
- Verified flow: draft → check exit 1 (`section N <name>: not confirmed by the operator` ×6, `ask: 1 2 3 4 5 6`) → `confirm --section 1 … --section 6` (one call, repeatable flag) → check exit 0 → `approve --via in-session` prints `approved: <policy> <ISO-8601> (in-session)`.

## Handoff from 09
- Headless REPORT.md (`<target>/REPORT.md`) begins `PARTIAL — not started`; reason is `no policy named` or the check output; fix text: `rerun /comb:full-autonomous-run interactively to answer the launch-policy interview, or name a complete policy`. Headless never runs `draft`, so no run dir is created.
- Headless = no AskUserQuestion tool (listed or deferred; true under `claude -p`), `codex exec`, `owner: agent`, or unsure.
- Arguments: an optional policy path and `gate=<name>`; with no policy named, an interactive call starts the interview (`skills/full-autonomous-run/interview.md`).
- Read-back options: "Launch" (labelled "Commit plan files and launch" when plan files are uncommitted), "Launch and save as my defaults", "Keep as draft". On launch it commits only the listed plan files (`chore: commit plan for unattended run`), runs `approve --via in-session`, then inits the ledger.
