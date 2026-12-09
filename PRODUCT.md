---
mode: mvp
routing_profile: cloud
parallel_default: sequential
owner: human
ui: none
---

# comb:full-autonomous-run — launch-policy interview

## What / why
`/comb:full-autonomous-run` refuses to start without an operator launch
policy: scope, authorized milestone, deadline, money ceilings, dispatch
cap, timeouts, models, permitted tools/network/browser, credential probes.
With none, it exits partial before doing anything (hive M11's first
attempt). Policies are then hand-written under `~/.comb/runs/<slug>/` by
copying an old one. Instead, an interactive session should interview the
operator, write the policy, read it back, and launch on one explicit yes.
That changes the contract: prompts happen only before ledger init. Once
the run has launched, "never wait for a human" still holds.

## Primary user story
As the operator, I type `/comb:full-autonomous-run` in a planned repo
with no policy and answer ~6 pre-filled questions plus one confirm. A
complete, reviewable launch policy then exists and the unattended run
starts, with no old policy copied by hand.

## Behavior (decided in grill)
- **Trigger:** interactive session, and either no policy is named or the
  named policy is incomplete or invalid. For an incomplete policy, ask only
  the failing sections and write a completed copy.
- **Precondition:** `comb_sdd.py check` passes. Without tickets there is no
  interview: exit partial, pointing to `/comb:plan` (and `/comb:design`
  when there is UI).
- **Interview:** one question per section.
  1. scope + milestone + delegated operator decisions (default: none)
  2. money: total ceiling + per-tier per-call ceilings, with the arithmetic
     shown (planned calls × reservation + reviews + headroom)
  3. deadline, per-process timeouts, max dispatch count
  4. per-tier model ids + the single frontier reviewer model
  5. permitted tools, network, browser origins
  6. credential probes + preflight wait

  Every question carries a recommendation, taken in this order: the repo
  (tickets, models, checks, PRODUCT.md), the last policy for this checkout,
  personal defaults, then built-in conservative values. Spend and authority
  are pre-filled but never assumed: the operator answers them every time.
- **Output:** a fresh `~/.comb/runs/<slug>/launch-policy.md` +
  `probes.json`, with the same section shape as the existing policies. Both
  pass an executable completeness check, not a prose review. The policy
  records the in-session approval. Never reuse or refill an existing
  ledger.
- **Read-back:** show the full policy, then one choice: launch, launch and
  save as my defaults, or keep as draft. Launch → ledger init, preflight,
  unattended run, no further prompts. Draft → exit; later run
  `/comb:full-autonomous-run <policy>`.
- **Personal defaults:** `~/.comb/launch-defaults.md`, editable by hand.
  Holds limits, timeouts and models, never grants: network, browser
  origins, delegated decisions and loosened "Not authorized" items always
  start from deny.
- **`/comb:plan`:** with a human owner, the approval reply can choose "go
  unattended" → same interview → same confirm. This is folded into the
  existing gate, so there is no extra interruption.
- **Headless** (`claude -p`, no human): unchanged. Exit partial listing
  the missing inputs, and name the interactive interview as the fix.
- Works in Claude Code and Codex.

## Out of scope
- Recommending ceilings from past runs' measured cost
- Owner proxy (`owner: agent`, `/comb:auto`) answering the interview or
  authorizing spend
- Any prompt after launch; renewing or replenishing a ledger mid-run
- Changes to `comb_guard.py` / `comb_wait.py` enforcement, dispatch,
  review or merge rules
- Interactive editing of an already complete policy (edit the file)
- Detecting billing mode (API key vs subscription)

## Success demo
Done when I can run `/comb:full-autonomous-run` in a scratch repo with
approved tickets and no policy, answer the pre-filled questions plus one
confirm, and get `launch-policy.md` + `probes.json` that pass the
completeness check and reach ledger init, while the same call under
`claude -p` still exits partial naming what is missing.

<!-- prior cycle (comb:auto owner proxy, done): git show 5212bc3:PRODUCT.md -->
