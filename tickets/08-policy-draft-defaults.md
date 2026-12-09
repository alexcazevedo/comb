---
id: 08
status: done
model: sonnet
depends_on: [07]
max_attempts: 3
files: [scripts/comb_policy.py, tests/test_comb_policy_draft.py, templates/launch-defaults.md]
---
## Goal
Add `draft` (a pre-filled policy in a fresh run dir) and `save-defaults` to `scripts/comb_policy.py`.

## Context
Uses from ticket 07 (same file): `SECTIONS`, `SECTION_NAMES`, `TIERS`, `load_policy`, `validate`, `emit`, `write_policy`, `probe_problems`, and its frontmatter keys. Uses `comb_sdd.load_tickets`, `validate_graph`, `frontmatter` and `PlanError`. A ticket's check commands are the backticked numbered items under `## Checks` in `ticket.text`.

Fill every key. The first source that has a value wins:
1. **from**: `--from FILE`. Copy every section of FILE that validates (scope also needs `target` equal to `--target`), plus its probes.json. Those sections stay out of `unconfirmed`. An unparseable FILE counts as empty.
2. **repo**:
   - `mode` and `ui` (default none) come from the target's PRODUCT.md.
   - `tickets`: the gate's todo/doing ids.
   - `milestones`: [`<gate> gate complete (after ticket <last id>)`].
   - `planned`: counts of scoped opus/sonnet/haiku tickets (local uncounted); frontier = milestones × (2 if ui≠none else 1).
   - `executables`: `git`, plus each scoped check's first command word, minus shell basics.
3. **last**: the newest policy in the runs dir with the same `target`. Supplies reserve_cents, timeout_seconds, models, tools, not_authorized, preflight_wait_seconds and probes.json.
4. **defaults**: reserve_cents, timeout_seconds, models and preflight_wait_seconds only. Any other key is ignored with a warning.
5. **builtin**.

Computed:
- `total_cents`: Σ planned×reserve × 1.25, rounded up to US$ 10.
- `deadline_seconds`: timeout.paid × (tickets + planned.frontier), rounded up to an hour.
- `max_calls`: Σ (1 + checks) × max_attempts + 2 × frontier + 10, rounded up to 10.

Grants start from deny: `network`, `browser_origins` and `delegated_decisions` are `[]` unless copied by `--from`. Tests (`tests/test_comb_policy_draft.py`) use temp repos and temp `--runs-dir`/`--defaults`; never `~/.comb`.

## Interface
`draft --target ABS [--gate G] [--slug S] [--from FILE] [--runs-dir D] [--defaults F]`
- G defaults to `default`.
- D defaults to `$COMB_RUNS_DIR`, else `~/.comb/runs`.
- F defaults to `$COMB_LAUNCH_DEFAULTS`, else `~/.comb/launch-defaults.md`. A missing F means no defaults.
- Slug: with `--slug`, S exactly; an existing dir → exit 2. Otherwise `<target basename>-<gate>`, lowercased, non-alphanumerics → `-`, with suffix `-2`, `-3`, … until the dir is free.
- Creates `<D>/<slug>/launch-policy.md` and `<D>/<slug>/probes.json`. The policy has `status: draft` and `unconfirmed` = every section not taken from FILE.
- Prints:
  - `draft: <policy>`
  - `probes: <probes>`
  - `ask: <N …>`
  - one `section N <name>: <key>=<source> …` line per section
  - `warning:` lines
- Exit 2, with nothing written, when comb_sdd fails, the gate has no todo/doing tickets, PRODUCT.md lacks `mode`, or D is inside the target.

`save-defaults <policy> [--defaults F]`
- Check must pass, else exit 1.
- Writes F with reserve_cents, timeout_seconds, models and preflight_wait_seconds only.
- Prints `defaults: <F>`.

Shell basics, excluded from executables: test, [, grep, ls, cat, cd, echo, sed, awk, wc, find, true, false, head, tail, sort, diff, printf, mkdir, rm, cp, mv, touch, env, sh, bash.

Builtin values:
- `reserve_cents`: opus 400, sonnet 250, haiku 100, frontier 400
- `timeout_seconds`: paid 2700, local 900
- `models`: opus `claude-opus-5-5`, sonnet `claude-sonnet-5-5`, haiku `claude-haiku-5-5`, frontier `claude-fable-5-2`
- `tools`: Read, Edit, Write, Grep, Glob, Bash
- `preflight_wait_seconds`: 600
- probes.json: `{"claude": ["claude", "auth", "status"]}`
- `not_authorized`:
  - "git push, any remote, pull requests, publishing, uploads, messages to anyone"
  - "Installs or edits outside the worktrees and the run directory (no brew, no global installs, no shell profile, no Claude settings)"
  - "MCP servers and the operator's own browser profile"
  - "New dependencies beyond PRODUCT.md, scope changes, edits to acceptance criteria, spending past a ceiling"
  - "Billable calls from product code or tests"

`templates/launch-defaults.md`: canonical frontmatter (via `emit`) holding the four default keys at their builtin values, then a two-line body: "Personal defaults for comb:full-autonomous-run. Limits, timeouts and models only — grants never live here."

## Checks (run in order — cheapest first)
1. `python3 -m py_compile scripts/comb_policy.py`
2. `python3 -c "import sys; sys.path.insert(0, 'scripts'); import comb_sdd; d = comb_sdd.frontmatter(open('templates/launch-defaults.md').read(), 't'); assert set(d) == {'reserve_cents', 'timeout_seconds', 'models', 'preflight_wait_seconds'}, d"`
3. `python3 -m unittest discover -s tests -p 'test_comb_policy*.py' -v`
4. `python3 -m unittest discover -s tests`
5. `D=$(mktemp -d); python3 scripts/comb_policy.py draft --target "$D" --runs-dir "$D.runs"; test $? -eq 2 && test ! -e "$D.runs"`

## Done when
- Tests cover:
  - fresh draft: `ask: 1 2 3 4 5 6`, check → 1, confirm 1–6, check → 0
  - done tickets excluded; tier counts and ui≠none frontier
  - executables from checks, e.g. `uv run pytest` → `uv`
  - slug suffixing and `--slug` collision
  - defaults override models, while a `network` key in defaults is ignored with a warning
  - last policy supplies reserve but not network
  - `--from` with only section 5 broken → `ask: 5`
  - `save-defaults` writes four keys and refuses an incomplete policy

## Not included
- Interactive prompting, skill prose, README.
- Ceilings learned from past runs' measured cost.

## Handoff from 07
- `SECTIONS` is a dict in canonical key order ("meta", then "1"–"6"); `SECTION_NAMES` maps "1" → "scope" etc. Also exported: `KEYS`, `whole(v)` (int or digit string → int, else None), `shape_problems(fields)` (exactly what `render` refuses).
- `validate` returns `(section, key, msg)`; "not confirmed" problems have key `""` — filter them out to test whether a section's values are valid.
- `emit` writes only known keys and accepts partial dicts (usable for the defaults file); meta keys get no `#` comment line.
- `write_policy` raises `comb_sdd.PlanError` on shape problems and does NOT create the parent directory; new files are mode 0644.
- New subcommands register in the local `commands` dict inside `main()`. CLI success lines: `rendered: <p>`, `confirmed: section N <name>`; refusals print `not rendered:` / `not confirmed:` then problem lines; an empty ask prints `ask:`.
