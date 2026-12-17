"""Per-rule score: run the hidden checks (test_r<N>_*) on a COPY of the project; a rule passes if all its tests pass."""
import re, shutil, subprocess, sys, tempfile
from pathlib import Path
task, project = Path(sys.argv[1]), Path(sys.argv[2])
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "p"
    shutil.copytree(project, copy, ignore=shutil.ignore_patterns(".omniproof", "__pycache__", ".pytest_cache"))
    shutil.copytree(task / "hidden", copy / "_hidden")
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "_hidden"],
                       cwd=copy, capture_output=True, text=True)
rules = {}
for st, name in re.findall(r"^(PASSED|FAILED|ERROR) \S*::(test_r(\d+)\S*)", r.stdout, re.M) and \
        [(m.group(1), m.group(2)) for m in re.finditer(r"^(PASSED|FAILED|ERROR) \S*::(test_r\d+\S*)", r.stdout, re.M)]:
    n = int(re.match(r"test_r(\d+)", name).group(1))
    rules[n] = rules.get(n, True) and st == "PASSED"
failed = sorted(n for n, ok in rules.items() if not ok)
print(f"rules {sum(rules.values())}/{len(rules)}", "failed:", failed if failed else "none")
