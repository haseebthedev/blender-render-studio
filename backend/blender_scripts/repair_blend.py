"""Runs inside Blender: saves a repaired COPY of a .blend file. The original is never changed.

Started by the backend as:  blender -b <file.blend> --python repair_blend.py -- <job.json>
job.json: {"output": path of the copy, "search_dir": folder to look for missing files in, or null}
Prints one line:  RS_REPAIR {json}
"""

import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checks  # noqa: E402

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
result = {"meshes": [], "relinked": [], "still_missing": []}

# 1. Broken meshes: Blender's own validate() removes faces/edges that point to missing points.
for item in checks.broken_meshes():
    me = bpy.data.meshes[item["mesh"]]
    faces_before = len(me.polygons)
    me.validate(verbose=False)
    result["meshes"].append({**item, "faces_before": faces_before, "faces_after": len(me.polygons),
                             "fixed": not checks.mesh_problems(me)})

# 2. Missing files: let Blender search a folder (and its subfolders) by file name.
before = checks.missing_files()
if job.get("search_dir") and before:
    bpy.ops.file.find_missing_files(directory=job["search_dir"], find_all=False)
    after = checks.missing_files()
    still = {(m["kind"], m["name"]) for m in after}
    result["relinked"] = [m for m in before if (m["kind"], m["name"]) not in still]
    result["still_missing"] = after
else:
    result["still_missing"] = before

bpy.ops.wm.save_as_mainfile(filepath=job["output"], copy=True)
print("RS_REPAIR " + json.dumps(result), flush=True)
