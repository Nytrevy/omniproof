"""What exists only on Windows (job objects). In a file of its own because the repository's own contract accepts no skipped
test in the main suite; CI runs this file on its Windows jobs."""
import pytest

from conftest import contract


# ------------------------------------------------------------------ a runaway command cannot take the machine down
@pytest.mark.skipif(__import__("sys").platform != "win32", reason="the memory cap uses Windows job objects")
def test_memory_cap_turns_a_runaway_test_into_a_failure(project):
    ws = project({"hog.py": "xs = []\ntry:\n    while True:\n        xs.append(bytearray(8_000_000))\n"
                            "except MemoryError:\n    n = len(xs)\n    del xs\n    print('stopped', n * 8 < 420)\n"}, contract([]))
    ws.runner.cfg = {**ws.runner.cfg, "limits": {**ws.runner.cfg["limits"], "max_memory_mb": 400}}
    r = ws.runner.run(["python", "hog.py"], timeout=60)
    assert r.exit_code == 0 and "stopped True" in r.stdout


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="the memory cap uses Windows job objects")
def test_processes_left_behind_end_with_the_command(project):
    import time
    ws = project({"late.py": "import time, pathlib\ntime.sleep(4)\npathlib.Path('late.txt').write_text('x')\n",
                  "go.py": "import subprocess, sys\nsubprocess.Popen([sys.executable, 'late.py'])\n"}, contract([]))
    assert ws.runner.run(["python", "go.py"], timeout=60).exit_code == 0
    time.sleep(5)
    assert not (ws.root / "late.txt").exists()
