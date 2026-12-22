#!/bin/bash
# batch11.sh <parallel> <run>.. : each run is a process of its own, so nothing an agent kills can take the others along
N=$1; shift; cd "$(dirname "$0")"; export PYTHONUTF8=1
rm -f stop; "$LIVE_PYTHON" user10.py & U=$!; sleep 1
printf '%s\n' "$@" | xargs -P "$N" -I{} bash -c '[ -f runs/{}/out.json ] || { "$LIVE_PYTHON" run11.py prep {} && bash runs/{}/go.sh; "$LIVE_PYTHON" run11.py done {}; }'
touch stop; wait $U
[ -n "$NOJUDGE" ] || "$LIVE_PYTHON" judge10.py $(for r in "$@"; do [ -f runs/$r/out.json ] && echo $r; done)
