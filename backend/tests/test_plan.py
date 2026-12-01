import pytest

from app.models import EnhanceSettings, ExportSettings, JobSpec, OutputSettings, RenderSettings
from app.pipeline.estimate import disk_needed_gb, guess_render_rate, job_estimates
from app.pipeline.plan import build_steps, cut_indices, fps_overrides, make_plan, render_overrides, rife_cut_fixes

# Facts of the pixel_hair intro as Blender reports them
BLEND = {"frame_start": 1, "frame_end": 800, "frame_step": 1, "fps": 24, "fps_base": 1.0,
         "resolution_x": 1200, "resolution_y": 720, "resolution_percent": 80,
         "engine": "BLENDER_EEVEE", "eevee_samples": 64, "cycles_samples": 32,
         "camera_cuts": [213, 361, 505, 651]}


def spec(render=None, enhance=None):
    return JobSpec(blend_file="C:/x.blend", render=render or RenderSettings(), enhance=enhance or EnhanceSettings(),
                   output=OutputSettings(folder="C:/out", filename="video"))


def test_plan_uses_file_settings_by_default():
    p = make_plan(spec(), BLEND)
    assert (p.frames, p.width, p.height, p.samples) == (800, 960, 576, 64)
    assert (p.out_frames, p.out_fps, p.upscale, p.interpolate) == (800, 24, False, False)
    assert p.duration == pytest.approx(33.33, abs=0.01)


def test_plan_full_res_upscale_and_60fps():
    p = make_plan(spec(RenderSettings(resolution_percent=100, samples=8), EnhanceSettings(scale=2, fps=60)), BLEND)
    assert (p.width, p.height, p.out_width, p.out_height) == (1200, 720, 2400, 1440)
    assert (p.out_frames, p.out_fps, p.out_fps_base, p.samples) == (2000, 60, 1.0, 8)


def test_plan_frame_range_and_same_fps_is_not_interpolated():
    p = make_plan(spec(RenderSettings(frame_start=206, frame_end=253), EnhanceSettings(fps=24)), BLEND)
    assert (p.frames, p.interpolate, p.out_frames) == (48, False, 48)


@pytest.mark.parametrize("render,enhance,message", [
    (RenderSettings(frame_start=10, frame_end=5), EnhanceSettings(), "before the first frame"),
    (RenderSettings(), EnhanceSettings(fps=12), "can't be lower"),
    (RenderSettings(), EnhanceSettings(scale=2, model="x4plus"), "only supports 4x"),
])
def test_plan_rejects_bad_settings(render, enhance, message):
    with pytest.raises(ValueError, match=message):
        make_plan(spec(render, enhance), BLEND)


def test_render_overrides_eevee_and_cycles():
    r = RenderSettings(samples=8, resolution_percent=100, simplify_subdivision=1, shadow_resolution_scale=0.5,
                       raytracing=False, extra={"eevee.fast_gi_resolution": "4"})
    assert render_overrides(r, "BLENDER_EEVEE") == {
        "eevee.taa_render_samples": 8, "render.resolution_percentage": 100, "render.use_simplify": True,
        "render.simplify_subdivision_render": 1, "eevee.shadow_resolution_scale": 0.5,
        "eevee.use_raytracing": False, "eevee.fast_gi_resolution": "4"}
    cycles = render_overrides(r, "CYCLES")
    assert cycles["cycles.samples"] == 8 and "eevee.shadow_resolution_scale" not in cycles


def test_camera_markers_become_cut_positions():
    # cut between 1-based frames 212|213 is position 211 (0-based frame index before the cut)
    assert cut_indices(BLEND["camera_cuts"], make_plan(spec(), BLEND)) == {211, 359, 503, 649}
    clip = make_plan(spec(RenderSettings(frame_start=206, frame_end=253)), BLEND)
    assert cut_indices(BLEND["camera_cuts"], clip) == {6}


def test_custom_size_replaces_file_size():
    p = make_plan(spec(RenderSettings(resolution_x=1920, resolution_y=1152), EnhanceSettings(scale=2)), BLEND)
    assert (p.width, p.height, p.out_width, p.out_height) == (1920, 1152, 3840, 2304)
    s = render_overrides(RenderSettings(resolution_x=1920, resolution_y=1152, resolution_percent=50), "BLENDER_EEVEE")
    assert (s["render.resolution_x"], s["render.resolution_y"], s["render.resolution_percentage"]) == (1920, 1152, 100)
    with pytest.raises(ValueError, match="both the width and the height"):
        make_plan(spec(RenderSettings(resolution_x=1920)), BLEND)


def test_render_fps_30_renders_more_frames_with_same_length():
    p = make_plan(spec(RenderSettings(fps=30)), BLEND)
    assert (p.frame_start, p.frame_end, p.frames) == (1, 1000, 1000)
    assert (p.render_fps, p.fps_map_old, p.fps_map_new, p.out_fps, p.out_fps_base) == (30, 4, 5, 30, 1.0)
    assert p.duration == pytest.approx(33.33, abs=0.01)
    assert fps_overrides(p) == {"render.fps": 30, "render.fps_base": 1.0,
                                "render.frame_map_old": 4, "render.frame_map_new": 5}
    # camera switch at file frame 213 = time 212.8 is still the old shot, render frame 267 (time 213.6) the new one
    assert 265 in cut_indices([213], p)


def test_render_fps_12_and_60():
    low = make_plan(spec(RenderSettings(fps=12)), BLEND)
    assert (low.frames, low.frame_start, low.frame_end, low.fps_map_old, low.fps_map_new) == (400, 1, 400, 2, 1)
    high = make_plan(spec(RenderSettings(fps=60)), BLEND)
    assert (high.frames, high.fps_map_old, high.fps_map_new) == (2000, 2, 5)
    same = make_plan(spec(RenderSettings(fps=24)), BLEND)
    assert not same.retimed and fps_overrides(same) == {}


def test_render_fps_and_ai_fps_together():
    p = make_plan(spec(RenderSettings(fps=30), EnhanceSettings(fps=60)), BLEND)
    assert (p.frames, p.out_frames, p.out_fps, p.interpolate) == (1000, 2000, 60, True)
    with pytest.raises(ValueError, match="can't be lower than the render's FPS"):
        make_plan(spec(RenderSettings(fps=30), EnhanceSettings(fps=24)), BLEND)


def test_exports_sizes_fit_and_steps():
    s = spec(RenderSettings(resolution_percent=100), EnhanceSettings(scale=2))
    s.output.exports = [ExportSettings(preset="original"), ExportSettings(preset="youtube_1440p", fit="crop"),
                        ExportSettings(preset="vertical", fit="blur")]
    p = make_plan(s, BLEND)
    assert [(e["preset"], e["width"], e["height"], e["fit"]) for e in p.exports] == [
        ("original", 2400, 1440, "none"), ("youtube_1440p", 2560, 1440, "crop"), ("vertical", 1080, 1920, "blur")]
    assert [st.key for st in build_steps(s, p)] == [
        "render", "upscale", "export_original", "export_youtube_1440p", "export_vertical", "finish"]
    est = job_estimates(s, p, history=[])
    assert est["export_vertical"] > est["export_original"] * 0.9  # blur costs more per pixel


def test_export_with_the_same_shape_needs_no_fit():
    s = spec(RenderSettings(resolution_x=1920, resolution_y=1080))
    s.output.exports = [ExportSettings(preset="youtube_4k", fit="bars")]
    assert make_plan(s, BLEND).exports[0]["fit"] == "none"


@pytest.mark.parametrize("exports,message", [
    ([], "at least one export"),
    ([ExportSettings(preset="vertical"), ExportSettings(preset="vertical")], "only be chosen once"),
    ([ExportSettings(preset="myspace")], "Unknown export"),
])
def test_export_choices_are_validated(exports, message):
    s = spec()
    s.output.exports = exports
    with pytest.raises(ValueError, match=message):
        make_plan(s, BLEND)


def test_rife_cut_fixes_match_verified_frames():
    # Verified on the real clip: 48 frames, cut at position 6
    assert rife_cut_fixes({6}, 48, 96) == {13: 7}  # 2x: the one in-between frame
    assert rife_cut_fixes({6}, 48, 120) == {16: 6, 17: 7}  # 60 fps: two in-between frames
    assert rife_cut_fixes(set(), 48, 120) == {}


def test_estimates_are_sane():
    s = spec(RenderSettings(resolution_percent=100, samples=8), EnhanceSettings(scale=2, fps=60))
    p = make_plan(s, BLEND)
    est = job_estimates(s, p, history=[])
    assert set(est) == {"render", "upscale", "interpolate", "export_original", "finish"}
    assert 6 * 60 < sum(est.values()) < 20 * 60  # measured end-to-end on this PC: ~8 + ~8 min
    assert guess_render_rate(make_plan(spec(RenderSettings(samples=64)), BLEND)) > \
        guess_render_rate(make_plan(spec(RenderSettings(samples=8)), BLEND))
    # measured on the real clip: 0.85 MB per 1200x720 frame, 3.1 MB per 2400x1440 frame -> ~9.4 GB
    assert 8 < disk_needed_gb(p) < 12
