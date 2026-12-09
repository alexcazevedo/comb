#!/usr/bin/env bash
set -euo pipefail
COMB="$(cd "$(dirname "$0")/.." && pwd)"
S=/tmp/comb-policy-smoke
R=$S-runs
rm -rf "$S" "$R"
mkdir -p "$S/tickets" "$R"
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

python3 "$COMB/scripts/comb_sdd.py" --root "$S" check
out=$(python3 "$COMB/scripts/comb_policy.py" draft --target "$S" --runs-dir "$R" --slug smoke --defaults "$R/none.md")
echo "$out"
P=$(printf '%s\n' "$out" | sed -n 's/^draft: //p' | head -1)
test -f "$P"
if python3 "$COMB/scripts/comb_policy.py" check "$P"; then echo "expected check to fail on unconfirmed draft" >&2; exit 1; fi
python3 "$COMB/scripts/comb_policy.py" confirm "$P" --section 1 2 3 4 5 6
chk=$(python3 "$COMB/scripts/comb_policy.py" check "$P")
echo "$chk"
python3 "$COMB/scripts/comb_policy.py" approve --via in-session "$P"
flags=$(printf '%s\n' "$chk" | sed -n 's/^guard init: //p' | head -1)
test -n "$flags"
# shellcheck disable=SC2086
python3 "$COMB/scripts/comb_guard.py" "$R/smoke/ledger.json" init $flags
test -f "$R/smoke/ledger.json"
echo "smoke: ok"
