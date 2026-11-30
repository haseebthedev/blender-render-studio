"""Slow test with real Blender: the file check finds broken meshes and Repair fixes a copy.

Opt-in, because it needs Blender and a .blend with broken meshes:
    set RS_BROKEN_BLEND=C:\\path\\to\\broken.blend
    .venv\\Scripts\\python.exe -m pytest tests/test_blend_checks.py
"""

import os
import shutil
from pathlib import Path

import pytest

from app.blend import check_errors, inspect_blend, repair_blend
from app.config import detect_blender

BROKEN = os.environ.get("RS_BROKEN_BLEND")
pytestmark = pytest.mark.skipif(not (BROKEN and Path(BROKEN).is_file() and detect_blender()),
                                reason="set RS_BROKEN_BLEND to a .blend with broken meshes (needs Blender)")


def test_check_finds_broken_meshes_and_repair_fixes_a_copy(tmp_path):
    src = tmp_path / "broken.blend"
    shutil.copy2(BROKEN, src)
    before = src.stat().st_mtime_ns

    info = inspect_blend(str(src), detect_blender())
    assert "broken_meshes" in [c["id"] for c in check_errors(info)]

    repaired = repair_blend(str(src), detect_blender())
    assert Path(repaired["output"]) == tmp_path / "broken_repaired.blend"
    assert repaired["result"]["meshes"] and all(m["fixed"] for m in repaired["result"]["meshes"])
    assert check_errors(repaired["info"]) == []
    assert src.stat().st_mtime_ns == before  # the original is never changed

    again = repair_blend(str(src), detect_blender())  # never overwrites an earlier copy
    assert Path(again["output"]) == tmp_path / "broken_repaired (2).blend"
