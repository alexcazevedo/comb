# STATE — launch-policy interview (mvp)

## Now
- done — tickets 07–12 green; final review approved 2026-12-09 (mvp approval 2 of 2); released as stable 0.4.2

## Next
- operator demo: interactive /comb:full-autonomous-run in a scratch repo (`COMB_RUNS_DIR` to keep ~/.comb/runs clean)
- 0.4.2 on main + tag v0.4.2; to use it: `claude plugin marketplace update comb-marketplace && claude plugin update comb`, then restart

## Decisions
- execution: sequential (in place, no worktrees)
- 07 comb_policy.py check/render/confirm/approve; 08 draft/save-defaults; --from keeps a source's unconfirmed sections unconfirmed (orchestrator-found fix).
- 09 SKILL.md `## Launch policy` + interview.md; interview target aligned with SKILL.md `<target>` by orchestrator.
- 10 plan gate offers "go unattended"; 11 smoke scripts (scripted ledger init; headless REPORT PARTIAL, no run dir); 12 README + 0.4.2-rc.4.
- Headless signal = no AskUserQuestion tool (verified under claude -p 2026-12-09).
- Nested `claude -p --plugin-dir ~/dev/comb` loads this working copy (verified 2026-12-09).
- Smoke mechanics: no `timeout` on macOS, Bash call cap 10 min → nohup + perl alarm + poll; `--strict-mcp-config` skips MCP servers.
- Old tickets 01–06 stay; legacy 02/03 collide in comb_sdd check (pre-existing).

## Blockers
- none
