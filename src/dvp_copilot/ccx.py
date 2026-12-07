"""Run CalculiX ccx on a deck and return the ASCII result files."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


class CcxError(RuntimeError):
    pass


# PrePoMax ships ccx under <install>/Solver; it is usually unzipped to Downloads or Program Files.
_PREPOMAX_GLOBS = ["PrePoMax*/Solver/ccx*.exe", "PrePoMax*/PrePoMax*/Solver/ccx*.exe"]


def find_ccx(search_dirs: list[Path] | None = None) -> str | None:
    """CCX_PATH wins, else ``ccx`` on PATH, else a PrePoMax install in Downloads, Program Files or home."""
    path = os.environ.get("CCX_PATH")
    if path:
        return path if Path(path).is_file() else None
    if exe := shutil.which("ccx"):
        return exe
    dirs = search_dirs if search_dirs is not None else [
        Path.home() / "Downloads", Path(os.environ.get("ProgramFiles", "C:/Program Files")), Path.home()]  # fmt: skip
    for d in dirs:
        for pattern in _PREPOMAX_GLOBS:
            if hits := sorted(d.glob(pattern), reverse=True):  # newest version name first
                return str(hits[0])
    return None


@dataclass
class CcxRun:
    inp: Path
    frd: Path
    dat: Path
    log: Path
    seconds: float


def run_ccx(inp: Path, timeout: float = 120) -> CcxRun:
    """Solve ``inp`` in its own folder. Raises CcxError with the log tail on failure."""
    exe = find_ccx()
    if exe is None:
        raise CcxError(
            r"CalculiX not found. Set CCX_PATH to ccx.exe (for PrePoMax: <PrePoMax folder>\Solver\ccx_dynamic.exe), "
            "put ccx on PATH, or install PrePoMax under Downloads or Program Files"
        )
    inp = Path(inp).resolve()
    job = inp.with_suffix("")
    log = job.with_suffix(".log")
    t0 = time.perf_counter()
    with log.open("w") as fh:
        proc = subprocess.run(
            [exe, "-i", job.name],
            check=False,
            cwd=inp.parent,
            stdout=fh,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    seconds = time.perf_counter() - t0
    frd, dat = job.with_suffix(".frd"), job.with_suffix(".dat")
    text = log.read_text(errors="replace")
    if proc.returncode != 0 or "*ERROR" in text or not frd.exists():
        tail = "\n".join(text.splitlines()[-15:])
        raise CcxError(f"ccx failed (exit {proc.returncode}) on {inp.name}:\n{tail}")
    return CcxRun(inp=inp, frd=frd, dat=dat, log=log, seconds=seconds)


def is_ascii(path: Path) -> bool:
    """True if the file is plain ASCII text (HyperView needs ASCII .frd, not binary)."""
    data = Path(path).read_bytes()
    return data.isascii() and b"\x00" not in data
