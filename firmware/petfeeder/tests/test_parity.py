"""Exercise both implementations with identical typed inputs and compare every result."""

import math
from pathlib import Path
import random
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/vision_debugger"))
from roi import evaluate_frame
from vision_state import VisionConfig, VisionStateTracker


DEFAULT_ROI = dict(width=320, height=240, roi=[0, 160, 320, 240],
                   confidence_threshold=0.6, roi_overlap_threshold=0.2, min_bbox_area_ratio=0.0)
ROI_FLAGS = ("valid", "pet_detected", "pet_in_roi_raw")
STATE_FIELDS = ("valid", "state", "pet_present", "pet_detected", "pet_in_roi_raw", "frame_id",
                "window_count", "positive_count", "consecutive_negative", "reason")


def row(items):
    return " ".join(str(int(item) if type(item) is bool else item) for item in items)


def roi_vectors(rng):
    cat = ("cat", 0.6, [0, 152, 9, 161])
    dog = ("dog", 1.0, [318, 238, 2**31 - 1, 2**31 - 1])
    exterior = ("cat", 0.8, [0, 0, 39, 159])
    invalid = ("cat", 0.9, [2, 4, 2, 5])
    clipped = ("dog", 0.95, [-20, 200, 9, 300])
    for config, boxes in (
        ({}, []), ({}, [cat]), ({}, [dog]), ({}, [exterior]),
        ({}, [invalid]), ({}, [clipped]), ({}, [invalid, exterior, dog, dog]),
        ({}, [("other", 0.9, dog[2])]), ({}, [("cat", math.nan, cat[2])]),
        ({}, [("cat", math.inf, cat[2])]),
        ({}, [("cat", math.nextafter(0.6, 0.0), cat[2])]),
        (dict(roi_overlap_threshold=0), [exterior]),
        (dict(roi_overlap_threshold=math.nextafter(0.2, 1.0)), [cat]),
        (dict(min_bbox_area_ratio=100 / (320 * 240)), [cat]),
        (dict(min_bbox_area_ratio=math.nextafter(100 / (320 * 240), 1.0)), [cat]),
        (dict(roi=[0, 160, 320, 241]), [cat]), (dict(width=321), []),
        (dict(confidence_threshold=-0.1), []), (dict(roi_overlap_threshold=math.nan), []),
        ({}, [("cat", 0.8, [-2**31, -2**31, -2**31 + 1, -2**31 + 1])]),
        ({}, [("cat", 0.8, [2**31 - 2, 2**31 - 2, 2**31 - 1, 2**31 - 1])]),
    ):
        yield dict(DEFAULT_ROI, **config), boxes
    for _ in range(300):
        boxes = [(rng.choice(("cat", "dog", "other")),
                  rng.choice((rng.random(), 0.6, 0.2, 0.0, 1.0)),
                  [rng.randint(-50, 370), rng.randint(-50, 290),
                   rng.randint(-50, 370), rng.randint(-50, 290)])
                 for _ in range(rng.randrange(9))]
        yield DEFAULT_ROI, boxes


def state_vectors(rng):
    def update(time, frame, raw=True, valid=True, detected=None):
        return ("U", time, frame, valid, raw if detected is None else detected, raw)

    # Representative S05 unit-test cases and boundary transitions.
    focused = [("T", 0), *(update(n * 100, n, n in (1, 3, 4)) for n in range(1, 6)),
               update(600, 6, False), update(700, 6), update(800, 5),
               *(update(800 + n * 100, n, False) for n in range(7, 11)),
               update(2100, 11), update(2200, 12, False),
               update(2300, 14), update(2400, 15, False, False),
               *(update(n * 100, n) for n in range(25, 30)),
               ("T", 4899), ("T", 4900), update(4910, 29), update(4920, 30),
               update(4930, 31, True, True, False), ("T", 4929), ("R", 0),
               update(1, 0xFFFFFFFF), update(2, 0), update(3, 0x80000000),
               update(4, 1, False, True, True)]
    yield VisionConfig(), focused
    for config in (VisionConfig(), VisionConfig(2, 2, 1, 200), VisionConfig(32, 18, 8, 800)):
        time, frame = 0, 0
        ops = []
        for _ in range(500):
            time += rng.choice((0, 1, 15, 25, 100))
            if rng.randrange(7) == 0:
                ops.append(("T", time))
                continue
            frame = (frame + rng.choice((0, 1, 1, 1, 1, 1, 1, 2))) & 0xFFFFFFFF
            target = (frame - (rng.randrange(6) == 0)) & 0xFFFFFFFF
            raw = rng.randrange(10) < 7
            ops.append(update(time, target, raw, rng.randrange(40) != 0, raw or rng.choice((0, 1)) == 1))
        yield config, ops


def main():
    rng = random.Random(6026)
    classes = {"cat": 0, "dog": 1, "other": 2}
    input_lines, expected, labels = [], [], []
    for index, (config, entries) in enumerate(roi_vectors(rng)):
        detections = [dict(zip(("class", "score", "box"), entry)) for entry in entries]
        result = evaluate_frame(detections, 320, 240, config)
        input_lines.append(row(("G", 320, 240, config["width"], config["height"], *config["roi"],
                                config["confidence_threshold"], config["roi_overlap_threshold"],
                                config["min_bbox_area_ratio"], len(entries))))
        input_lines.extend(row((classes[cls], score, *box)) for cls, score, box in entries)
        expected.append(row(result[key] for key in ROI_FLAGS))
        labels.append(f"ROI vector {index}: {config}, {entries}")
    roi_count = len(expected)
    for sequence, (config, ops) in enumerate(state_vectors(rng)):
        tracker = VisionStateTracker(config)
        input_lines.append(row(("S", *vars(config).values(), len(ops))))
        for step, op in enumerate(ops):
            kind, time, *frame = op
            if kind == "R":
                tracker.reset()
            if kind == "U":
                number, valid, detected, raw = frame
                state = tracker.update(dict(boot_id=1, frame=number, valid=valid,
                                            pet_detected=detected, pet_in_roi_raw=raw), time)
            else:
                state = tracker.tick(time)
            input_lines.append(row(op))
            expected.append(row(getattr(state, key) for key in STATE_FIELDS))
            labels.append(f"state sequence {sequence} step {step}: {op}")

    result = subprocess.run([sys.argv[1]], input="\n".join(input_lines) + "\n",
                            text=True, capture_output=True, check=True, timeout=10)
    actual = result.stdout.splitlines()
    assert len(actual) == len(expected), (len(actual), len(expected))
    for label, native, reference in zip(labels, actual, expected):
        assert native == reference, f"{label}\nC++ {native}\nPython {reference}"
    print(f"{roi_count} ROI vectors and {len(expected) - roi_count} state operations matched")


if __name__ == "__main__":
    main()
