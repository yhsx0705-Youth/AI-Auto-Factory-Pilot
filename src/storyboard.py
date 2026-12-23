"""Storyboard validation and Audio-First timeline compilation (9:16 Douyin)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

DOUYIN_SAFE_ZONE: dict[str, int] = {
    "x_min": 60,
    "x_max": 900,
    "y_min": 240,
    "y_max": 1480,
}

MAX_CAPTION_LINE_CHARS = 15


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def validate_safe_zone(box: dict[str, Any]) -> list[str]:
    """Validate that a layout box {x, y, width, height} stays inside DOUYIN_SAFE_ZONE."""
    if not isinstance(box, dict):
        return ["safe_zone: box must be a dict"]

    label = box.get("name") or "box"
    errors: list[str] = []

    coords: dict[str, float] = {}
    for key in ("x", "y", "width", "height"):
        val = box.get(key)
        if not _is_number(val):
            errors.append(f"safe_zone: {label}.{key} must be a number")
        else:
            coords[key] = val

    if errors:
        return errors

    x, y, w, h = coords["x"], coords["y"], coords["width"], coords["height"]
    if w <= 0:
        errors.append(f"safe_zone: {label}.width={w} must be > 0")
    if h <= 0:
        errors.append(f"safe_zone: {label}.height={h} must be > 0")
    if x < DOUYIN_SAFE_ZONE["x_min"]:
        errors.append(
            f"safe_zone: {label}.x={x} < x_min={DOUYIN_SAFE_ZONE['x_min']}"
        )
    if x + w > DOUYIN_SAFE_ZONE["x_max"]:
        errors.append(
            f"safe_zone: {label}.x+width={x + w} > x_max={DOUYIN_SAFE_ZONE['x_max']}"
        )
    if y < DOUYIN_SAFE_ZONE["y_min"]:
        errors.append(
            f"safe_zone: {label}.y={y} < y_min={DOUYIN_SAFE_ZONE['y_min']}"
        )
    if y + h > DOUYIN_SAFE_ZONE["y_max"]:
        errors.append(
            f"safe_zone: {label}.y+height={y + h} > y_max={DOUYIN_SAFE_ZONE['y_max']}"
        )

    return errors


def validate_storyboard(data: dict[str, Any]) -> list[str]:
    """Validate storyboard metadata, scenes, layout safe zones, and caption line lengths."""
    if not isinstance(data, dict):
        return ["storyboard root must be a dict"]

    errors: list[str] = []

    meta = data.get("meta")
    if not isinstance(meta, dict):
        errors.append("meta must be a dict")
    else:
        title = meta.get("title")
        if not isinstance(title, str) or not title.strip():
            errors.append("meta.title must be a non-empty string")
        if meta.get("aspect_ratio") != "9:16":
            errors.append("meta.aspect_ratio must be '9:16'")
        if not _is_positive_int(meta.get("fps")):
            errors.append("meta.fps must be a positive int")

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or len(scenes) == 0:
        errors.append("scenes must be a non-empty list")
        return errors

    for idx, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"scene[{idx}] must be a dict")
            continue

        scene_ref = scene.get("id") if isinstance(scene.get("id"), str) and scene.get("id").strip() else f"index:{idx}"

        for field in ("id", "template", "narration"):
            val = scene.get(field)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"scene[{scene_ref}].{field} must be a non-empty string")

        if not _is_positive_int(scene.get("audio_duration_ms")):
            errors.append(f"scene[{scene_ref}].audio_duration_ms must be a positive int")

        if "layout_boxes" in scene and scene["layout_boxes"] is not None:
            boxes = scene["layout_boxes"]
            if not isinstance(boxes, list):
                errors.append(f"safe_zone: scene[{scene_ref}].layout_boxes must be a list")
            else:
                for box in boxes:
                    for err in validate_safe_zone(box):
                        errors.append(f"scene[{scene_ref}] {err}")

        if "caption_lines" in scene and scene["caption_lines"] is not None:
            lines = scene["caption_lines"]
            if not isinstance(lines, list):
                errors.append(f"scene[{scene_ref}].caption_lines must be a list")
            else:
                for line_idx, line in enumerate(lines):
                    if not isinstance(line, str):
                        errors.append(
                            f"scene[{scene_ref}].caption_lines[{line_idx}] must be a string"
                        )
                    elif len(line) > MAX_CAPTION_LINE_CHARS:
                        errors.append(
                            f"scene[{scene_ref}].caption_lines[{line_idx}] exceeds "
                            f"{MAX_CAPTION_LINE_CHARS} chars (got {len(line)})"
                        )

    return errors


def compile_storyboard(path_or_dict: str | Path | dict[str, Any]) -> dict[str, Any]:
    """Load, validate, and compile a storyboard into an Audio-First frame timeline."""
    if isinstance(path_or_dict, (str, Path)):
        raw_text = Path(path_or_dict).read_text(encoding="utf-8")
        data = json.loads(raw_text)
    else:
        data = path_or_dict

    errors = validate_storyboard(data)
    safe_zone_ok = not any("safe_zone:" in err for err in errors)

    meta = data.get("meta") if isinstance(data, dict) and isinstance(data.get("meta"), dict) else {}
    fps = meta.get("fps") if _is_positive_int(meta.get("fps")) else 0
    scenes = data.get("scenes") if isinstance(data, dict) and isinstance(data.get("scenes"), list) else []

    timeline: list[dict[str, Any]] = []
    cursor_frame = 0

    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        duration_ms = scene.get("audio_duration_ms")
        if fps > 0 and _is_positive_int(duration_ms):
            frames = math.ceil(duration_ms / 1000.0 * fps)
        else:
            frames = 0

        start_frame = cursor_frame
        end_frame = start_frame + frames
        start_sec = round(start_frame / fps, 3) if fps > 0 else 0.0
        end_sec = round(end_frame / fps, 3) if fps > 0 else 0.0
        cursor_frame = end_frame

        timeline.append(
            {
                "id": scene.get("id", ""),
                "template": scene.get("template", ""),
                "narration": scene.get("narration", ""),
                "caption_lines": scene.get("caption_lines", []),
                "layout_boxes": scene.get("layout_boxes", []),
                "audio_duration_ms": duration_ms,
                "frames": frames,
                "start_frame": start_frame,
                "end_frame": end_frame,
                "start_sec": start_sec,
                "end_sec": end_sec,
            }
        )

    total_frames = cursor_frame
    total_duration_sec = round(total_frames / fps, 3) if fps > 0 else 0.0

    return {
        "title": meta.get("title", ""),
        "fps": meta.get("fps"),
        "aspect_ratio": meta.get("aspect_ratio", ""),
        "errors": errors,
        "safe_zone_ok": safe_zone_ok,
        "valid": len(errors) == 0,
        "total_frames": total_frames,
        "total_duration_sec": total_duration_sec,
        "timeline": timeline,
    }
