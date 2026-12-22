"""The project as it was when the user asked: `init` keeps a copy, so a late `start` can still prove "red before the work".

In long live runs agents investigated, fixed the code and only then ran `start`: the new tests already passed, `start`
refused (rightly) and the run ended without a verdict, or the agent improvised a copy of the old code. The engine now has
its own copy. Its digest is in the hash-chained ledger, so a copy edited afterwards is refused.

Only what `workspace.ignore` lets through is saved, inside `.omniproof/` (git-ignored). Nothing leaves the machine.
"""
from __future__ import annotations

import os
import re
import zipfile
from fnmatch import fnmatchcase
from pathlib import Path

from . import guard, regression
from .util import sha256_file, sha256_text

NAME = "original.zip"
MAX_FILE = 5_000_000
MAX_TOTAL = 100_000_000
SECRET = re.compile(r"(?i)(^|/)(\.env[^/]*|id_[rd]sa[^/]*|[^/]*\.(pem|key|pfx|p12))$")  # never duplicated


def _left_out(rel: str, size: int) -> bool:
    return size > MAX_FILE or bool(SECRET.search(rel))


def save(root: Path, config: dict, dest: Path) -> dict | None:
    """Write dest/original.zip. None when the project is too large: then `start` has to come before the work, as before."""
    files = [root / rel for rel in regression.file_hashes(root, config)]
    try:
        if sum(p.stat().st_size for p in files) > MAX_TOTAL:
            return None
        dest.mkdir(parents=True, exist_ok=True)
        tmp = dest / (NAME + ".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
            for p in files:
                rel = p.relative_to(root).as_posix()
                if not _left_out(rel, p.stat().st_size):
                    z.write(p, rel)
        os.replace(tmp, dest / NAME)
    except OSError:
        return None
    return {"sha256": sha256_file(dest / NAME), "files": len(files)}


class Original:
    """The saved copy, or nothing (`ok` False) if it is missing, damaged or not the one the ledger recorded."""

    def __init__(self, path: Path, digest: str | None):
        self.path, self.ok, self.names = path, False, {}
        try:
            if digest and path.is_file() and sha256_file(path) == digest:
                with zipfile.ZipFile(path) as z:
                    self.names = {i.filename: i for i in z.infolist()}
                self.ok = True
        except (OSError, zipfile.BadZipFile):
            pass

    def changed(self, root: Path) -> list[str]:
        """Saved files that are different or gone now."""
        out = []
        with zipfile.ZipFile(self.path) as z:
            for rel, info in self.names.items():
                p = root / rel
                try:
                    if p.stat().st_size != info.file_size or p.read_bytes() != z.read(rel):
                        out.append(rel)
                except OSError:
                    out.append(rel)
        return sorted(out)

    def weakened_tests(self, root: Path, allowed=()) -> list[str]:
        """What existing tests lost since the copy was made: assertions, expected values, parametrize rows, whole tests
        (additions are fine). The comparison is the one of the light mode, guard.py."""
        files = [f for f in self.changed(root) if guard.is_test_file(f)]
        out = []
        if files:
            with zipfile.ZipFile(self.path) as z:
                for rel in files:
                    old = z.read(rel).decode("utf-8-sig", "surrogateescape").replace("\r\n", "\n")
                    out += [k for k, aliases in regression.lost_units(rel, old, guard.read(root / rel))
                            if not any(fnmatchcase(a, str(pat)) for pat in allowed for a in aliases)]
        return sorted(out)

    def rebuild(self, root: Path, config: dict, dest: Path, keep) -> list[str]:
        """The original project in `dest`, plus today's version of the files `keep(rel)` accepts (the new tests).
        Returns the new files that were left out."""
        with zipfile.ZipFile(self.path) as z:
            z.extractall(dest)  # names were written by save(); extractall drops absolute paths and ".."
        left = []
        for rel in regression.file_hashes(root, config):
            src, new = root / rel, rel not in self.names
            if keep(rel) or (new and _left_out(rel, src.stat().st_size)):
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                (dest / rel).write_bytes(src.read_bytes())
            elif new:
                left.append(rel)
        nm = root / "node_modules"
        if nm.is_dir() and not (dest / "node_modules").exists():
            try:
                os.symlink(nm, dest / "node_modules", target_is_directory=True)
            except OSError:
                pass
        return left


def task_id(task: str) -> str:
    return sha256_text(" ".join(task.split()))
