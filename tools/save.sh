#!/usr/bin/env bash
# Runs every test, and commits and pushes only when all of them pass: bash tools/save.sh "What was done"
# On 2026-12-27 a commit went out with a failing test, because nothing stood between the two.
[ -n "$1" ] || { echo 'Say what was done: bash tools/save.sh "..."'; exit 2; }
cd "$(dirname "$0")/.." || exit 2
export PYTHONUTF8=1
export out=$(mktemp -d)
# Each file in a process of its own with its own temporary data, eight at a time: 39 seconds against 70 in four groups.
bad=0
ls tests/test_*.py | tr -d '\r' | sed 's|/|.|;s|\.py$||' | xargs -P 8 -I{} bash -c '.venv/Scripts/python.exe -m unittest {} > "$out/{}" 2>&1 && touch "$out/{}.passed"'
[ "$(ls "$out"/*.passed 2>/dev/null | wc -l)" = "$(ls tests/test_*.py | wc -l)" ] || bad=1
grep -H '^FAIL:\|^ERROR:' "$out"/*
echo "$(ls "$out"/*.passed 2>/dev/null | wc -l) of $(ls tests/test_*.py | wc -l) test files passed"
if [ $bad = 1 ]; then echo "NOT SAVED: a test failed. The output is in $out"; exit 1; fi
git add -A . ':!docs/STEP_0_RESULTS.md' 2>/dev/null && git commit -qm "$1" && git fetch -q && { [ "$(git rev-list --count HEAD..@{u})" = 0 ] || git -c rebase.autoStash=true pull -q --rebase=merges || { git rebase --abort; echo "COMMITTED, NOT PUSHED: someone else's change is in the way"; exit 1; }; } && git push -q && git status -sb | head -1 && git log -1 --format='SAVED %h %s'
