"""Read-only correspondence with the fixed AUREX Windows gateway snapshot v2."""
import os
from pathlib import Path
import re
import stat

from . import build_identity as build, core
from .engineering import _encode, _sha

TARGET = "src/aurex/research_operation.py"
ROOT = Path(__file__).parents[2]
SNAPSHOT_FILE_LIMIT = 262144
RESULT_FIELDS = {"status", "exit_code", "tests_run", "failures", "errors", "skipped",
                 "expected_failures", "unexpected_successes", "manifest_sha256",
                 "approval_consumed", "sandboxed", "ownership_generation"}


def require(ok):
    if not ok:
        raise core.Denied("Invalid or mismatched fixed candidate test receipt")


def _walk_error(exc):
    raise core.Denied("Incomplete candidate snapshot") from exc


def manifest(candidate):
    """Substitute only the bounded candidate. Never write it or run a test."""
    require(type(candidate) is bytes and 0 < len(candidate) <= 12000)
    for parent in (ROOT, *ROOT.parents, ROOT / "src"):
        require(stat.S_ISDIR(build.checked(parent).st_mode))
    files = {}
    seen = set()
    total = 0
    for prefix in ("src/aurex", "tests"):
        root = ROOT / prefix
        require(stat.S_ISDIR(build.checked(root).st_mode))
        for folder, dirs, names in os.walk(root, followlinks=False, onerror=_walk_error):
            base = Path(folder)
            for name in list(dirs):
                require(stat.S_ISDIR(build.checked(base / name).st_mode))
                if name == "__pycache__":
                    dirs.remove(name)
            for name in names:
                path = base / name
                if path.suffix != ".py":
                    continue
                rel = path.relative_to(ROOT).as_posix()
                require(rel.casefold() not in seen and len(files) < 160)
                seen.add(rel.casefold())
                data = build.read_file(path, SNAPSHOT_FILE_LIMIT)
                if rel == TARGET:
                    data = candidate
                total += len(data)
                require(total <= 1500000)
                files[rel] = dict(path=rel, bytes=len(data), sha256=build.digest(data))
    require(TARGET in files and "src/aurex/__init__.py" in files
            and any(p.startswith("tests/test_") for p in files))
    return _sha(_encode(dict(schema="aurex-test-snapshot-v2", **build.environment(),
                             files=[files[p] for p in sorted(files)])))


def validate(data, candidate):
    require(type(data) is dict and set(data) == {"receipt", "duration_ns"}
            and type(data["duration_ns"]) is int and 0 < data["duration_ns"] <= 86400 * 10**9)
    result = data["receipt"]
    require(type(result) is dict and set(result) == RESULT_FIELDS)
    require(result["approval_consumed"] is True and result["sandboxed"] is False
            and result["status"] == "passed" and type(result["tests_run"]) is int
            and 0 < result["tests_run"] <= 10000
            and type(result["ownership_generation"]) is str
            and re.fullmatch("[0-9a-f]{32}", result["ownership_generation"]))
    for field in ("exit_code", "expected_failures", "unexpected_successes"):
        require(type(result[field]) is int and result[field] == 0)
    for field in ("failures", "errors", "skipped"):
        require(result[field] == [])
    require(result["manifest_sha256"] == manifest(candidate))
