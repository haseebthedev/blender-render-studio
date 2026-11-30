"""Native Windows file/folder pickers.

Browsers can't hand a web page the full path of a local file, so the backend opens the
normal Windows dialog instead. It runs in a separate Python process so it gets its own
window (kept on top of the browser) without touching the web server's threads.
"""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = r"""
import json, sys, tkinter as tk
from tkinter import filedialog
a = json.loads(sys.argv[1])
root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)
root.update()
if a["kind"] == "folder":
    path = filedialog.askdirectory(parent=root, title=a["title"], initialdir=a["initial"], mustexist=False)
else:
    path = filedialog.askopenfilename(parent=root, title=a["title"], initialdir=a["initial"], filetypes=a["types"])
print("PICKED " + json.dumps(path or None))
"""

FILE_TYPES = {
    "blend": [["Blender files", "*.blend"], ["All files", "*.*"]],
    "exe": [["Programs", "*.exe"], ["All files", "*.*"]],
}


def _initial_dir(initial: str | None) -> str | None:
    if not initial:
        return None
    p = Path(initial)
    while p != p.parent and not p.is_dir():
        p = p.parent
    return str(p) if p.is_dir() else None


def pick(kind: str, title: str, initial: str | None = None) -> str | None:
    """kind: 'blend', 'exe' or 'folder'. Returns the chosen path, or None if cancelled."""
    args = {"kind": kind, "title": title, "initial": _initial_dir(initial), "types": FILE_TYPES.get(kind, [])}
    out = subprocess.run([sys.executable, "-c", SCRIPT, json.dumps(args)],
                         capture_output=True, text=True, timeout=3600)
    for line in out.stdout.splitlines():
        if line.startswith("PICKED "):
            path = json.loads(line[len("PICKED "):])
            return str(Path(path)) if path else None
    raise RuntimeError(f"The file dialog failed to open: {out.stderr.strip()[-300:]}")
