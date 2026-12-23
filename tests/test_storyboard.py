from __future__ import annotations

import copy
import unittest
from pathlib import Path
from typing import Any

from src.storyboard import (
    DOUYIN_SAFE_ZONE,
    MAX_CAPTION_LINE_CHARS,
    compile_storyboard,
    validate_safe_zone,
    validate_storyboard,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_STORYBOARD_PATH = PROJECT_ROOT / "samples" / "demo_storyboard.json"


def _make_storyboard(
    *,
    aspect_ratio: str = "9:16",
    fps: int = 30,
    scenes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if scenes is None:
        scenes = [
            {
                "id": "scene_01",
                "template": "hook_title",
                "narration": "测试旁白内容",
                "caption_lines": ["合规范例字幕"],
                "audio_duration_ms": 1000,
                "layout_boxes": [
                    {
                        "name": "main_box",
                        "x": DOUYIN_SAFE_ZONE["x_min"],
                        "y": DOUYIN_SAFE_ZONE["y_min"],
                        "width": DOUYIN_SAFE_ZONE["x_max"] - DOUYIN_SAFE_ZONE["x_min"],
                        "height": DOUYIN_SAFE_ZONE["y_max"] - DOUYIN_SAFE_ZONE["y_min"],
                    }
                ],
            }
        ]
    return {
        "meta": {
            "title": "Test Storyboard",
            "aspect_ratio": aspect_ratio,
            "fps": fps,
        },
        "scenes": scenes,
    }


class TestStoryboard(unittest.TestCase):
    def test_compile_demo_storyboard_succeeds(self) -> None:
        result = compile_storyboard(DEMO_STORYBOARD_PATH)

        self.assertTrue(result["valid"])
        self.assertTrue(result["safe_zone_ok"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["total_frames"], 582)

        timeline = result["timeline"]
        self.assertEqual(len(timeline), 5)

        expected_cursor = 0
        for scene in timeline:
            self.assertEqual(scene["start_frame"], expected_cursor)
            self.assertGreater(scene["frames"], 0)
            self.assertEqual(scene["end_frame"], scene["start_frame"] + scene["frames"])
            expected_cursor = scene["end_frame"]
        self.assertEqual(expected_cursor, 582)

    def test_audio_first_ceil_rounding_edge_case(self) -> None:
        data = _make_storyboard(
            fps=30,
            scenes=[
                {
                    "id": "s1",
                    "template": "hook_title",
                    "narration": "第一句",
                    "audio_duration_ms": 1001,
                },
                {
                    "id": "s2",
                    "template": "cta_summary",
                    "narration": "第二句",
                    "audio_duration_ms": 1000,
                },
            ],
        )

        result = compile_storyboard(data)
        self.assertTrue(result["valid"])
        self.assertEqual(result["timeline"][0]["frames"], 31)
        self.assertEqual(result["timeline"][0]["start_frame"], 0)
        self.assertEqual(result["timeline"][0]["end_frame"], 31)
        self.assertEqual(result["timeline"][1]["frames"], 30)
        self.assertEqual(result["timeline"][1]["start_frame"], 31)
        self.assertEqual(result["timeline"][1]["end_frame"], 61)
        self.assertEqual(result["total_frames"], 61)

    def test_safe_zone_exact_boundary_passes(self) -> None:
        box = {
            "name": "exact_fit",
            "x": 60,
            "y": 240,
            "width": 840,
            "height": 1240,
        }
        self.assertEqual(validate_safe_zone(box), [])

    def test_safe_zone_oob_and_non_positive_dimensions_rejected(self) -> None:
        cases = [
            ("left_oob", {"name": "left", "x": 59, "y": 240, "width": 100, "height": 100}),
            ("right_oob", {"name": "right", "x": 801, "y": 240, "width": 100, "height": 100}),
            ("top_oob", {"name": "top", "x": 60, "y": 239, "width": 100, "height": 100}),
            ("bottom_oob", {"name": "bottom", "x": 60, "y": 1381, "width": 100, "height": 100}),
            ("zero_width", {"name": "zw", "x": 60, "y": 240, "width": 0, "height": 100}),
            ("neg_width", {"name": "nw", "x": 60, "y": 240, "width": -10, "height": 100}),
            ("zero_height", {"name": "zh", "x": 60, "y": 240, "width": 100, "height": 0}),
            ("neg_height", {"name": "nh", "x": 60, "y": 240, "width": 100, "height": -5}),
        ]
        for label, bad_box in cases:
            with self.subTest(case=label):
                errs = validate_safe_zone(bad_box)
                self.assertTrue(errs, f"Expected safe-zone error for {label}")
                self.assertTrue(all("safe_zone:" in e for e in errs))

                sb = _make_storyboard()
                sb["scenes"][0]["layout_boxes"] = [bad_box]
                compiled = compile_storyboard(sb)
                self.assertFalse(compiled["valid"])
                self.assertFalse(compiled["safe_zone_ok"])

    def test_safe_zone_nan_and_inf_regression(self) -> None:
        bad_values = [float("nan"), float("inf"), float("-inf")]
        for coord in ("x", "y", "width", "height"):
            for bad_val in bad_values:
                with self.subTest(coord=coord, value=bad_val):
                    box = {"name": "non_finite", "x": 100, "y": 300, "width": 200, "height": 200}
                    box[coord] = bad_val

                    errs = validate_safe_zone(box)
                    self.assertTrue(errs)
                    self.assertIn(f"non_finite.{coord}", errs[0])

                    sb = _make_storyboard()
                    sb["scenes"][0]["layout_boxes"] = [box]
                    compiled = compile_storyboard(sb)
                    self.assertFalse(compiled["valid"])
                    self.assertFalse(compiled["safe_zone_ok"])

    def test_caption_line_length_regression(self) -> None:
        line_15 = "一" * MAX_CAPTION_LINE_CHARS
        line_16 = "一" * (MAX_CAPTION_LINE_CHARS + 1)

        ok_sb = _make_storyboard()
        ok_sb["scenes"][0]["caption_lines"] = [line_15]
        ok_res = compile_storyboard(ok_sb)
        self.assertTrue(ok_res["valid"])
        self.assertEqual(ok_res["errors"], [])

        bad_sb = copy.deepcopy(ok_sb)
        bad_sb["scenes"][0]["caption_lines"] = [line_16]
        bad_res = compile_storyboard(bad_sb)
        self.assertFalse(bad_res["valid"])
        self.assertTrue(any("exceeds 15 chars" in err for err in bad_res["errors"]))

    def test_invalid_aspect_ratio_and_empty_scenes_rejected(self) -> None:
        bad_ratio = _make_storyboard(aspect_ratio="16:9")
        ratio_errs = validate_storyboard(bad_ratio)
        self.assertTrue(any("aspect_ratio" in err for err in ratio_errs))
        self.assertFalse(compile_storyboard(bad_ratio)["valid"])

        empty_scenes = _make_storyboard(scenes=[])
        scene_errs = validate_storyboard(empty_scenes)
        self.assertTrue(any("scenes" in err for err in scene_errs))
        empty_res = compile_storyboard(empty_scenes)
        self.assertFalse(empty_res["valid"])
        self.assertEqual(empty_res["total_frames"], 0)


if __name__ == "__main__":
    unittest.main()
