"""Runs inside Blender: prints the facts about a .blend file that the app shows and needs,
plus the file check (see checks.py). Read-only.

Started by the backend as:  blender -b <file.blend> --python inspect_blend.py
Prints one line:  RS_INFO {json}
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks  # noqa: E402

scene = bpy.context.scene
render = scene.render

markers = sorted((m.frame, m.camera.name) for m in scene.timeline_markers if m.camera)
camera_cuts = [frame for (frame, cam), (_, prev_cam) in zip(markers[1:], markers) if cam != prev_cam]

info = {
    "blender_version": bpy.app.version_string,
    "scene": scene.name,
    "frame_start": scene.frame_start,
    "frame_end": scene.frame_end,
    "frame_step": scene.frame_step,
    "fps": render.fps,
    "fps_base": render.fps_base,
    "resolution_x": render.resolution_x,
    "resolution_y": render.resolution_y,
    "resolution_percent": render.resolution_percentage,
    "engine": render.engine,
    "eevee_samples": getattr(scene.eevee, "taa_render_samples", None),
    "cycles_samples": getattr(getattr(scene, "cycles", None), "samples", None),
    "camera": scene.camera.name if scene.camera else None,
    "cameras": sorted({cam for _, cam in markers} | ({scene.camera.name} if scene.camera else set())),
    "camera_cuts": camera_cuts,  # frames where the active camera switches
    "objects": len(scene.objects),
    "output_path": render.filepath,
    "file_version": ".".join(str(n) for n in bpy.data.version[:2]),
    "checks": checks.run_all(scene),
}
print("RS_INFO " + json.dumps(info), flush=True)
