# comb

The process layer of [hive](https://github.com/alexazevedo/hive): idea → spec → tickets → bounded execution. Installs on its own as the `comb` plugin for Claude Code and Codex; the hive app and `hive` protocol CLI are optional and live in the hive repo.

Right-sized, spec-driven delivery for Claude Code and Codex. A raw idea becomes
shipped code via grilling → agent-optimized tickets → model-routed subagent
execution with bounded verification loops. The core primitive is a **rigor
dial**: process weight scales with product class, never with tool habit.

comb replaces heavyweight single-gear pipelines (7–10 stages, 6–7 human
gates, identical ceremony for a throwaway prototype and a production system)
with six skills and a hard interaction budget per mode.

## 0.4.1-rc.1 · optional SDD preflight

The RC adds a read-only companion for coordinating existing tickets across Claude Code and Codex. It is useful when several tickets depend on the same canonical specification. The coordinator runs it before dispatch. Original skills, agent profiles, templates and host commands are unchanged.

From the **consumer repository** with Python 3.10+ and PyYAML 6.0.3, run the following commands (`COMB` = plugin root, e.g. `~/.claude/plugins/cache/comb-marketplace/comb/<version>`, or `${CLAUDE_PLUGIN_ROOT}` in Claude Code). The Python script also includes inline metadata for `uv run` in a suitable environment.

```sh
python3 "$COMB"/scripts/comb_sdd.py check
python3 "$COMB"/scripts/comb_sdd.py ready --gate G0 --slots 2
python3 "$COMB"/scripts/comb_sdd.py packet 05
```

Use `--root /path/to/project` **before** the subcommand to target a different project. `check` exits 0 for a valid set and 2 for invalid input. `ready` emits eligible ticket IDs and routing tiers. Slots already marked `doing` count toward the supplied limit across gates. No output means there is no free eligible ticket. A human or an external coordinator owns gate approval and claims. Run one writer per board. `packet` prints the ticket followed by its referenced sections and SHA-256 fingerprints. Its default UTF-8 byte budget is 32768; oversized packets exit 2 with no partial stdout. Use `--max-bytes N` for `check` or `packet` to set a local limit. The coordinator can give the packet to an implementer along with its short PRODUCT and owned files. Invocation is opt-in on each host.

Add this optional field to the consumer's `PRODUCT.md` YAML frontmatter.

```yaml
spec_files: [PRD.md, ARCHITECTURE.md, CORE_SPEC.md, IMPLEMENTATION_PLAN.md]
```

Add these fields to a standard `tickets/*.md` header when useful.

```yaml
gate: G0
spec_refs: ["CORE_SPEC.md#S07", "PRD.md#P03"]
```

Use unique Markdown H2 headings like `## S07 Policy and approvals` for referenced sections. `files` means **writes**. Use literal repo-relative file or directory paths. Shared reads belong in `spec_refs` or the ticket context. Dependencies may order overlapping writes; independent tickets must have disjoint write sets including ancestor directories. Preserve IDs as strings (including leading zeros). Existing tickets without `spec_refs` work without `spec_files`. A missing gate is `default`. Older tickets mixing reads and writes in `files` may need their scope clarified before using this strict preflight.

The script checks structure and calculates readiness. It does not execute ticket checks, claim worktrees, install hosts, dispatch subagents or enforce write isolation. Fingerprints identify the exact text of a section in a packet; compare the approved Git revision when checking drift. For plugins managed by Hive, retain a single coordinator for ticket state. Token cost and approval throughput require a paired trial. Byte counts do not estimate billed usage.

Local verification from the plugin directory:

```sh
python3 -m unittest discover -s tests -v
```

## Pipeline

```
grill   grill the raw idea → PRODUCT.md   (one question per message)
design  decide the look once → DESIGN.md (tokens + craft floor), UI lint, screenshot looks
plan    vertical-slice tickets with executable checks + model routing
run     dispatch implementer subagents, bounded implement→check→fix loops
status  board + cold resume from PRODUCT.md + STATE.md only
auto    mode + vision → owner-proxy agent answers the grill, chains grill→plan→run, writes REPORT.md
```

Invoke skills as `/comb:grill` in Claude Code or `$comb:grill` in Codex (and
likewise for `design`, `plan`, `run`, and `status`). Natural-language requests also
trigger the skills.

Upstream personas are deliberately outside the pipeline: run `/startup-advisor`
(should this exist?) or `/product-manager` (smallest valuable slice?) first,
save the result as `PRD.md` or `docs/discovery*.md`, and `comb:grill` consumes
it as pre-answered grill questions.

## The dial

| | prototype | mvp | production |
|---|---|---|---|
| grill questions (max) | 4 | 8 | as needed |
| spec size (max) | 250 words | 600 words | 1 page + ADRs |
| human approvals (total) | 1 (spec+tickets) | 2 (+ final review) | 3 (spec, plan, final review) |
| tests | smoke only | core logic only | full discipline + reviewer pass |
| loop attempts / ticket | 2 | 3 | 4 |
| shortcuts | hardcode, TODOs, zero abstractions | some, documented | none |

Prototype mode explicitly PERMITS what heavyweight processes forbid: no unit
test suites, no speculative abstraction, no refactoring beyond the ticket.

## The UI dial

Generic, AI-looking UI is undecided UI: each implementer sees one ticket and
fills every unmade visual choice with the model's defaults. `comb:design`
decides the look once, on the strongest model, in `DESIGN.md` — a direction
derived from the product's own world, design tokens, a layout per width and a
craft floor — and every UI ticket is bound to it. Before writing it,
it checks the direction against shipped products found on Mobbin, Refero,
Awwwards, Godly/Recent and Land-book: structure and the level of finish are
taken, palette and type never are. `comb:plan` runs it
automatically when `PRODUCT.md` says `ui:` is not `none`.

| `ui:` | lean | crafted | polished |
|---|---|---|---|
| default for mode | prototype | mvp | production |
| DESIGN.md | direction, tokens, layout, floor | + states, voice, motion rules | + rejected direction, themes, a11y, browser surfaces |
| references | 2 shipped products looked at | 3 | 5 |
| every UI ticket | `ui-lint` (regex, zero tokens) | same | same |
| looks at the render | last UI ticket, 390px, 1 round | each new screen, 390 + 1440, ≤2 rounds | same, ≤3 rounds |
| review | — | — | fresh-context `ui-review` ticket on the strongest model |
| added cost | one planning step; UI tickets ~30% dearer | more looks per screen (unmeasured) | + a review ticket costing more than a build ticket |

`ui:` is independent of `mode:`. Want production-like UI on a throwaway
prototype? Answer `polished` at the grill, or run `/comb:design polished`
later — only the UI budget rises; tests, shortcuts and approvals stay at the
mode's level. `/comb:design review` re-checks built UI at any time.

Two scripts are copied into the project's `.comb/`: `ui-lint.sh` (fails on
raw colour literals outside tokens, `transition: all`, gradient text, AI
purple, ALL-CAPS labels, emoji icons, buzzwords, placeholder names) and
`shot.sh` (headless Chrome screenshots + console log, so the agent looks at
what it built). Cost figures come from one test run per level (single-file
prototype, sonnet builder, opus reviewer): build 55k tokens without
DESIGN.md, 72k at lean; the polished review ticket used 97k.

## Auto mode (owner proxy)

End-to-end delivery with an owner proxy: supply only the product class and vision,
the comb owner agent answers all grill questions and holds gate authority per mode.
DIVERGE tags in the grill log measure whether the owner diverged from comb's
recommendation—use them to tune the profile (`~/.comb/owner.md`) towards your
preferences. Copy the template:

```bash
cp templates/owner.md ~/.comb/owner.md
```

Gate authority by mode:

| mode | proxy answers grill | proxy approves | human touch |
|---|---|---|---|
| prototype | yes | all | pick mode, read report |
| mvp | yes | spec + tickets | final diff review in REPORT.md |
| production | yes | none, drafts only | spec, plan, final |

Headless run (e.g. CI/CD without terminal):

```bash
claude -p --permission-mode auto "/comb:auto prototype '<vision>'"
claude -p --permission-mode auto "/comb:auto prototype ui=polished '<vision>'"   # production-like UI
```

Codex: `$comb:auto`. In headless mode, a gate blocks the run; re-running shows it again and
approval requires an interactive reply via terminal or Remote Control.

## Install

Claude Code:

```bash
git clone https://github.com/alexcazevedo/comb ~/dev/comb
claude --plugin-dir ~/dev/comb        # try it in one session
# or install permanently from the marketplace
claude plugin marketplace add alexcazevedo/comb
claude plugin install comb@comb-marketplace
claude plugin validate ~/dev/comb --strict
```

Codex, from a local clone:

```bash
codex plugin marketplace add ~/dev/comb
codex plugin add comb@comb-marketplace
```

The Claude manifest remains at `.claude-plugin/plugin.json`; the additive
Codex manifest is `.codex-plugin/plugin.json`. Both hosts share the same skill
files.

## Cost routing

The planner assigns a model per ticket; mixed routing is intended to reduce spend. Measure cost per accepted ticket on your own workload.

| route | tickets | execution profile |
|---|---|---|
| haiku | boilerplate, renames, docs, config, glue, simple CRUD | fastest economical model + agents/implementer-haiku.md |
| sonnet | default implementation, refactors, tests | balanced/default model + agents/implementer-sonnet.md |
| opus | architecture, gnarly debugging, security-sensitive | strongest model + agents/implementer-opus.md |
| local | opt-in lane, haiku-class tasks only | nested harness (below) |

Planning itself always runs on the strong model — plan quality gates
everything downstream. Escalation ladder on repeated check failure:
one rung up (haiku→sonnet→opus; local→haiku), once, fresh context.

## Local model lane (opt-in)

`model: local` tickets execute via a nested harness rather than a native host
subagent: the orchestrator (or a thin low-cost cloud wrapper for parallel local
tickets) Bash-execs a headless external agent inside the ticket's worktree.

1. Install a runner, e.g. [Ollama](https://ollama.com) with a coding model:
   `ollama pull qwen2.5-coder` (any haiku-class model).
2. Set the profile and command template in PRODUCT.md frontmatter:

```yaml
routing_profile: cloud+local
local_exec: ollama launch claude --model qwen2.5-coder --yes -- -p "{ticket}"
# alternatives: pi -p --provider ollama ...   |   raw `ollama run` for generation-only tickets
```

Rules the harness enforces: stdout goes to a log file, never into
orchestrator context; the local model never judges its own work (checks,
attempt counting, escalation stay with the orchestrator); failure at
`max_attempts` re-dispatches to cloud haiku with fresh context; the harness
is confined to the worktree. Scope local tickets to haiku-class work only.

## Layout

```
.claude-plugin/plugin.json
.codex-plugin/plugin.json
skills/{grill,design,plan,run,status,auto}/SKILL.md   # the whole process, ≤600 lines total
skills/design/{ui-lint,shot}.sh                # copied into a project's .comb/ by comb:design
skills/design/references.md                    # the five reference galleries and how an agent reaches each
agents/{implementer-{haiku,sonnet,opus},owner,reviewer}.md # Claude defs; Codex uses bodies inline
skills/full-autonomous-run/{SKILL,interview}.md
scripts/comb_{sdd,guard,wait,policy}.py
templates/{PRODUCT,DESIGN,ticket,STATE,owner,launch-defaults}.md
```

## Philosophy

1. Rigor is a dial, not a default.
2. Simplest thing that works; complexity only when needed.
3. Verification is executable, not prose — exit codes define done.
4. Human attention is the scarcest resource — each mode has a hard
   interaction budget; exceeding it is a bug.
5. Context is a budget — small stable files, rewrite-not-append state,
   subagent reports ≤200 words.

### Full autonomous run (release candidate)

Use `/comb:full-autonomous-run` with an approved SDD package and an explicit launch policy. On Codex use `$comb:full-autonomous-run`. The [mode contract](skills/full-autonomous-run/SKILL.md) specifies frontier decisions, independent UI review, budget reservations, deadlines, and partial completion. The local guard requires POSIX. Provider-side caps and remote cancellation depend on the selected host adapter.

With no policy named, an interactive call runs the interview ([procedure](skills/full-autonomous-run/interview.md)): up to six pre-filled questions (scope, money, time, models, permissions, preflight) and one launch question. It writes `~/.comb/runs/<slug>/launch-policy.md` and `probes.json`; `COMB_RUNS_DIR` overrides the root.
Headless (`claude -p`, `codex exec`) still exits partial and names the interview as the fix.
comb:plan's approval can choose **go unattended**.
Personal defaults: `cp $COMB/templates/launch-defaults.md ~/.comb/launch-defaults.md`, or pick "Launch and save as my defaults". They hold limits, timeouts and models only, never grants.
Manual check: `python3 $COMB/scripts/comb_policy.py check <policy>`.
