"""Reads facts from a .blend file (frames, FPS, resolution, cameras) and checks it for problems,
by asking Blender in the background. Also saves repaired copies."""

import json
import subprocess
import tempfile
import threading
from pathlib import Path

from .config import BLENDER_SCRIPTS

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_cache: dict[tuple, dict] = {}
_lock = threading.Lock()


class BlendError(Exception):
    pass


def inspect_blend(path: str, blender_exe: str) -> dict:
    file = Path(path)
    if file.suffix.lower() != ".blend" or not file.is_file():
        raise BlendError(f"Not a .blend file: {path}")
    if not blender_exe or not Path(blender_exe).is_file():
        raise BlendError("Blender wasn't found. Set its location in Settings.")
    st = file.stat()
    key = (str(file.resolve()).lower(), st.st_mtime_ns, st.st_size, blender_exe.lower())
    with _lock:
        if key in _cache:
            return _cache[key]

    try:
        out = subprocess.run(
            [blender_exe, "-b", "--factory-startup", str(file), "--python", str(BLENDER_SCRIPTS / "inspect_blend.py")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise BlendError("Blender took more than 5 minutes to open this file.") from None

    info = None
    for line in out.stdout.splitlines():
        if line.startswith("RS_INFO "):
            info = json.loads(line[len("RS_INFO "):])
    if info is None:
        tail = "\n".join((out.stdout + out.stderr).strip().splitlines()[-12:])
        raise BlendError(f"Blender couldn't read this file (exit code {out.returncode}).\n{tail}")

    info["path"] = str(file)
    with _lock:
        _cache[key] = info
    return info


def check_errors(info: dict) -> list[dict]:
    """Problems that will make a render crash or fail."""
    return [c for c in info.get("checks", []) if c["level"] == "error"]


def _repaired_path(file: Path) -> Path:
    stem = file.stem if file.stem.endswith("_repaired") else f"{file.stem}_repaired"
    path = file.with_name(f"{stem}.blend")
    n = 2
    while path.exists():
        path = file.with_name(f"{stem} ({n}).blend")
        n += 1
    return path


def repair_blend(path: str, blender_exe: str, search_dir: str | None = None) -> dict:
    """Saves a repaired copy next to the original (never overwrites anything) and checks the copy.
    Fixes broken meshes, and relinks missing files found in `search_dir` (with subfolders)."""
    file = Path(path)
    inspect_blend(path, blender_exe)  # same validation and error messages as reading the file
    if search_dir and not Path(search_dir).is_dir():
        raise BlendError(f"Folder not found: {search_dir}")
    output = _repaired_path(file)
    with tempfile.TemporaryDirectory() as tmp:
        job = Path(tmp) / "repair.json"
        job.write_text(json.dumps({"output": str(output), "search_dir": search_dir or None}), encoding="utf-8")
        try:
            out = subprocess.run(
                [blender_exe, "-b", "--factory-startup", str(file), "--python",
                 str(BLENDER_SCRIPTS / "repair_blend.py"), "--", str(job)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            raise BlendError("Repair took more than 30 minutes and was stopped.") from None
    result = None
    for line in out.stdout.splitlines():
        if line.startswith("RS_REPAIR "):
            result = json.loads(line[len("RS_REPAIR "):])
    if result is None or not output.is_file():
        tail = "\n".join((out.stdout + out.stderr).strip().splitlines()[-12:])
        raise BlendError(f"Repair failed (exit code {out.returncode}).\n{tail}")
    return {"output": str(output), "result": result, "info": inspect_blend(str(output), blender_exe)}
