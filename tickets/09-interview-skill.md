---
id: 09
status: done
model: opus
depends_on: [07, 08]
max_attempts: 3
files: [skills/full-autonomous-run/SKILL.md, skills/full-autonomous-run/interview.md]
---
## Goal
`/comb:full-autonomous-run` resolves its launch policy first. Interactive sessions get the launch-policy interview (new `interview.md`). Headless sessions still exit partial, now naming the interview.

## Context
Implements PRODUCT.md "Behavior". Consumes from tickets 07/08:
- `python3 $COMB/scripts/comb_policy.py` with `draft --target --gate --from`, `confirm --section N`, `check`, `approve --via in-session|named`, `save-defaults`
- the `ask:`, `guard init:` and `section N <name>:` output lines
- policy keys `run_dir`, `tickets`, `gate`
- runs dir `$COMB_RUNS_DIR`, else `~/.comb/runs`

Write `## Launch policy` before `## Launch contract`, in this resolution order:
1. Resume: if the named policy's `<run_dir>/ledger.json` exists, reuse it.
2. `comb_sdd.py check` fails → exit partial pointing to /comb:plan (and /comb:design when `ui:` is not none).
3. The named policy checks 0 → `approve --via named`, then launch.
4. Otherwise:
   - Interactive → follow `interview.md`.
   - Headless → write the checkout's REPORT.md (`PARTIAL — not started`, check output or "no policy named", and the fix: rerun interactively to answer the launch-policy interview, or name a complete policy). Create no run dir and no ledger.

Headless means any of:
- Claude Code without the AskUserQuestion tool (true under `claude -p`, verified 2026-12-09)
- `codex exec`
- `owner: agent`
- unsure

Edit the existing text:
- Init the ledger at `<run_dir>/ledger.json` with check's `guard init:` flags.
- Dispatch only the policy's `tickets`.
- "Record missing inputs and exit partial without a prompt" moves into the headless branch.
- "Never wait for a human in this command" becomes "After launch, never wait for a human."
- Mention the interview in the description, double-quoted.

Leave everything else untouched.

## Interface
- Headless REPORT.md contains the exact text `PARTIAL — not started` and the word `interview`.
- Invoking with no policy named starts the interview. comb:plan's "go unattended" relies on this.
- The skill honors `$COMB_RUNS_DIR`.

## Checks (run in order — cheapest first)
1. `python3 -c "import yaml; d = yaml.safe_load(open('skills/full-autonomous-run/SKILL.md').read().split('---')[1]); assert d['name'] == 'full-autonomous-run' and 'interview' in d['description']"`
2. `test $(wc -l < skills/full-autonomous-run/SKILL.md) -le 60 && test $(wc -l < skills/full-autonomous-run/interview.md) -le 90`
3. `grep -q 'interview.md' skills/full-autonomous-run/SKILL.md && grep -q 'AskUserQuestion' skills/full-autonomous-run/SKILL.md && grep -q 'COMB_RUNS_DIR' skills/full-autonomous-run/SKILL.md && grep -q 'PARTIAL — not started' skills/full-autonomous-run/SKILL.md`
4. `python3 -c "t = open('skills/full-autonomous-run/interview.md').read(); m = [c for c in ('draft', 'confirm', 'check', 'approve', 'save-defaults') if 'comb_policy.py ' + c not in t]; assert not m, m"`
5. `! grep -q 'Never wait for a human in this command' skills/full-autonomous-run/SKILL.md && grep -qi 'after launch, never wait for a human' skills/full-autonomous-run/SKILL.md`
6. `claude plugin validate . --strict`

## Done when
- interview.md:
  - Before any question:
    - target = the absolute git root
    - gate = `gate=<name>` from the invocation, else `default`. If draft exits 2 for an empty gate, list the gates found and ask (counts as section 1).
    - note uncommitted plan files (`git status --porcelain -- PRODUCT.md DESIGN.md STATE.md tickets/`)
    - run `draft`, with `--from` for a named incomplete policy
  - Questions:
    - At most 6 section questions (only the `ask:` sections, in order) plus 1 launch question. One question per message.
    - Claude Code uses AskUserQuestion with the pre-filled value as the first option, marked (Recommended). Codex asks in a plain message.
    - Each question shows the values and their source.
    - Apply an answer by editing that section's frontmatter (JSON values) or probes.json, then `confirm --section N`.
  - Per-section rules:
    - Section 2 shows the arithmetic and needs the operator's explicit answer.
    - Section 5 adds only grants the operator states. It may offer local browser origins as an option, never pre-filled.
    - A scope change in section 1 updates `planned` before section 2.
  - Read-back:
    - `check` must exit 0; otherwise reopen only the failing sections.
    - Print the rendered body and its path.
    - Ask once: Launch (label "Commit plan files and launch", listing them, when any are uncommitted) / Launch and save as my defaults (+ `save-defaults`) / Keep as draft (print `/comb:full-autonomous-run <path>`, stop).
  - On launch: commit only the listed plan files, run `approve --via in-session`, and continue at ledger init. No further prompts.
- SKILL.md: the dispatch, evidence and local-guard sections keep their meaning.

## Not included
- Script changes (07/08), the plan skill (10), README (12).
- An owner proxy answering the interview.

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
