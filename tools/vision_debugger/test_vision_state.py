import unittest

from vision_state import VisionConfig, VisionStateTracker


def packet(number, raw=False, **overrides):
    return dict(dict(boot_id=1, frame=number, valid=True, pet_detected=raw,
                     pet_in_roi_raw=raw), **overrides)


class VisionStateTest(unittest.TestCase):
    def setUp(self):
        self.tracker = VisionStateTracker()

    def feed(self, values, start=1):
        for number, raw in enumerate(values, start):
            state = self.tracker.update(packet(number, raw), number * 100)
            self.check_invariants(state)
        return state

    def check_invariants(self, state):
        self.assertEqual(state.pet_present, state.valid and state.state == "PRESENT")
        self.assertEqual(state.valid, state.state != "UNKNOWN")

    def assert_unknown(self, state, reason):
        self.check_invariants(state)
        self.assertEqual((state.state, state.reason), ("UNKNOWN", reason))
        self.assertEqual((state.window_count, state.positive_count, state.consecutive_negative),
                         (0, 0, 0))

    def test_initial(self):
        self.assert_unknown(self.tracker.get_state(0), "initial")

    def test_first_empty(self):
        state = self.feed([False])
        self.assertEqual((state.state, state.window_count, state.positive_count), ("ABSENT", 1, 0))
        self.assertFalse(state.pet_detected)

    def test_two_of_five(self):
        state = self.feed([True, False, True, False, False])
        self.assertEqual((state.state, state.positive_count), ("ABSENT", 2))
        self.assertEqual(self.feed([True, True], 6).state, "PRESENT")

    def test_three_of_five(self):
        state = self.feed([True, False, True, False, True])
        self.assertEqual((state.state, state.reason), ("PRESENT", "enter_confirmed"))

    def test_incomplete_window(self):
        self.assertEqual(self.feed([True] * 3).state, "ABSENT")

    def test_all_positive(self):
        self.assertEqual(self.feed([True] * 5).positive_count, 5)
        self.assertTrue(self.tracker.get_state(500).pet_present)

    def test_first_miss(self):
        self.feed([True] * 5)
        state = self.feed([False], 6)
        self.assertEqual((state.state, state.consecutive_negative), ("PRESENT", 1))

    def test_four_misses(self):
        self.feed([True] * 5)
        state = self.feed([False] * 4, 6)
        self.assertEqual((state.state, state.consecutive_negative), ("PRESENT", 4))

    def test_five_misses(self):
        self.feed([True] * 5)
        state = self.feed([False] * 5, 6)
        self.assertEqual((state.state, state.reason, state.consecutive_negative),
                         ("ABSENT", "exit_confirmed", 5))

    def test_positive_clears_misses(self):
        self.feed([True] * 5 + [False] * 4)
        self.assertEqual(self.feed([True], 10).consecutive_negative, 0)
        self.assertEqual(self.feed([False], 11).state, "PRESENT")

    def test_invalid_roi(self):
        self.feed([True] * 5)
        self.assert_unknown(self.tracker.update(packet(6, valid=False), 600), "invalid_roi")

    def test_recovery_after_invalid(self):
        self.feed([True] * 5)
        self.tracker.update(packet(6, valid=False), 600)
        self.assertEqual(self.feed([True] * 4, 7).state, "ABSENT")
        self.assertEqual(self.feed([True], 11).state, "PRESENT")

    def test_just_before_timeout(self):
        self.feed([True] * 5)
        self.assertTrue(self.tracker.get_state(2499).pet_present)

    def test_timeout_boundary(self):
        self.feed([True] * 5)
        self.assert_unknown(self.tracker.get_state(2500), "stale")

    def test_tick_without_input_and_recovery(self):
        self.feed([True] * 5)
        self.assert_unknown(self.tracker.tick(3000), "stale")
        state = self.tracker.update(packet(6, True), 3000)
        self.assertEqual((state.state, state.window_count, state.reason),
                         ("ABSENT", 1, "stale_recovery"))

    def test_update_checks_timeout_before_new_sample(self):
        self.feed([True] * 5)
        state = self.tracker.update(packet(6, True), 2500)
        self.assertEqual((state.state, state.window_count), ("ABSENT", 1))

    def test_duplicate(self):
        previous = self.feed([True] * 5 + [False])
        self.assertEqual(self.tracker.update(packet(6, True), 700), previous)

    def test_out_of_order(self):
        previous = self.feed([True] * 5 + [False])
        self.assertEqual(self.tracker.update(packet(4, True), 700), previous)

    def test_ignored_frames_do_not_refresh_time(self):
        self.feed([True] * 5)
        self.tracker.update(packet(5), 2000)
        self.tracker.update(packet(4), 2300)
        self.assert_unknown(self.tracker.tick(2500), "stale")
        self.assert_unknown(self.tracker.update(packet(5, True), 2600), "stale")

    def test_gap(self):
        self.feed([True] * 5)
        state = self.feed([True], 7)
        self.assertEqual((state.state, state.window_count, state.reason), ("ABSENT", 1, "frame_gap"))
        self.assertEqual(self.feed([True] * 3, 8).state, "ABSENT")
        self.assertEqual(self.feed([True], 11).state, "PRESENT")

    def test_boot_change(self):
        self.feed([True] * 5)
        state = self.tracker.update(packet(1, valid=False, boot_id=2), 600)
        self.assert_unknown(state, "invalid_roi")
        self.assertEqual(state.boot_id, 2)
        state = self.tracker.update(packet(2, True, boot_id=2), 700)
        self.assertEqual((state.state, state.window_count), ("ABSENT", 1))
        state = self.tracker.update(packet(1, True, boot_id=3), 800)
        self.assertEqual((state.reason, state.boot_id, state.window_count), ("boot_changed", 3, 1))

    def test_uint32_wrap_and_half_range(self):
        self.tracker.update(packet(0xFFFFFFFF, True), 0)
        self.assertEqual(self.tracker.update(packet(0, True), 1).window_count, 2)
        state = self.tracker.get_state(1)
        self.assertEqual(self.tracker.update(packet(0xFFFFFFFF), 2), state)
        self.assertEqual(self.tracker.update(packet(0x80000000), 3), state)

    def test_invalid_config(self):
        for key in vars(VisionConfig()):
            for value in (0, -1, True, 1.5, "5"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    VisionConfig(**{key: value})
        with self.assertRaises(ValueError):
            VisionConfig(window_size=2)

    def test_custom_config(self):
        self.tracker = VisionStateTracker(VisionConfig(2, 2, 1, 200))
        self.assertEqual(self.feed([True, True]).state, "PRESENT")
        self.assertEqual(self.feed([False], 3).state, "ABSENT")
        self.assert_unknown(self.tracker.tick(500), "stale")

    def test_invalid_input(self):
        for key, value in (("valid", 1), ("pet_detected", "false"), ("pet_in_roi_raw", None),
                           ("frame", True), ("frame", 2**32), ("boot_id", "1")):
            with self.subTest(key=key, value=value):
                self.tracker.reset()
                self.feed([True] * 5)
                reason = f"invalid_{key}"
                self.assert_unknown(self.tracker.update(packet(6, **{key: value}), 600), reason)
        for key in packet(1):
            with self.subTest(missing=key):
                frame = packet(7)
                del frame[key]
                self.assert_unknown(self.tracker.update(frame, 700), f"invalid_{key}")
        self.assert_unknown(self.tracker.update(None, 700), "invalid_input")
        self.assert_unknown(self.tracker.update(packet(7, True, pet_detected=False), 700),
                            "inconsistent_roi_flags")

    def test_invalid_time_and_recovery(self):
        self.feed([True] * 5)
        for now in (True, -1, float("nan"), float("inf"), 499):
            self.assert_unknown(self.tracker.update(packet(6, True), now), "invalid_time")
        self.assertEqual(self.feed([True], 6).window_count, 1)

    def test_detected_outside_roi(self):
        for number in range(1, 6):
            state = self.tracker.update(packet(number, pet_detected=True), number)
        self.assertEqual((state.state, state.positive_count), ("ABSENT", 0))
        self.assertTrue(state.pet_detected)
        self.assertFalse(state.pet_in_roi_raw)

    def test_reset(self):
        self.feed([True] * 5)
        self.tracker.reset()
        state = self.tracker.get_state(0)
        self.assert_unknown(state, "initial")
        self.assertIsNone(state.boot_id)
        self.assertIsNone(state.frame_id)
        self.assertEqual(self.feed([True]).window_count, 1)
