#!/bin/bash
# drive12.sh [--dry-run] <parallel> [block-prefix] : runs the registered plan block by block. PAID, except with --dry-run.
# Needs R12_WORK, and R12_PAID=yes as a guard against starting it by accident. A block with a run that failed for lack of quota has that run set aside and repeated.
# Stops before a block once the spending reaches R12_BUDGET (USD at list price); a stop never depends on results, which nobody sees before the end.
[ "$1" = --dry-run ] && { export R12_DRY=1; shift; }
cd "$(dirname "$0")"; export PYTHONUTF8=1; PY="${LIVE_PYTHON:-python}"
[ -n "$R12_DRY" ] || [ "$R12_PAID" = yes ] || { echo "This starts paid runs. Set R12_PAID=yes, or pass --dry-run for a free rehearsal."; exit 1; }
[ -n "$(ls "$("$PY" -c "from common import RUNS;print(RUNS.as_posix())" | tr -d '\r')" 2>/dev/null)" ] || "$PY" seal12.py caches
"$PY" run12.py plan -v | tail -n +2 | tr -d '\r' | grep "^${2:-}" > plan.tmp; tries=0
for b in $(cut -d' ' -f1 plan.tmp | uniq); do
  R=$(grep "^$b " plan.tmp | cut -d' ' -f2)
  while :; do
    "$PY" spend12.py "${R12_BUDGET:-110}" || exit 2
    bash batch12.sh "$1" $R > "batch-$b.log" 2>&1
    bad=$("$PY" spend12.py void $R); [ -z "$bad" ] && break
    echo "$bad"; tries=$((tries+1)); [ $tries -gt 14 ] && { echo "gave up at $b"; exit 1; }
    sleep "${R12_WAIT:-1800}"
  done; tries=0
  echo "block $b done $(date -u +%H:%MZ)"
done
rm -f plan.tmp
