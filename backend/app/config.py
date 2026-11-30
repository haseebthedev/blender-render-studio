"""Where things live on disk, and the user's app settings (data/settings.json)."""

import re
import threading
from pathlib import Path

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
BLENDER_SCRIPTS = ROOT / "backend" / "blender_scripts"
TOOLS = ROOT / "tools"
REALESRGAN = TOOLS / "realesrgan" / "realesrgan-ncnn-vulkan.exe"
RIFE = TOOLS / "rife" / "rife-ncnn-vulkan.exe"
RIFE_MODEL = "rife-v4.6"
DATA = ROOT / "data"
JOBS_DIR = DATA / "jobs"
SETTINGS_FILE = DATA / "settings.json"
TEMPLATES_FILE = DATA / "templates.json"
FRONTEND_DIST = ROOT / "frontend" / "dist"

_lock = threading.Lock()


class AppSettings(BaseModel):
    blender_exe: str = ""
    work_dir: str = str(DATA / "work")  # temporary frames go here while a job runs
    default_output_dir: str = str(Path.home() / "Videos" / "Render Studio")


def detect_blender() -> str:
    """Newest Blender in the standard install folder, or '' if none."""
    found = []
    for exe in Path(r"C:\Program Files\Blender Foundation").glob("Blender */blender.exe"):
        m = re.search(r"(\d+)\.(\d+)", exe.parent.name)
        if m:
            found.append(((int(m[1]), int(m[2])), str(exe)))
    return max(found)[1] if found else ""


def load_settings() -> AppSettings:
    with _lock:
        settings = AppSettings()
        if SETTINGS_FILE.exists():
            settings = AppSettings.model_validate_json(SETTINGS_FILE.read_text(encoding="utf-8"))
    if not settings.blender_exe or not Path(settings.blender_exe).exists():
        settings.blender_exe = detect_blender() or settings.blender_exe
    return settings


def save_settings(settings: AppSettings) -> None:
    with _lock:
        DATA.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
