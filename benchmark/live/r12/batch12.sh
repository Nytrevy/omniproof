#!/bin/bash
# batch12.sh <parallel> <run>.. : each run is a process of its own, so nothing an agent kills can take the others along
N=$1; shift; cd "$(dirname "$0")"; export PYTHONUTF8=1 R12_RUNS; PYTHON="${LIVE_PYTHON:-python}"; export PYTHON
R12_RUNS=$("$PYTHON" -c "from common import RUNS;RUNS.mkdir(parents=True,exist_ok=True);print(RUNS.as_posix())" | tr -d '\r')
rm -f "$R12_RUNS/stop"; "$PYTHON" user12.py & U=$!; sleep 1
printf '%s\n' "$@" | xargs -P "$N" -I{} bash -c '[ -f "$R12_RUNS/{}/out.json" ] || { "$PYTHON" run12.py prep {} && bash "$R12_RUNS/{}/go.sh"; "$PYTHON" run12.py done {}; }'
touch "$R12_RUNS/stop"; wait $U
