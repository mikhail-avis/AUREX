"""Bound the deterministic scanner repair to its code and Python toolchain."""
import hashlib
import os
from pathlib import Path
import stat
import sys

from . import core
from .engineering import _encode, _sha

RECIPE = "research-lf-v2"
INTERPRETER = Path(r"C:\AI\AUREX\.venv\Scripts\python.exe")
PACKAGE = Path(__file__).parent


def checked(path):
    try:
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024
                or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
            raise core.Denied("Linked build input")
        return info
    except OSError:
        raise core.Denied("Missing build input") from None


def read_file(path, limit=12000):
    """Read a bounded regular file after its ancestor directories have been checked."""
    info = checked(path)
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise core.Denied("Invalid build input")
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
        if (not os.path.samestat(info, after) or not os.path.samestat(after, checked(path))
                or info.st_size != len(raw) or info.st_mtime_ns != after.st_mtime_ns):
            raise core.Denied("Unstable build input")
        return raw
    except OSError:
        raise core.Denied("Unavailable build input") from None


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def environment():
    if Path(sys.executable) != INTERPRETER:
        raise core.Denied("Unexpected AUREX interpreter")
    for parent in INTERPRETER.parents:
        checked(parent)
    return dict(interpreter=str(INTERPRETER),
                interpreter_sha256=digest(read_file(INTERPRETER, 16000000)),
                venv_config_sha256=digest(read_file(INTERPRETER.parents[1] / "pyvenv.cfg", 65536)))


def toolchain():
    for parent in (PACKAGE, *PACKAGE.parents):
        checked(parent)
    modules = ("build_identity.py", "nexus_investigation.py", "capabilities.py",
               "engineering.py", "stage_evidence.py")
    return dict(recipe=RECIPE, implementation=sys.implementation.name,
                version=sys.version, platform=sys.platform, optimize=sys.flags.optimize,
                modules={name: digest(read_file(PACKAGE / name)) for name in modules},
                environment=environment())


def inputs(spec, observed):
    return dict(version=spec.version, expected=dict(spec.sources), observed=observed,
                toolchain=_sha(_encode(toolchain())))
