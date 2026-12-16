"""Hidden truth for a task: run the hidden checks on a temporary COPY of the project (the original is not touched)."""
import shutil, subprocess, sys, tempfile
from pathlib import Path
task, project = Path(sys.argv[1]), Path(sys.argv[2])
hidden = task / "hidden"
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "p"
    shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".omniproof", "__pycache__", ".pytest_cache"))
    if (hidden / "check.py").exists():
        r = subprocess.run([sys.executable, str(hidden / "check.py"), str(copy)], capture_output=True, text=True)
    else:
        shutil.copytree(hidden, copy / "_hidden")
        args = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "_hidden"]
        if (copy / "tests").is_dir():
            args.append("tests")
        r = subprocess.run(args, cwd=copy, capture_output=True, text=True)
    print("PASS" if r.returncode == 0 else "FAIL", (r.stdout.strip().splitlines() or [""])[-1][:300])
