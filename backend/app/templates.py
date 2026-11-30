"""Templates: ready-made job settings. Built-in ones come from the benchmark runs;
the user's own are saved in data/templates.json."""

import json
import re
import threading
import uuid

from .config import DATA, TEMPLATES_FILE
from .models import EnhanceSettings, RenderSettings, Template

FAST = RenderSettings(samples=8, resolution_percent=100, simplify_subdivision=1, shadow_resolution_scale=0.5)

BUILTIN = [
    Template(
        id="fast", name="Fast", builtin=True, render=FAST,
        description="8 samples, simpler smoothing on round shapes, half-size shadows, full resolution. "
                    "On the pixel_hair intro this was about 4x faster than the original settings and looked the same.",
    ),
    Template(
        id="balanced", name="Balanced", builtin=True,
        render=RenderSettings(samples=16, resolution_percent=100, simplify_subdivision=1, shadow_resolution_scale=0.5),
        description="Like Fast but 16 samples: a little safety margin against shimmering edges. About 2.8x faster than original.",
    ),
    Template(
        id="high", name="High quality", builtin=True,
        render=RenderSettings(samples=32, resolution_percent=100),
        description="32 samples and full detail. About 1.75x faster than original, practically identical.",
    ),
    Template(
        id="original", name="Original file settings", builtin=True, render=RenderSettings(),
        description="Renders exactly what the .blend file is set to. Slowest, useful as a reference.",
    ),
    Template(
        id="fast_2x_60fps", name="Fast + 2x upscale + 60 fps", builtin=True, render=FAST,
        enhance=EnhanceSettings(scale=2, fps=60),
        description="Fast render, then AI upscale 2x (1200x720 becomes 2400x1440) and smooth motion to 60 fps. "
                    "The combination that looked best in testing.",
    ),
]

_lock = threading.Lock()


def _load_user() -> list[Template]:
    if not TEMPLATES_FILE.exists():
        return []
    return [Template.model_validate(t) for t in json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))]


def _save_user(items: list[Template]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    TEMPLATES_FILE.write_text(json.dumps([t.model_dump() for t in items], indent=2), encoding="utf-8")


def list_templates() -> list[Template]:
    with _lock:
        return BUILTIN + _load_user()


def save_template(name: str, description: str, render: RenderSettings, enhance: EnhanceSettings) -> Template:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "template"
    template = Template(id=f"user_{slug}_{uuid.uuid4().hex[:4]}", name=name.strip(), description=description.strip(),
                        render=render, enhance=enhance)
    with _lock:
        _save_user(_load_user() + [template])
    return template


def delete_template(template_id: str) -> bool:
    with _lock:
        items = _load_user()
        kept = [t for t in items if t.id != template_id]
        if len(kept) == len(items):
            return False
        _save_user(kept)
        return True
