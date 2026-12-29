"""Deterministic unit tests for the single-frame ROI evaluator."""

import json
from pathlib import Path
import unittest

from roi import DEFAULT_THRESHOLDS, evaluate_frame


CONFIG = json.loads(Path(__file__).with_name("roi_example.json").read_text())


def detection(box, score=0.9, label="cat"):
    return {"class": label, "box": box, "score": score}


def evaluate(detections, config=CONFIG, width=320, height=240):
    return evaluate_frame(detections, width, height, config)


class ROITests(unittest.TestCase):
    def test_empty_and_invalid_container(self):
        result = evaluate([])
        self.assertTrue(result["valid"])
        self.assertFalse(result["pet_detected"])
        self.assertFalse(result["pet_in_roi_raw"])
        self.assertEqual(result["thresholds"], DEFAULT_THRESHOLDS)
        self.assertEqual(evaluate(None)["error"], "invalid_detections")

    def test_inside_outside_partial_touch_and_bottom(self):
        for box, overlap, accepted in (
            ([10, 160, 29, 179], 1.0, True),
            ([10, 100, 29, 119], 0.0, False),
            ([10, 150, 29, 169], 0.5, True),
            ([10, 150, 29, 159], 0.0, False),
            ([300, 238, 319, 239], 1.0, True),
        ):
            with self.subTest(box=box):
                result = evaluate([detection(box)])
                self.assertTrue(result["valid"])
                self.assertTrue(result["pet_detected"])
                self.assertEqual(result["pet_in_roi_raw"], accepted)
                self.assertEqual(result["detections"][0]["bbox_roi_overlap"], overlap)
        bottom = evaluate([detection([300, 238, 319, 239])])
        self.assertEqual(bottom["detections"][0]["clipped_bbox"], [300, 238, 320, 240])

    def test_exact_thresholds_and_below(self):
        box = [10, 152, 19, 161]
        result = evaluate([detection(box, 0.6)])
        self.assertTrue(result["pet_in_roi_raw"])
        self.assertEqual(result["detections"][0]["bbox_roi_overlap"], 0.2)
        low_score = evaluate([detection(box, 0.5999)])
        self.assertTrue(low_score["valid"])
        self.assertFalse(low_score["pet_detected"])
        self.assertEqual(low_score["detections"][0]["reason"], "below_confidence_threshold")
        low_overlap = evaluate([detection([10, 152, 19, 160])])
        self.assertFalse(low_overlap["pet_in_roi_raw"])

    def test_clipping(self):
        result = evaluate([detection([-20, 150, 9, 249])])
        item = result["detections"][0]
        self.assertEqual(item["clipped_bbox"], [0, 150, 10, 240])
        self.assertAlmostEqual(item["bbox_roi_overlap"], 80 / 90)
        self.assertAlmostEqual(item["bbox_area_ratio"], 900 / 76800)
        self.assertEqual(evaluate([detection([320, 160, 330, 170])])["detections"][0]["reason"],
                         "bbox_outside_image")

    def test_invalid_boxes_and_scores(self):
        for box, reason in (([2, 170, 2, 200], "degenerate_bbox"),
                            ([3, 170, 2, 200], "degenerate_bbox"),
                            ([1, 170, 2, 170], "degenerate_bbox"),
                            ([1, 170, 2], "invalid_bbox"),
                            ([True, 170, 2, 200], "invalid_bbox")):
            result = evaluate([detection(box)])
            self.assertFalse(result["valid"])
            self.assertFalse(result["pet_in_roi_raw"])
            self.assertEqual(result["detections"][0]["reason"], reason)
        for score in (-0.1, 1.01, float("nan"), float("inf"), "0.9", True):
            result = evaluate([detection([1, 170, 2, 180], score)])
            self.assertFalse(result["valid"])
            self.assertFalse(result["pet_in_roi_raw"])
            self.assertEqual(result["detections"][0]["reason"], "invalid_confidence")

    def test_invalid_config_and_dimensions(self):
        for changes, error in (
            ({"roi": [0, 160, 321, 240]}, "invalid_roi_rectangle"),
            ({"roi": [0, 240, 320, 240]}, "invalid_roi_rectangle"),
            ({"normalized_roi": [0, 0.5, 1, 1]}, "invalid_normalized_roi"),
            ({"roi_overlap_threshold": 1.1}, "invalid_roi_overlap_threshold"),
            ({"confidence_threshold": True}, "invalid_confidence_threshold"),
            ({"min_bbox_area_ratio": -1}, "invalid_min_bbox_area_ratio"),
        ):
            result = evaluate([], dict(CONFIG, **changes))
            self.assertFalse(result["valid"])
            self.assertFalse(result["pet_in_roi_raw"])
            self.assertEqual(result["error"], error)
        self.assertEqual(evaluate([], width=640)["error"], "roi_resolution_mismatch")
        self.assertEqual(evaluate([], width=0)["error"], "invalid_image_dimensions")

    def test_multiple_and_duplicate_models(self):
        box = [10, 160, 19, 169]
        items = [detection([10, 30, 20, 40]), detection(box, label="rabbit"),
                 detection(box, label="cat"), detection(box, label="dog")]
        result = evaluate(items)
        self.assertTrue(result["valid"])
        self.assertTrue(result["pet_in_roi_raw"])
        self.assertEqual([item["roi_qualified"] for item in result["detections"]],
                         [False, False, True, True])
        self.assertEqual(result["detections"][1]["reason"], "unsupported_class")
        self.assertNotIn("roi_qualified", items[2])

    def test_configurable_area_and_zero_overlap_threshold(self):
        box = [10, 160, 19, 169]
        config = dict(CONFIG, min_bbox_area_ratio=0.1)
        result = evaluate([detection(box)], config)
        self.assertTrue(result["pet_detected"])
        self.assertFalse(result["pet_in_roi_raw"])
        self.assertEqual(result["detections"][0]["reason"], "below_bbox_area_threshold")
        result = evaluate([detection([10, 148, 19, 159])],
                          dict(CONFIG, roi_overlap_threshold=0))
        self.assertFalse(result["pet_in_roi_raw"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
