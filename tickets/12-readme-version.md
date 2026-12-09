---
id: 12
status: done
model: haiku
depends_on: [11]
max_attempts: 3
files: [README.md, .claude-plugin/plugin.json, .codex-plugin/plugin.json]
---
## Goal
README documents the launch-policy interview, and both manifests move to `0.4.2-rc.4`.

## Context
In README's `### Full autonomous run (release candidate)` section, add at most 12 lines after the existing paragraph. Cover:
- With no policy named, an interactive session runs the interview: up to 6 pre-filled questions (scope, money, time, models, permissions, preflight) and one launch question. It writes `~/.comb/runs/<slug>/launch-policy.md` and `probes.json`; `COMB_RUNS_DIR` overrides the root. The procedure lives in `skills/full-autonomous-run/interview.md`.
- Headless (`claude -p`, `codex exec`) still exits partial and names the interview as the fix.
- comb:plan's approval can choose **go unattended**.
- Personal defaults: `cp $COMB/templates/launch-defaults.md ~/.comb/launch-defaults.md`, or pick "Launch and save as my defaults". They hold limits, timeouts and models only, never grants.
- Manual check: `python3 $COMB/scripts/comb_policy.py check <policy>`.

In the `## Layout` code block, add these lines and extend the templates list:
- `skills/full-autonomous-run/{SKILL,interview}.md`
- `scripts/comb_{sdd,guard,wait,policy}.py`
- `launch-defaults` in the templates list

In `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`, change only `"version": "0.4.2-rc.3"` → `"0.4.2-rc.4"`.

## Interface
none

## Checks (run in order — cheapest first)
1. `python3 -c "import json; a = json.load(open('.claude-plugin/plugin.json'))['version']; b = json.load(open('.codex-plugin/plugin.json'))['version']; assert a == b == '0.4.2-rc.4', (a, b)"`
2. `grep -q 'comb_policy.py check' README.md && grep -q 'COMB_RUNS_DIR' README.md && grep -q 'launch-defaults.md' README.md && grep -q 'go unattended' README.md && grep -q 'interview.md' README.md`
3. `test $(git diff --numstat HEAD -- README.md | awk '{print $1}') -le 16`
4. `claude plugin validate . --strict`
5. `python3 -m unittest discover -s tests`

## Done when
- A reader of the README can start an interactive launch without hand-writing a policy, and knows what headless does.

## Not included
- Other README sections, CHANGELOG, tags, commits, pushing.

## Handoff from 09
- Headless REPORT.md (`<target>/REPORT.md`) begins `PARTIAL — not started`; reason is `no policy named` or the check output; fix text: `rerun /comb:full-autonomous-run interactively to answer the launch-policy interview, or name a complete policy`. Headless never runs `draft`, so no run dir is created.
- Headless = no AskUserQuestion tool (listed or deferred; true under `claude -p`), `codex exec`, `owner: agent`, or unsure.
- Arguments: an optional policy path and `gate=<name>`; with no policy named, an interactive call starts the interview (`skills/full-autonomous-run/interview.md`).
- Read-back options: "Launch" (labelled "Commit plan files and launch" when plan files are uncommitted), "Launch and save as my defaults", "Keep as draft". On launch it commits only the listed plan files (`chore: commit plan for unattended run`), runs `approve --via in-session`, then inits the ledger.

## Handoff from 11
- `bash tests/smoke_launch_policy.sh`: a few seconds, no model call; proves draft → check 1 → confirm 1–6 → check 0 → approve → guard init reaches a ledger.
- `bash tests/smoke_headless.sh`: one paid `claude -p` call (cap US$ 2, 900 s alarm, `--strict-mcp-config`); poll `while kill -0 $(cat /tmp/comb-policy-headless.pid) 2>/dev/null; do sleep 20; done`; then `/tmp/comb-policy-headless/REPORT.md` begins `PARTIAL — not started` and names the interview; no run dir. Log: `/tmp/comb-policy-headless.log`.
