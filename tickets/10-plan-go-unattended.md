---
id: 10
status: done
model: haiku
depends_on: []
max_attempts: 3
files: [skills/plan/SKILL.md]
---
## Goal
comb:plan's approval question can also choose "go unattended", which hands off to `/comb:full-autonomous-run` and its launch-policy interview.

## Context
Edit only the `## Output + gate` section of `skills/plan/SKILL.md`. Insert this paragraph right after the line `Nothing runs before this approval.` and its following blank line, verbatim:

```
With a human owner the approval question also offers **go unattended**:
approve, then invoke /comb:full-autonomous-run (Codex:
$comb:full-autonomous-run) naming no policy; its launch-policy interview
and launch question follow. Same question, no extra prompt. Never offered
under `owner: agent`.
```

Keep one blank line before the existing paragraph that starts with `Under`. Change nothing else: no frontmatter, no other sections, no reflow.

## Interface
none

## Checks (run in order — cheapest first)
1. `python3 -c "import yaml; d = yaml.safe_load(open('skills/plan/SKILL.md').read().split('---')[1]); assert d['name'] == 'plan'"`
2. `grep -q 'go unattended' skills/plan/SKILL.md && grep -q '/comb:full-autonomous-run' skills/plan/SKILL.md && grep -A5 'go unattended' skills/plan/SKILL.md | grep -q 'owner: agent'`
3. `test $(wc -l < skills/plan/SKILL.md) -le 126 && test $(git diff --numstat HEAD -- skills/plan/SKILL.md | awk '{print $2}') -eq 0`
4. `claude plugin validate . --strict`

## Done when
- The plan gate offers "go unattended" inside the existing approval question, for human owners only.

## Not included
- Changes to the gate counts, the owner-agent rules, or any other skill.
