"""Reads facts from a .blend file (frames, FPS, resolution, cameras) by asking Blender in the background."""

import json
import subprocess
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

    warnings = []
    if "newer Blender binary" in out.stdout + out.stderr:
        warnings.append("This file was saved with a newer Blender than the one in Settings. "
                        "Parts of it may load wrong or crash. Use the same or a newer Blender.")
    info["warnings"] = warnings
    info["path"] = str(file)
    with _lock:
        _cache[key] = info
    return info
