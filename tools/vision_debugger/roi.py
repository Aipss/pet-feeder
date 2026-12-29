"""Evaluate one frame of ESP-DL detections against a half-open ROI."""

from math import isclose

DEFAULT_THRESHOLDS = {
    "confidence_threshold": 0.6,
    "roi_overlap_threshold": 0.2,
    "min_bbox_area_ratio": 0.0,
}


def unit_number(value):
    # Range checks also exclude NaN and infinity.
    return type(value) in (int, float) and 0 <= value <= 1


def rectangle(value):
    return (isinstance(value, (list, tuple)) and len(value) == 4
            and all(type(coord) is int for coord in value))


def validate_config(config, width, height):
    if not isinstance(config, dict):
        raise ValueError("invalid_roi_config")
    if any(type(size) is not int or size <= 0 for size in (width, height)):
        raise ValueError("invalid_image_dimensions")
    if (any(type(config.get(key)) is not int for key in ("width", "height"))
            or (config["width"], config["height"]) != (width, height)):
        raise ValueError("roi_resolution_mismatch")
    box = config.get("roi")
    if not rectangle(box):
        raise ValueError("invalid_roi_rectangle")
    x1, y1, x2, y2 = box
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError("invalid_roi_rectangle")
    if "normalized_roi" in config:
        normalized = config["normalized_roi"]
        expected = (x1 / width, y1 / height, x2 / width, y2 / height)
        if (not isinstance(normalized, (list, tuple)) or len(normalized) != 4
                or not all(unit_number(value) and isclose(value, target, rel_tol=0, abs_tol=1e-9)
                           for value, target in zip(normalized, expected))):
            raise ValueError("invalid_normalized_roi")
    thresholds = {key: config.get(key, default) for key, default in DEFAULT_THRESHOLDS.items()}
    for key, value in thresholds.items():
        if not unit_number(value):
            raise ValueError(f"invalid_{key}")
    return thresholds


def evaluate_detection(detection, width, height, roi, thresholds):
    result = {"bbox_roi_overlap": None, "roi_qualified": False, "pet_detected": False}

    def reject(reason):
        return dict(result, reason=reason)

    if not isinstance(detection, dict):
        return reject("invalid_detection")
    result.update({key: detection[key] for key in ("class", "score", "box") if key in detection})
    if detection.get("class") not in ("cat", "dog"):
        return reject("unsupported_class")
    if not unit_number(detection.get("score")):
        return reject("invalid_confidence")
    box = detection.get("box")
    if not rectangle(box):
        return reject("invalid_bbox")
    x1, y1, x2, y2 = box
    if x1 >= x2 or y1 >= y2:
        return reject("degenerate_bbox")
    # ESP-DL supplies inclusive pixel endpoints. Convert before clipping.
    left, top = max(0, x1), max(0, y1)
    right, bottom = min(width, x2 + 1), min(height, y2 + 1)
    if left >= right or top >= bottom:
        return reject("bbox_outside_image")
    area = (right - left) * (bottom - top)
    rx1, ry1, rx2, ry2 = roi
    intersection = max(0, min(right, rx2) - max(left, rx1)) * max(0, min(bottom, ry2) - max(top, ry1))
    overlap = intersection / area
    area_ratio = area / (width * height)
    result.update(clipped_bbox=[left, top, right, bottom], bbox_roi_overlap=overlap,
                  bbox_area_ratio=area_ratio)
    if detection["score"] < thresholds["confidence_threshold"]:
        return reject("below_confidence_threshold")
    result["pet_detected"] = True
    if area_ratio < thresholds["min_bbox_area_ratio"]:
        return reject("below_bbox_area_threshold")
    if not intersection or overlap < thresholds["roi_overlap_threshold"]:
        return reject("insufficient_roi_overlap")
    return dict(result, roi_qualified=True, reason=None)


def evaluate_frame(detections, image_width, image_height, config):
    """Return validity, single-frame flags and diagnostics without mutating inputs."""
    result = {"valid": False, "pet_detected": False, "pet_in_roi_raw": False,
              "detections": [], "error": None}
    try:
        thresholds = validate_config(config, image_width, image_height)
    except ValueError as exc:
        return dict(result, error=str(exc))
    if not isinstance(detections, (list, tuple)):
        return dict(result, error="invalid_detections")
    evaluated = [evaluate_detection(det, image_width, image_height, config["roi"], thresholds)
                 for det in detections]
    result.update(detections=evaluated, thresholds=thresholds)
    if evaluated and all(det["bbox_roi_overlap"] is None for det in evaluated):
        return dict(result, error="no_valid_detection_entries")
    return dict(result, valid=True, pet_detected=any(det["pet_detected"] for det in evaluated),
                pet_in_roi_raw=any(det["roi_qualified"] for det in evaluated))
