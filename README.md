# Render Studio

A local app for rendering Blender animations to MP4 without opening Blender, with
optional AI upscaling (Real-ESRGAN) and smoother motion (RIFE).

Pick a `.blend` file → pick a template → choose upscale / FPS → choose where the video
goes → Start. The page shows the current step, progress, time left and live GPU/RAM/CPU
usage. Jobs wait in a queue and run one at a time. Every job is kept in History, and a
stopped job can be resumed: finished frames are kept.

## Start

Double-click **`start.bat`**. The first run sets everything up (a few minutes), then the
page opens at <http://127.0.0.1:8765>. Keep the black window open while you use the app;
press Ctrl+C in it to stop.

Needs: Windows, Blender (found automatically in `C:\Program Files\Blender Foundation`),
Python 3.12+, pnpm (Node), and an NVIDIA/AMD/Intel graphics card with Vulkan.

## File check and Repair

Picking a .blend runs a quick check (a few seconds, in the same Blender launch that reads the file):

| Level | Checks |
|---|---|
| Red: the render will crash or fail | broken meshes, no active camera, backwards frame range, file saved by a newer Blender |
| Amber: renders wrong | missing textures/videos/caches, linked data that didn't load, Python drivers or scripts (blocked in background renders) |
| Info | missing audio, very big scenes |

Red problems disable Start (with a "render anyway" link). The check runs again when a queued
job starts, in case the file changed. **Repair a copy** saves `<name>_repaired.blend` next to the
original (never overwrites anything): it removes broken faces with Blender's own mesh validation and
can search a folder for missing files. The original file is never changed.

## Export presets

One render can be saved as several videos (section 4, "Export as"): As rendered, YouTube 1080p /
1440p / 4K, Shorts / Reels / TikTok (1080x1920), Instagram feed 4:5 and Instagram square. Each extra
export reuses the frames and takes about 0.05 s per frame (under a minute for 800 frames).
When a preset's shape differs from the video's, choose how the frames fill it:

| Fit | Result |
|---|---|
| Crop to fill | Fills the screen, cuts the edges (the page says how much is kept) |
| Blurred background | Whole picture over a blurred copy of itself (the usual Shorts look) |
| Black bars | Whole picture with black bars |

Files are named `<name>.mp4`, `<name>_vertical.mp4`, `<name>_youtube_4k.mp4`, ...

## Live preview

While a job runs, the "Now rendering" card shows the newest finished frame of the current step
(rendered, upscaled, smooth-motion or exported frame), refreshed every couple of seconds; it can be
hidden. Finished jobs keep one frame as their thumbnail in History.

## How a job runs

| Step | Tool | What it does |
|---|---|---|
| Render frames | Blender (background, no window) | Applies the template's settings **in memory only** (the .blend is never saved) and renders PNG frames. Cycles scenes use the GPU automatically (OptiX, then CUDA/HIP/oneAPI) |
| Upscale | Real-ESRGAN | Makes every frame 2x/3x/4x bigger and sharper |
| Smooth motion | RIFE | Creates in-between frames for a higher FPS. Camera cuts are found first, so RIFE never blends two shots into a smeared frame |
| Make the MP4s | Blender's video editor | One H.264 video per chosen export, colors passed through unchanged |
| Save the videos | | Moves the MP4s to the output folder, keeps a thumbnail, deletes temporary frames (unless "Keep the frames" is on) |

Temporary frames go to `data\work\` (can be 10+ GB for an upscaled 60 fps job; change it in Settings).

## Templates

Built-in templates come from the benchmark runs on the pixel_hair intro (RTX 5060 laptop):

| Template | Settings | Result in testing |
|---|---|---|
| Fast | 8 samples, subdivision max 1, half shadows, 100% size | ~4x faster than original, looked the same |
| Balanced | 16 samples, otherwise like Fast | ~2.8x faster |
| High quality | 32 samples | ~1.75x faster, practically identical |
| Original file settings | nothing changed | reference |
| Fast + 2x upscale + 60 fps | Fast, then 2400x1440 at 60 fps | the combination that looked best |

Any settings can be saved as your own template from the Create page.

"Fine-tune render settings" also sets:

- **Render size**: the file's size, a percentage of it, or a custom width x height. "Keep shape"
  (on by default) keeps the file's aspect ratio; with a different shape the camera shows more or
  less at the edges, nothing is stretched.
- **Frame rate (render)**: Blender renders real frames at another FPS using time remapping, so the
  video keeps its length and speed (24 to 30 fps = 1000 frames instead of 800). Baked physics or
  particle caches may not follow. The AI frame rate (RIFE, section 3) builds on top of it.

## Develop

```
# backend (auto-reload)
backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8765 --reload

# frontend with hot reload at http://localhost:5173 (talks to the backend above)
cd frontend && pnpm dev

# tests
cd backend && .venv\Scripts\python.exe -m pytest
cd frontend && pnpm typecheck
```

Layout:

- `backend/app/`: FastAPI server (`main.py`), job queue, job store (`data/jobs/<id>/job.json`), live PC stats
- `backend/app/pipeline/`: `plan.py` (frames/sizes/FPS), `estimate.py` (time & disk, learns from history), `runner.py` (the steps)
- `backend/blender_scripts/`: scripts that run inside Blender (read and check a .blend, repair a copy, render, find cuts, make MP4)
- `frontend/src/`: React + TypeScript page
- `tools/`: Real-ESRGAN and RIFE (downloaded, not in git)

The server only answers requests from this PC (`127.0.0.1`), and every change request must
carry an `X-Render-Studio` header, so other websites open in the browser can't start jobs.
