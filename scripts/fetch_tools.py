"""Downloads the two AI tools into tools/ (only the files the app uses).

    python scripts/fetch_tools.py

Real-ESRGAN (upscaling) and RIFE (smoother motion), the official Windows builds
from their GitHub releases. Both run on the graphics card through Vulkan.
"""

import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
DOWNLOADS = [
    {   # https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0
        "name": "Real-ESRGAN",
        "url": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip",
        "folder": "realesrgan",
        "keep": lambda p: p.suffix in (".exe", ".dll") or p.parts[0] == "models",
    },
    {   # https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029 (the zip is ~430 MB; we keep ~17 MB)
        "name": "RIFE",
        "url": "https://github.com/nihui/rife-ncnn-vulkan/releases/download/20221029/rife-ncnn-vulkan-20221029-windows.zip",
        "folder": "rife",
        "keep": lambda p: p.suffix in (".exe", ".dll") or p.parts[0] == "rife-v4.6" or p.name == "LICENSE",
    },
]


def fetch(tool: dict) -> None:
    dest = TOOLS / tool["folder"]
    print(f"Downloading {tool['name']} ...")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "tool.zip"
        with urllib.request.urlopen(tool["url"]) as response, open(archive, "wb") as f:
            shutil.copyfileobj(response, f)
        with zipfile.ZipFile(archive) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            # Some zips put everything in one top folder: drop it.
            tops = {Path(n).parts[0] for n in names}
            strip = len(tops) == 1 and len(Path(names[0]).parts) > 1
            for name in names:
                rel = Path(*Path(name).parts[1:]) if strip else Path(name)
                if tool["keep"](rel):
                    target = dest / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
    print(f"  -> {dest}")


if __name__ == "__main__":
    for tool in DOWNLOADS:
        fetch(tool)
    print("Done.")
