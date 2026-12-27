#!/usr/bin/env bash
# Runs every test, and commits and pushes only when all of them pass: bash tools/save.sh "What was done"
# On 2026-12-27 a commit went out with a failing test, because nothing stood between the two.
[ -n "$1" ] || { echo 'Say what was done: bash tools/save.sh "..."'; exit 2; }
cd "$(dirname "$0")/.." || exit 2
export PYTHONUTF8=1
out=$(mktemp -d)
for g in 0 1 2 3; do
  ls tests/test_*.py | sed 's|/|.|;s|\.py$||' | awk "NR%4==$g" | tr -d '\r' | xargs .venv/Scripts/python.exe -m unittest > "$out/$g" 2>&1 &
  pids[$g]=$!
done
bad=0
for g in 0 1 2 3; do wait "${pids[$g]}" || bad=1; done
grep -h '^Ran\|^FAIL:\|^ERROR:' "$out"/*
if [ $bad = 1 ]; then echo "NOT SAVED: a test failed. The output is in $out"; exit 1; fi
git add -A . ':!docs/STEP_0_RESULTS.md' 2>/dev/null && git commit -qm "$1" && git fetch -q && { [ "$(git rev-list --count HEAD..@{u})" = 0 ] || git -c rebase.autoStash=true pull -q --rebase=merges || { git rebase --abort; echo "COMMITTED, NOT PUSHED: someone else's change is in the way"; exit 1; }; } && git push -q && git status -sb | head -1 && git log -1 --format='SAVED %h %s'
