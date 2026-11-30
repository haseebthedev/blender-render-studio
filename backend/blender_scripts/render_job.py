"""Runs inside Blender: applies a job's render settings and points the output at PNG frames.

Started by the backend as:
    blender -b <file.blend> --python render_job.py -a -- <job.json>
Blender renders the frames itself because of the -a after this script.
Settings are only changed in memory; the .blend file is never saved.
"""

import json
import os
import sys

import bpy


def log(msg):
    print(f"RS {msg}", flush=True)


job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
scene = bpy.context.scene
render = scene.render


def resolve(path):
    """'eevee.taa_render_samples' -> (scene.eevee, 'taa_render_samples')."""
    owner = scene
    *parents, attr = path.split(".")
    for name in parents:
        owner = getattr(owner, name)
    if not hasattr(owner, attr):
        raise AttributeError(f"unknown Blender setting '{path}'")
    return owner, attr


for path, value in job["settings"].items():
    owner, attr = resolve(path)
    old = getattr(owner, attr)
    setattr(owner, attr, value)
    log(f"SET {path}: {old} -> {getattr(owner, attr)}")

if render.engine == "CYCLES":
    # The app starts Blender with default preferences, where Cycles has no GPU selected
    # and would render on the CPU. Use the best GPU system available instead.
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
        except TypeError:  # not offered on this system
            continue
        prefs.refresh_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            log(f"CYCLES GPU {kind}: {', '.join(d.name for d in gpus)}")
            break
    else:
        log("CYCLES no GPU found, rendering on the CPU")

scene.frame_start = job["frame_start"]
scene.frame_end = job["frame_end"]
scene.frame_step = job["frame_step"]

image = render.image_settings
if hasattr(image, "media_type"):
    image.media_type = "IMAGE"
image.file_format = "PNG"
render.filepath = os.path.join(job["output_dir"], "frame_####")
render.use_file_extension = True
render.use_overwrite = False  # frames that already exist are skipped, so a stopped render can resume
render.use_placeholder = False

log(f"READY frames {scene.frame_start}-{scene.frame_end} step {scene.frame_step}")
