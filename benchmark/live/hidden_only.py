"""Run only a task's hidden tests on a temporary copy of a project (fast validation)."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
task, project = Path(sys.argv[1]), Path(sys.argv[2])
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "p"
    shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".omniproof", "__pycache__", ".pytest_cache"))
    shutil.copytree(task / "hidden", copy / "_hidden")
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "_hidden"], cwd=copy, capture_output=True, text=True)
    print("PASS" if r.returncode == 0 else "FAIL", (r.stdout.strip().splitlines() or [""])[-1][:200])
