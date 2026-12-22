#!/bin/bash
# batch9.sh <parallel> <run>.. : each run is a process of its own, so nothing an agent kills can take the others along
N=$1; shift; cd "$(dirname "$0")"; export PYTHONUTF8=1
printf '%s\n' "$@" | xargs -P "$N" -I{} bash -c '[ -f runs/{}/out.json ] || { "$LIVE_PYTHON" run9.py prep {} && bash runs/{}/go.sh; "$LIVE_PYTHON" run9.py done {}; }'
"$LIVE_PYTHON" judge9.py $(for r in "$@"; do [ -f runs/$r/out.json ] && echo $r; done)
