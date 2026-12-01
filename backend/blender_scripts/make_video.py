"""Runs inside Blender: joins PNG frames into an MP4 (H.264) with the video editor.

The frames are already final images, so colors are passed through unchanged.
Started by the backend as:  blender -b --python make_video.py -- <job.json>
job.json: frames_dir, files, fps, fps_base, output, quality, and optionally an export size:
    width, height  video size (default: the frames' own size)
    fit            how frames of another shape fill it: "crop" (fill, cut the edges),
                   "blur" (whole picture over a blurred copy), "bars" (whole picture, black bars)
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
width, height = job.get("width") or first.size[0], job.get("height") or first.size[1]
bpy.data.images.remove(first)

render = scene.render
# Set the video size BEFORE adding strips: Blender works out fit/fill scaling when a strip is added,
# against the size at that moment. (H.264 needs even sizes: drop one pixel if needed.)
render.resolution_x, render.resolution_y, render.resolution_percentage = width - width % 2, height - height % 2, 100

editor = scene.sequence_editor_create()


def add_frames(name, channel, fit_method):
    strip = editor.strips.new_image(name=name, filepath=os.path.join(folder, files[0]), channel=channel,
                                    frame_start=1, fit_method=fit_method)
    for file in files[1:]:
        strip.elements.append(file)
    return strip


fit = job.get("fit") or "none"
if fit == "crop":
    add_frames("frames", 1, "FILL")
elif fit == "blur":
    background = add_frames("background", 1, "FILL")
    blur = editor.strips.new_effect(name="blur", type="GAUSSIAN_BLUR", channel=2, frame_start=1,
                                    length=len(files), input1=background)
    blur.size_x = blur.size_y = round(min(width, height) * 0.05)
    dim = blur.modifiers.new(name="dim", type="BRIGHT_CONTRAST")
    dim.bright = -12  # a little darker, so the real picture stands out
    add_frames("frames", 3, "FIT").blend_type = "ALPHA_OVER"
else:  # "bars", or "none" when the shape already matches
    add_frames("frames", 1, "FIT")

render.fps, render.fps_base = job["fps"], job.get("fps_base", 1.0)
render.dither_intensity = 0  # don't add noise to frames that are already 8-bit
scene.frame_start, scene.frame_end = 1, len(files)
scene.view_settings.view_transform = "Standard"  # frames already have the scene's look baked in
scene.view_settings.look = "None"

image = render.image_settings
if hasattr(image, "media_type"):
    image.media_type = "VIDEO"
image.file_format = "FFMPEG"
image.color_mode = "RGB"  # black (not transparent) where bars leave the picture empty
render.ffmpeg.format = "MPEG4"
render.ffmpeg.codec = "H264"
render.ffmpeg.constant_rate_factor = job["quality"]
render.ffmpeg.ffmpeg_preset = "GOOD"
render.ffmpeg.audio_codec = "NONE"
render.use_file_extension = False
render.filepath = job["output"]

bpy.ops.render.render(animation=True)
print("RS VIDEO DONE", flush=True)
