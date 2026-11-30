"""File checks that run inside Blender (used by inspect_blend.py and repair_blend.py). Read-only.

Each problem found is a dict:
    id     short name
    level  "error"   = the render will crash or fail
           "warning" = the render works but comes out wrong
           "info"    = good to know
    title, detail, items (what's affected), how (what to do),
    fix    "repair" (Repair fixes it), "relink" (Repair can search a folder), or None
"""

import os

import bpy
import numpy as np

MAX_ITEMS = 50  # keep the report small for huge files


def mesh_problems(me) -> list[str]:
    """Faces or edges pointing at points that don't exist. Blender crashes drawing or rendering these."""
    problems = []
    nv, ne, nl, nf = len(me.vertices), len(me.edges), len(me.loops), len(me.polygons)
    if nl:
        corners = np.empty(nl, np.int32)
        me.loops.foreach_get("vertex_index", corners)
        if corners.min() < 0 or corners.max() >= nv:
            problems.append("faces point to missing points")
    if ne:
        edges = np.empty(ne * 2, np.int32)
        me.edges.foreach_get("vertices", edges)
        if edges.min() < 0 or edges.max() >= nv:
            problems.append("edges point to missing points")
    if nf:
        start = np.empty(nf, np.int32)
        size = np.empty(nf, np.int32)
        me.polygons.foreach_get("loop_start", start)
        me.polygons.foreach_get("loop_total", size)
        if start.min() < 0 or (start + size).max() > nl or size.min() < 3:
            problems.append("the face list is broken")
    return problems


def broken_meshes() -> list[dict]:
    found = []
    for me in bpy.data.meshes:
        if not me.users or me.library:  # linked meshes belong to another file
            continue
        problems = mesh_problems(me)
        if problems:
            objects = [o.name for o in bpy.data.objects if o.data == me]
            found.append({"mesh": me.name, "objects": objects, "problems": problems})
    return found


def missing_files() -> list[dict]:
    """External files the scene uses that don't exist on this PC."""
    found = []

    def check(kind, idb, path):
        if not path or path.startswith("<") or not idb.users:
            return
        if not os.path.exists(bpy.path.abspath(path, library=idb.library)):
            found.append({"kind": kind, "name": idb.name, "path": path})

    for im in bpy.data.images:
        if im.source in {"FILE", "SEQUENCE", "MOVIE", "TILED"} and not im.packed_file:
            check("texture", im, im.filepath)
    for s in bpy.data.sounds:
        if not s.packed_file:
            check("audio", s, s.filepath)
    for f in bpy.data.fonts:
        if not f.packed_file:
            check("font", f, f.filepath)
    for c in bpy.data.movieclips:
        check("video", c, c.filepath)
    for c in bpy.data.cache_files:
        check("cache", c, c.filepath)
    for v in bpy.data.volumes:
        if not v.packed_file:
            check("volume", v, v.filepath)
    return found


def missing_linked() -> list[str]:
    """Data linked from other .blend files that didn't load (checks the data itself, not just the
    old path: Blender finds its own built-in asset libraries even when the saved path is from another PC)."""
    collections = (bpy.data.objects, bpy.data.collections, bpy.data.meshes, bpy.data.materials,
                   bpy.data.node_groups, bpy.data.images, bpy.data.actions, bpy.data.worlds)
    return [f"{type(i).__name__} '{i.name}' from {i.library.filepath if i.library else '?'}"
            for coll in collections for i in coll if i.is_missing]


def scripted_drivers() -> list[str]:
    found = []
    collections = (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.shape_keys, bpy.data.armatures,
                   bpy.data.node_groups, bpy.data.cameras, bpy.data.lights, bpy.data.worlds, bpy.data.scenes)
    for coll in collections:
        for idb in coll:
            for holder in (idb, getattr(idb, "node_tree", None)):
                anim = getattr(holder, "animation_data", None) if holder else None
                for fc in (anim.drivers if anim else []):
                    if fc.driver.type == "SCRIPTED" and not fc.driver.is_simple_expression:
                        found.append(f"{idb.name}: {fc.data_path} = {fc.driver.expression}")
    return found


def _items(values: list[str]) -> list[str]:
    if len(values) <= MAX_ITEMS:
        return values
    return values[:MAX_ITEMS] + [f"... and {len(values) - MAX_ITEMS} more"]


def _v(version) -> str:
    return ".".join(str(n) for n in version[:2])


def run_all(scene) -> list[dict]:
    checks = []

    def add(id, level, title, detail, items=(), how=None, fix=None):
        checks.append({"id": id, "level": level, "title": title, "detail": detail,
                       "items": _items(list(items)), "how": how, "fix": fix})

    # Compare file versions (major, minor, file sub-version) on both sides.
    if tuple(bpy.data.version) > tuple(bpy.app.version_file):
        add("newer_version", "error",
            f"Saved with a newer Blender ({_v(bpy.data.version)}) than the one this app uses ({_v(bpy.app.version)})",
            "Parts of the file may load wrong or crash Blender.",
            how=f"Install Blender {_v(bpy.data.version)} or newer and select it in Settings.")

    broken = broken_meshes()
    if broken:
        add("broken_meshes", "error", f"{len(broken)} broken mesh{'es' if len(broken) > 1 else ''}",
            "Some faces or edges point to points that don't exist. Blender crashes when it draws or renders them.",
            [f"{', '.join(b['objects']) or b['mesh']} ({'; '.join(b['problems'])})" for b in broken],
            how="Repair removes only the broken faces, so these objects may lose some faces. "
                "Check them in Blender afterwards, or rebuild them.",
            fix="repair")

    if not scene.camera:
        add("no_camera", "error", "No active camera", "Blender can't render a scene without a camera.",
            how="In Blender, select a camera and press Ctrl+Numpad 0, or set it in Scene properties.")
    if scene.frame_end < scene.frame_start:
        add("frame_range", "error", "The frame range is backwards",
            f"The last frame ({scene.frame_end}) is before the first ({scene.frame_start}).",
            how="Fix the range in Blender's Output properties, or set the frames in the template settings.")

    missing = missing_files()
    picture = [m for m in missing if m["kind"] != "audio"]
    audio = [m for m in missing if m["kind"] == "audio"]
    if picture:
        add("missing_files", "warning", f"{len(picture)} missing file{'s' if len(picture) > 1 else ''}",
            "Missing textures render pink; missing videos, caches and volumes are left out.",
            [f"{m['kind']} '{m['name']}': {m['path']}" for m in picture],
            how="Repair can search a folder for them. In Blender: File > External Data > Find Missing Files.",
            fix="relink")

    linked = missing_linked()
    if linked:
        add("missing_linked", "warning", f"{len(linked)} linked item{'s' if len(linked) > 1 else ''} didn't load",
            "They come from other .blend files that aren't on this PC, so they're missing from the render.",
            linked, how="Copy those .blend files to this PC and relink them in Blender (Outliner > Blender File).")

    scripted = scripted_drivers()
    if scripted:
        add("scripted_drivers", "warning",
            f"{len(scripted)} animation driver{'s' if len(scripted) > 1 else ''} use Python and won't move",
            "Background renders block Python code inside files for safety, so these stay frozen.",
            scripted, how="In Blender, bake the animation (Object > Animation > Bake Action) or use simple expressions.")

    scripts = [t.name for t in bpy.data.texts if t.use_module]
    if scripts:
        add("auto_run_scripts", "warning", "Scripts in this file won't run",
            "Scripts set to run when the file opens are blocked in background renders.", scripts,
            how="If the scene depends on them, bake their results in Blender.")

    if audio:
        add("missing_audio", "info", f"{len(audio)} audio file{'s' if len(audio) > 1 else ''} missing",
            "This doesn't affect the picture. (The app doesn't add audio to videos yet.)",
            [f"'{m['name']}': {m['path']}" for m in audio],
            how="Repair can search a folder for them.", fix="relink")

    triangles = sum(len(me.loops) - 2 * len(me.polygons) for me in bpy.data.meshes if me.users)
    if triangles > 3_000_000:
        add("big_scene", "info", f"Big scene: {triangles / 1e6:.1f} million triangles (before modifiers)",
            "Large scenes can fill most of your RAM while rendering.",
            how="Close other apps (browser, games) before rendering.")
    return checks
