# Launch-policy interview

Reached from SKILL.md `## Launch policy` step 4, interactive sessions only. All of it happens before ledger init: at most 6 section questions plus 1 launch question, one question per message, then a launch or a kept draft. `$COMB` comes from SKILL.md "Script location"; `<policy>` is the path on draft's `draft:` line.

## Before any question

1. Target: `<target>` as SKILL.md defines it (a named policy's `target`, else the absolute git root, `git rev-parse --show-toplevel`). Gate: `gate=<name>` from the invocation, else a named policy's `gate:` value, else `default`.
2. Note uncommitted plan files: `git -C <target> status --porcelain -- PRODUCT.md DESIGN.md STATE.md tickets/`. Keep the listed paths for the launch question.
3. Draft: `python3 $COMB/scripts/comb_policy.py draft --target <target> --gate <gate>`, adding `--from <named policy>` when an incomplete policy was named. It writes `launch-policy.md` and `probes.json` in a fresh run dir under `$COMB_RUNS_DIR` (else `~/.comb/runs`) and prints:
   - `draft: <policy>` and `probes: <path>`: the only two files you edit.
   - `ask: N …`: the sections to ask, in this order. Empty: go to read-back.
   - `section N <name>: key=source …`: each value's source: `from` (the named policy), `repo`, `last` (the last policy for this checkout), `defaults` (personal defaults), `builtin` or `computed`.
   - `warning: …`: show it in the question of the section it concerns.
4. Draft exits 2 with `gate <gate> has no todo or doing tickets`: list each gate that has todo or doing tickets (ticket frontmatter `gate:`, absent means `default`) with its ticket ids, and ask which to run. That question is section 1: rerun draft with `--gate <answer>`, apply the rest of the answer as below, then `confirm --section 1` without asking it again. No gate has such tickets: stop and point to /comb:plan. Any other exit 2: show the error and stop.

## Questions

Ask only the `ask:` sections, in order. Each question shows that section's values in plain units (US$, hours, minutes), each with its source.

- Claude Code: AskUserQuestion. First option: the pre-filled values, label ending in "(Recommended)". Add concrete alternatives; the operator can always type their own answer.
- Codex: a plain message with the same options, the recommendation first. Wait for the reply.
- Apply an answer: edit only that section's frontmatter lines, one key per line, values as JSON (`total_cents: 3000`, `network: ["api.example.com"]`), or probes.json for section 6; the recommendation needs no edit. Never edit the body, `unconfirmed`, `status`, `approved_*` or `run_dir`: the CLI owns them. Then run `python3 $COMB/scripts/comb_policy.py confirm <policy> --section N`. Exit 1 lists problems: show them and ask that section again.

Per section:

1. Scope (`target`, `gate`, `tickets`, `milestones`, `delegated_decisions`). Delegated decisions stay `[]` unless the operator names one. A scope change updates `planned` before section 2: opus, sonnet and haiku count the kept tickets by `model:`; frontier is the milestone count, doubled when `ui` is not none. After a scope change, ask section 2 even if `ask:` left it out.
2. Money (`total_cents`, `reserve_cents`, `planned`). Show the arithmetic: the body's `Planned minimum:` line, i.e. planned calls × per-call ceiling for each tier, frontier reviews included, and the headroom the total leaves for retries and escalations. A `computed` total is that minimum + 25%, rounded up to US$ 10. Confirm only on the operator's explicit answer to this question, never from a default, a source or an earlier blanket yes.
3. Time (`deadline_seconds`, `max_calls`, `timeout_seconds`). `computed` deadline: paid timeout × (tickets + frontier reviews), rounded up to whole hours. `computed` max dispatch count: (1 + checks) × max_attempts summed over tickets, + 2 per frontier review + 10, rounded up to 10.
4. Models (`models`): the opus, sonnet and haiku tier ids and the single frontier reviewer model.
5. Permissions (`tools`, `executables`, `network`, `browser_origins`, `not_authorized`). Add only grants the operator states: a tool, executable, network host or browser origin, or a dropped `not_authorized` item. `executables` is drafted best effort from the ticket checks: ask the operator to review it. When `ui` is not none you may offer a local origin (`http://localhost:<port>` or `file:///<path>`) as an option, never pre-filled.
6. Preflight (`probes`, `preflight_wait_seconds`). Show probes.json: a JSON object of label → argv for a local, read-only, noninteractive auth status command whose exit 0 means ready. Labels match `[a-zA-Z0-9_-]{1,48}` and are never `repository`; no secrets in argv.

## Read-back

1. `python3 $COMB/scripts/comb_policy.py check <policy>` must exit 0. Exit 1: reopen only the sections on its `ask:` line, same rules, then check again.
2. Print the rendered body (the file below its frontmatter), the policy path and any `warning:` lines.
3. Ask once, with three options:
   - "Launch"; label it "Commit plan files and launch" and list them when any are uncommitted.
   - "Launch and save as my defaults": the same, then saves limits, timeouts and models (never grants) as personal defaults.
   - "Keep as draft": print `/comb:full-autonomous-run <policy>` (Codex: `$comb:full-autonomous-run <policy>`) and any uncommitted plan files to commit first, then stop.

   Any other reply means Keep as draft: a complete policy is edited by hand, then named.

## On launch

No further prompts from here.

1. Commit only the listed plan files, if any: `git -C <target> add -- <files>`, then `git -C <target> commit -m "chore: commit plan for unattended run" -- <files>`.
2. `python3 $COMB/scripts/comb_policy.py approve <policy> --via in-session`.
3. Launch and save as my defaults only: `python3 $COMB/scripts/comb_policy.py save-defaults <policy>` (writes `$COMB_LAUNCH_DEFAULTS`, else `~/.comb/launch-defaults.md`).
4. Continue at SKILL.md `Launch:` (ledger init). If step 1 or 2 fails, show its output and stop as Keep as draft.
