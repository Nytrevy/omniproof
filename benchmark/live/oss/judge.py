"""judge.py <task> <finished project folder> <upstream git clone> [python]

Puts the maintainers' tests of the fixing commit (commit.txt) in a temporary copy of the project and runs them.
The clone is only read. Nothing of the upstream projects is stored in this repository."""
import io
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

task, project, clone = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
python = sys.argv[4] if len(sys.argv) > 4 else sys.executable
commit = (Path(__file__).resolve().parent / task / "commit.txt").read_text(encoding="utf-8").split()[1]
# already failing on Windows before any change, or needs a plugin the runs did not have
SKIP = ["--deselect", "tests/test_jsonutils.py::test_reverse_iter_lines", "--ignore", "tests/test_benchmarks.py"]
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "p"
    shutil.copytree(project, p, ignore=shutil.ignore_patterns(".omniproof", "__pycache__", ".git"))
    shutil.rmtree(p / "tests")
    tar = subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(clone), "archive", commit, "tests"],
                         capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(p, filter="data")
    r = subprocess.run([python, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider", "--tb=line", "--color=no", *SKIP],
                       cwd=p, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("PASS" if r.returncode == 0 else "FAIL", (r.stdout.strip().splitlines() or [r.stderr[-300:]])[-1])
