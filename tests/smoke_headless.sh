#!/usr/bin/env bash
set -euo pipefail
COMB="$(cd "$(dirname "$0")/.." && pwd)"
S=/tmp/comb-policy-headless
R=$S-runs
rm -rf "$S" "$R" "$S.log" "$S.pid"
mkdir -p "$S/tickets"
printf -- '---\nmode: prototype\nui: none\n---\n# smoke\n' > "$S/PRODUCT.md"
cat > "$S/tickets/01-hello.md" <<'T'
---
id: 01
status: todo
model: haiku
depends_on: []
max_attempts: 2
files: [hello.txt]
---
## Goal
Create hello.txt.

## Checks
1. `test -f hello.txt`
T
git -C "$S" init -q
git -C "$S" add -A
git -C "$S" -c user.name=s -c user.email=s@s commit -q -m init

# Paid: one nested headless call, capped at US$ 2.
cd "$S" && COMB_RUNS_DIR="$R" nohup perl -e 'alarm 900; exec @ARGV' claude -p --permission-mode auto --strict-mcp-config --plugin-dir "$COMB" --max-budget-usd 2 "/comb:full-autonomous-run" > "$S.log" 2>&1 &
echo $! > "$S.pid"
echo "launched pid $(cat "$S.pid"); poll: while kill -0 \$(cat $S.pid) 2>/dev/null; do sleep 20; done"
