"""Export presets: the same rendered frames saved as extra MP4s sized for each platform.

A job renders its frames once; each chosen preset is one extra (fast) MP4 step.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ExportPreset:
    id: str
    name: str
    group: str
    width: int | None  # None = the frames' own size
    height: int | None
    suffix: str  # added to the file name, e.g. video_vertical.mp4
    note: str = ""


PRESETS = [
    ExportPreset("original", "As rendered", "Master", None, None, "", "The frames as they are, no resizing."),
    ExportPreset("youtube_1080p", "YouTube 1080p", "YouTube", 1920, 1080, "youtube_1080p"),
    ExportPreset("youtube_1440p", "YouTube 1440p", "YouTube", 2560, 1440, "youtube_1440p"),
    ExportPreset("youtube_4k", "YouTube 4K", "YouTube", 3840, 2160, "youtube_4k"),
    ExportPreset("vertical", "Shorts / Reels / TikTok", "Vertical", 1080, 1920, "vertical",
                 "Vertical 9:16 for YouTube Shorts, Instagram Reels and TikTok."),
    ExportPreset("instagram_portrait", "Instagram feed 4:5", "Instagram", 1080, 1350, "instagram_4x5"),
    ExportPreset("instagram_square", "Instagram square", "Instagram", 1080, 1080, "instagram_square"),
]
BY_ID = {p.id: p for p in PRESETS}
PLATFORM_MAX_FPS = 60  # the most YouTube, Instagram and TikTok play


def as_dicts() -> list[dict]:
    return [asdict(p) for p in PRESETS]
