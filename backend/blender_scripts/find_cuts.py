"""Runs inside Blender: finds camera cuts in a sequence of frames.

A cut is where one frame is completely different from the next. RIFE would
blend across a cut and invent a smeared "morph" frame, so the backend puts a
real frame there instead.

Started by the backend as:  blender -b --python find_cuts.py -- <job.json>
"""

import json
import sys

import bpy
import numpy as np

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))


def thumbnail(path):
    """Small (1/8 size) RGB copy of a frame, enough to tell shots apart."""
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        img.scale(max(1, w // 8), max(1, h // 8))
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        return px.reshape(-1, 4)[:, :3]
    finally:
        bpy.data.images.remove(img)


diffs = []
prev = thumbnail(job["files"][0])
for i, path in enumerate(job["files"][1:], 1):
    cur = thumbnail(path)
    diffs.append(float(np.abs(cur - prev).mean()) * 255)  # average change, in 0-255 brightness steps
    prev = cur
    print(f"RS CUTS {i + 1}/{len(job['files'])}", flush=True)

# A cut changes far more than normal motion: well above the typical change and at least 20 steps.
# (Tested on the pixel_hair intro: its 4 real cuts were 34-56 steps, the fastest normal motion about 15.)
median = float(np.median(diffs)) if diffs else 0.0
cuts = [i for i, d in enumerate(diffs) if d > max(20.0, 3 * median)]  # i = cut between frame i and i+1

with open(job["output"], "w", encoding="utf-8") as f:
    json.dump({"count": len(job["files"]), "cuts": cuts, "median": round(median, 2),
               "diffs": [round(d, 2) for d in diffs]}, f)
print(f"RS CUTS FOUND {len(cuts)}", flush=True)
