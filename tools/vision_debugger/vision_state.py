"""Confirm pet presence from consecutive S04 results and S01 frame identities."""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


UINT32_MASK = 0xFFFFFFFF
HALF_RANGE = 0x80000000


@dataclass(frozen=True)
class VisionConfig:
    window_size: int = 5
    enter_required_frames: int = 3
    exit_consecutive_frames: int = 5
    stale_timeout_ms: int = 2000

    def __post_init__(self):
        for key, value in vars(self).items():
            if type(value) is not int or value <= 0:
                raise ValueError(f"{key} must be a positive integer")
        if self.enter_required_frames > self.window_size:
            raise ValueError("enter_required_frames must not exceed window_size")


@dataclass(frozen=True)
class VisionState:
    valid: bool
    state: str
    pet_present: bool
    pet_detected: bool
    pet_in_roi_raw: bool
    frame_id: int | None
    boot_id: int | None
    window_count: int
    positive_count: int
    consecutive_negative: int
    reason: str


class VisionStateTracker:
    def __init__(self, config: VisionConfig = VisionConfig()):
        self.config = config
        self.reset()

    def reset(self) -> None:
        self._window = deque(maxlen=self.config.window_size)
        self._boot_id = self._frame_id = None
        self._now_ms = None
        self._invalidate("initial")

    def _invalidate(self, reason: str) -> VisionState:
        self._window.clear()
        self._accepted_ms = None
        self._state = VisionState(False, "UNKNOWN", False, False, False,
                                  self._frame_id, self._boot_id, 0, 0, 0, reason)
        return self._state

    def _advance_time(self, now_ms):
        if (type(now_ms) not in (int, float) or now_ms < 0
                or (type(now_ms) is float and not isfinite(now_ms))
                or (self._now_ms is not None and now_ms < self._now_ms)):
            self._invalidate("invalid_time")
            return False
        self._now_ms = now_ms
        if (self._accepted_ms is not None
                and now_ms - self._accepted_ms >= self.config.stale_timeout_ms):
            self._invalidate("stale")
        return True

    def tick(self, now_ms: int | float) -> VisionState:
        """Check expiry using nondecreasing monotonic milliseconds."""
        self._advance_time(now_ms)
        return self._state

    get_state = tick

    def update(self, frame: Mapping, now_ms: int | float) -> VisionState:
        """Apply S04 flags with the S01 uint32 boot_id and frame fields."""
        if not self._advance_time(now_ms):
            return self._state
        if not isinstance(frame, Mapping):
            return self._invalidate("invalid_input")
        for key in ("boot_id", "frame"):
            value = frame.get(key)
            if type(value) is not int or not 0 <= value <= UINT32_MASK:
                return self._invalidate(f"invalid_{key}")
        for key in ("valid", "pet_detected", "pet_in_roi_raw"):
            if type(frame.get(key)) is not bool:
                return self._invalidate(f"invalid_{key}")
        if frame["pet_in_roi_raw"] and not frame["pet_detected"]:
            return self._invalidate("inconsistent_roi_flags")

        boot_id, frame_id = frame["boot_id"], frame["frame"]
        reason = "accumulating"
        if self._boot_id is not None:
            if boot_id != self._boot_id:
                self._invalidate("boot_changed")
                reason = "boot_changed"
            else:
                step = (frame_id - self._frame_id) & UINT32_MASK
                if step == 0 or step >= HALF_RANGE:
                    return self._state
                if step > 1:
                    self._invalidate("frame_gap")
                    reason = "frame_gap"
        if self._state.reason == "stale" and reason == "accumulating":
            reason = "stale_recovery"
        self._boot_id, self._frame_id = boot_id, frame_id
        if not frame["valid"]:
            return self._invalidate("invalid_roi")

        raw = frame["pet_in_roi_raw"]
        self._window.append(raw)
        positives = sum(self._window)
        negatives = 0
        present = self._state.pet_present
        if present:
            negatives = 0 if raw else self._state.consecutive_negative + 1
            present = negatives < self.config.exit_consecutive_frames
            reason = "present" if present else "exit_confirmed"
        elif (len(self._window) == self.config.window_size
              and positives >= self.config.enter_required_frames):
            present = True
            reason = "enter_confirmed"

        self._accepted_ms = now_ms
        self._state = VisionState(True, "PRESENT" if present else "ABSENT", present,
                                  frame["pet_detected"], raw, frame_id, boot_id,
                                  len(self._window), positives, negatives, reason)
        return self._state
