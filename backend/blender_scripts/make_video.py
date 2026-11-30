"""Runs inside Blender: joins PNG frames into an MP4 (H.264) with the video editor.

The frames are already final images, so colors are passed through unchanged.
Started by the backend as:  blender -b --python make_video.py -- <job.json>
Prints "Video append frame N" for every frame written (used for progress).
"""

import json
import os
import sys

import bpy

job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
folder, files = job["frames_dir"], job["files"]
scene = bpy.context.scene

first = bpy.data.images.load(os.path.join(folder, files[0]))
width, height = first.size
bpy.data.images.remove(first)

editor = scene.sequence_editor_create()
strip = editor.strips.new_image(name="frames", filepath=os.path.join(folder, files[0]), channel=1, frame_start=1)
for name in files[1:]:
    strip.elements.append(name)

render = scene.render
# H.264 needs even sizes: drop one pixel if needed (the strip is scaled to fit, invisible difference)
render.resolution_x, render.resolution_y, render.resolution_percentage = width - width % 2, height - height % 2, 100
render.fps, render.fps_base = job["fps"], job.get("fps_base", 1.0)
render.dither_intensity = 0  # don't add noise to frames that are already 8-bit
scene.frame_start, scene.frame_end = 1, len(files)
scene.view_settings.view_transform = "Standard"  # frames already have the scene's look baked in
scene.view_settings.look = "None"

image = render.image_settings
if hasattr(image, "media_type"):
    image.media_type = "VIDEO"
image.file_format = "FFMPEG"
render.ffmpeg.format = "MPEG4"
render.ffmpeg.codec = "H264"
render.ffmpeg.constant_rate_factor = job["quality"]
render.ffmpeg.ffmpeg_preset = "GOOD"
render.ffmpeg.audio_codec = "NONE"
render.use_file_extension = False
render.filepath = job["output"]

bpy.ops.render.render(animation=True)
print("RS VIDEO DONE", flush=True)
