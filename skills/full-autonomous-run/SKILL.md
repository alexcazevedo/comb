---
name: full-autonomous-run
description: "Run an explicitly authorized SDD backlog unattended, with frontier decisions, evidence-based milestone review, bounded dispatch and a terminal report. Without a complete launch policy, interactive sessions first answer the launch-policy interview; headless ones exit partial."
---

# Full autonomous run

Invocation: /comb:full-autonomous-run (Codex: $comb:full-autonomous-run). Use an existing PRODUCT.md, specs, STATE.md and ticket graph. Read the operator's launch policy first. Preserve the project's rigor mode. This command has its own unattended coordinator. Do not chain into grill, auto, or an interactive run.

## Script location

The helper scripts live in the plugin, not in the consumer repo. Before any call, set `COMB` to the plugin root: the skill's base directory (shown as "Base directory for this skill") two levels up, i.e. `<base>/../..`. In Claude Code `${CLAUDE_PLUGIN_ROOT}` is the same path. Verify `$COMB/scripts/comb_sdd.py` exists; if not, search `~/.claude/plugins` and `~/.codex` for `comb_sdd.py`. Never use a bare `scripts/` path: cwd is the consumer repo.

## Launch policy

Arguments: an optional policy path and `gate=<name>`. `<target>` is a named policy's `target`, else the absolute git root (`git rev-parse --show-toplevel`). Run dirs (policy, probes, ledger) live under `$COMB_RUNS_DIR`, else `~/.comb/runs`. Resolve in this order; the first match wins:

1. Resume: the named policy's `<run_dir>/ledger.json` exists. Launch without ledger init: reuse that ledger as is, never refill it.
2. `python3 $COMB/scripts/comb_sdd.py --root <target> check` fails: exit partial with a not-started report pointing to /comb:plan, and to /comb:design when PRODUCT.md `ui:` is not none. Skip this step only for a named policy whose target does not exist yet; preflight waits for it.
3. `python3 $COMB/scripts/comb_policy.py check <policy>` exits 0 for the named policy: run `python3 $COMB/scripts/comb_policy.py approve <policy> --via named`, then launch.
4. Otherwise (no policy named, or check exits 1 or 2):
   - Interactive: follow `interview.md` in this skill's directory. It ends in a launch or a kept draft.
   - Headless: record missing inputs and exit partial without a prompt. Not-started report; reason: the check output, or `no policy named` (all six sections missing); fix: `rerun /comb:full-autonomous-run interactively to answer the launch-policy interview, or name a complete policy`. Never run `draft` here.

Headless means any of: Claude Code with no AskUserQuestion tool, neither listed nor deferred (true under `claude -p`); `codex exec`; `owner: agent` (PRODUCT.md or the prompt); unsure. No owner proxy answers the interview.

Not-started report: write `<target>/REPORT.md` beginning `PARTIAL — not started`, then the reason and the fix. Create no run dir and no ledger.

Launch: `check` exit 0 prints `ledger: <run_dir>/ledger.json`, `guard init: --cents … --seconds … --calls …`, `reserve: <tier>=<cents> …` and `timeout: paid=… local=…`. Init the ledger at the `ledger:` path with exactly the `guard init:` flags, preflight with the policy's `probes` and `preflight_wait_seconds`, then dispatch each guarded run with its tier's `--reserve` and the matching `--seconds`.

## Launch contract

Require an explicit run scope, authorized milestones, deadline, total cost ceiling, per-call ceiling, maximum dispatch count, per-process timeout, exact allowed frontier model/profile, and permitted tools/browser origin. Use a single coordinator and sequential dispatch. Never infer authority for commercial launch, external communications, provider charges or changes to the host. A project milestone explicitly reserved to Alex is eligible for frontier review only when the operator has delegated that exact decision in the launch policy. A product approval scenario exercised inside the test simulator remains part of the acceptance test.

Initialize $COMB/scripts/comb_guard.py once at `<run_dir>/ledger.json` with the flags from check's `guard init:` line; the run dir is coordinator-owned and outside the editable checkout. Resume using the same ledger. Use a host-enforced deadline and budget for the coordinator itself and any provider activity outside a local process group. If the host cannot enforce the requested limits, end partial before paid dispatch. Subscriptions need an enforceable quota or nonbillable fixture; never translate unknown usage into zero dollars.

## Operator-provisioned inputs

After policy validation and ledger initialization, enter a bounded preflight for repository and credential availability. Use an absolute target checkout root with a committed HEAD. Use an operator-approved JSON file outside the target checkout mapping short labels to argv arrays for local, read-only, noninteractive authentication status commands. An empty object checks only the repo. Run the same credential profile the worker will use. Supply secret material through the host credential store. Keep secrets out of argv, probe labels, logs and project files. Probe exit zero means ready; use only commands whose exit status actually signals authentication. Probe processes must not launch background work.

Invoke $COMB/scripts/comb_wait.py through the guard, reserving zero for these local unbilled checks. Pass --repo, --probes and --seconds; --interval defaults to 15 seconds. Allow the outer guard a few seconds beyond the inner deadline, always within the remaining global time. Launch from the coordinator directory so the target checkout can appear later. Publish changed labels once. While waiting, do not dispatch reviewers or poll with a model. Exit 0 continues to dispatch. Exit 75 or guard timeout 124 records a partial report naming the outstanding prerequisites. On a later invocation reuse the ledger and remaining deadline; no automatic renewal. Wait only for inputs required by the selected work. Optional integrations can block their dependent tickets while independent tickets proceed.

## Dispatch and evidence

1. Run comb_sdd.py check, then ready for the policy's `gate`; dispatch only the policy's `tickets`. Freeze the baseline commit, acceptance criteria and test fixtures. Keep review evidence and ledger outside implementer write access. If an earlier call has an unresolved outcome, reconcile its worktree and external effects before reissuing it.
2. For each ready ticket use its dependency packet, implementer instructions and bounded checks. Use an isolated worktree. All local checks, browser drivers and CLI workers run through the guard. For each paid process the adapter MUST independently enforce a maximum request cost no larger than the amount reserved, including any children. A reservation is a conservative accounting bound, not provider metering. A zero reservation is for known local unbilled commands only. Host-native agents require equivalent enforceable cancellation and metering covering the whole call. Block that route if unavailable.
3. ESCALATE on an in-scope technical choice dispatches a fresh read-only frontier reviewer with the authorized model. Supply competing options, pertinent spec excerpts, evidence, permissions and remaining limits. Require a decision, criterion IDs, evidence references, requested next action and rationale. Record actual model/profile. Allow one technical decision and one bounded fix/recheck per issue. An unknown model, absent evidence, repeated unchanged failure, permission expansion or exhausted ceiling blocks the ticket and its descendants. Continue independent eligible work.
4. At each milestone, send acceptance criteria, probe results and the actual diff to an independent frontier reviewer. Code changes require applicable tests and a runtime probe. Visual changes additionally require a frontend reviewer to exercise the journey in an authorized isolated browser profile, record screenshots and check visible state, keyboard interaction and console errors. Prefer an available browser controller for exploratory inspection; use Playwright for repeatable assertions. Evidence includes URL, viewport, action, expected and observed state. Missing live evidence yields incomplete for a live criterion. No approval by voting or self-review. Run trusted checks against the candidate commit; reject changed acceptance criteria, missing artifacts or failing checks regardless of the model verdict.
5. Merge accepted changes in dependency order, update tickets and STATE.md, and write REPORT.md. Include completed/blocked items, affected descendants, reviewer decisions, commit and evidence references, reservations versus measured cost, deadlines, and live versus simulated coverage. Complete only if every scoped criterion passes. When no work remains eligible, finish partial with a precise reason. After launch, never wait for a human.

## Local guard

Use Python 3 on POSIX. The following numbers illustrate one authorized fixture run. Each invocation of run debits one slot and its full reservation before starting. Retries and review calls also consume slots. Timeout exits 124 and kills the local process group. For processes that detach, browser servers, remote jobs or host failure, require an isolated runtime with an external watchdog and cancellation. Use the remaining global deadline on every adapter. Do not create a replacement ledger to replenish limits.

    python3 $COMB/scripts/comb_guard.py /private/run.json init --cents 100 --seconds 600 --calls 12
    python3 $COMB/scripts/comb_guard.py /private/run.json run --reserve 0 --seconds 30 --label smoke -- python3 -m unittest
    python3 $COMB/scripts/comb_guard.py /private/run.json status
