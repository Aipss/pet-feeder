"""ROTARY_FLAP_GATE. Milliseconds are travel estimates, never positions."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Calibration:
    neutral_us: int = 1500  # candidate only
    neutral_min_us: int = 0
    neutral_max_us: int = 0
    forward_start_us: int = 0
    reverse_start_us: int = 0
    low_speed_us: int = 0
    normal_speed_us: int = 0
    open_pulse_us: int = 0
    close_pulse_us: int = 0
    open_duration_ms: int = 0
    close_duration_ms: int = 0
    coarse_open_duration_ms: int = 0
    fine_open_duration_ms: int = 0
    fine_close_duration_ms: int = 0
    dispense_hold_ms: int = 0
    settle_duration_ms: int = 0
    max_motion_duration_ms: int = 0
    max_total_motion_ms: int = 0
    max_cycles: int = 0
    opening_direction: str = ""
    closing_direction: str = ""
    calibration_valid: bool = False
    coarse_upper_g: float = 0
    fine_upper_g: float = 0
    profile: str = "UNCOMMISSIONED"

    def ready(self):
        lo, hi = sorted((self.open_pulse_us, self.close_pulse_us))
        return (self.calibration_valid and
                {self.opening_direction, self.closing_direction} == {"CW", "CCW"} and
                1300 <= lo < self.neutral_min_us <= self.neutral_us <= self.neutral_max_us < hi <= 1700 and
                0 < self.fine_open_duration_ms < self.coarse_open_duration_ms <= self.open_duration_ms and
                0 < self.fine_close_duration_ms <= self.close_duration_ms and
                max(self.open_duration_ms, self.close_duration_ms) <= self.max_motion_duration_ms <= 300 and
                0 <= self.dispense_hold_ms <= 300 and 300 <= self.settle_duration_ms < 3000 and
                0 < self.max_total_motion_ms <= 5000 and 1 <= self.max_cycles <= 4 and
                0 < self.fine_upper_g < self.coarse_upper_g and isfinite(self.coarse_upper_g))


class RealLocked:
    kind = "REAL_LOCKED"
    pulse = 0

    def command(self, *args):
        raise PermissionError("B1_HOLD_B2_BLOCKED")

    def stop(self):
        pass  # No device handle. Never claim to have cut physical power.


class FlapGate:
    def __init__(self, backend, calibration=Calibration()):
        self.io, self.cal = backend, calibration
        self.state, self.confirmation = "UNKNOWN", "NONE"
        self.used = self.cycles = self.pulses = 0
        self.start = self.deadline = self.last = 0
        self.fine = False

    def confirm_closed(self, source, now):
        if self.state not in ("UNKNOWN", "CLOSED_ESTIMATED", "STOPPED"):
            return False
        if source not in ("MANUAL", "SENSOR") or now < self.last:
            return False
        self.state, self.confirmation = "CLOSED_CONFIRMED", source
        self.last = now
        return True

    def stop(self, now, fault=False):
        self.io.stop()
        if self.state in ("OPENING", "CLOSING"):
            self.used += max(0, now - self.start)
        self.state = "FAULT" if fault or self.state == "FAULT" else "STOPPED"
        self.confirmation = "NONE"
        self.last = now

    def abort(self, now, reason):
        self.stop(now, True)
        raise ValueError(reason)

    def durations(self, fine):
        c = self.cal
        return ((c.fine_open_duration_ms, c.fine_close_duration_ms) if fine else
                (c.coarse_open_duration_ms, c.close_duration_ms))

    def _drive(self, now, state, us, ms):
        if self.io.kind != "SIM" or self.cal.profile != "SIM" or not self.cal.ready():
            self.abort(now, "ACTUATOR_LOCKED")
        if now < self.last or ms > self.cal.max_motion_duration_ms:
            self.abort(now, "MOTION_LIMIT")
        self.confirmation = "NONE"
        self.state = state
        self.start = self.last = now
        self.deadline = now + ms
        self.pulses += 1
        self.io.command(us, now, self.deadline)

    def open(self, now, fine):
        if self.state != "CLOSED_CONFIRMED":
            self.abort(now, "NOT_CLOSED")
        if self.cycles >= self.cal.max_cycles:
            self.abort(now, "CYCLE_LIMIT")
        if self.used + sum(self.durations(fine)) > self.cal.max_total_motion_ms:
            self.abort(now, "MOTION_BUDGET")
        self.fine = fine
        self.cycles += 1
        self._drive(now, "OPENING", self.cal.open_pulse_us, self.durations(fine)[0])

    def close(self, now):
        if self.state not in ("OPEN_ESTIMATED", "DISPENSING"):
            self.abort(now, "BAD_CLOSE")
        self._drive(now, "CLOSING", self.cal.close_pulse_us, self.durations(self.fine)[1])

    def tick(self, now):
        if now < self.last or now > self.deadline:
            self.abort(now, "MOTION_TIMEOUT")
        self.last = now
        if now < self.deadline:
            return
        if self.state == "DISPENSING":
            self.close(now)
        elif self.state in ("OPENING", "CLOSING"):
            self.used += now - self.start
            self.io.stop()
            if self.state == "OPENING":
                self.state = "OPEN_ESTIMATED"
                self.deadline = now + self.cal.dispense_hold_ms
                if self.deadline > now:
                    self.io.command(self.cal.neutral_us, now, self.deadline)
                    self.state = "DISPENSING"
                else:
                    self.close(now)
            else:
                self.state = "CLOSED_ESTIMATED"
