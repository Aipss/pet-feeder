#include "roi.hpp"
#include "vision_state.hpp"

#undef NDEBUG
#include <cassert>
#include <cmath>
#include <limits>

using namespace petfeeder;

namespace {
constexpr RoiFrameResult positive{true, true, true};
constexpr RoiFrameResult negative{true, false, false};

void test_roi()
{
    const auto empty = evaluate_roi(nullptr, 0, 320, 240);
    assert(empty.valid && !empty.pet_detected && !empty.pet_in_roi_raw);
    assert(!evaluate_roi(nullptr, 1, 320, 240).valid);

    Detection cat{PetClass::Cat, 0.6, {0, 152, 9, 161}};
    assert(evaluate_roi(&cat, 1, 320, 240).pet_in_roi_raw); // Exactly 20 of 100 pixels.
    cat.score = std::nextafter(0.6, 0.0);
    assert(!evaluate_roi(&cat, 1, 320, 240).pet_detected);
    cat.score = 0.6;
    RoiConfig config;
    config.overlap_threshold = std::nextafter(0.2, 1.0);
    assert(!evaluate_roi(&cat, 1, 320, 240, config).pet_in_roi_raw);
    config = {};
    config.min_area_ratio = 100.0 / (320 * 240);
    assert(evaluate_roi(&cat, 1, 320, 240, config).pet_in_roi_raw);
    config.min_area_ratio = std::nextafter(config.min_area_ratio, 1.0);
    assert(!evaluate_roi(&cat, 1, 320, 240, config).pet_in_roi_raw);

    const Detection edge{PetClass::Dog, 0.9, {318, 238, std::numeric_limits<int>::max(),
                                             std::numeric_limits<int>::max()}};
    const Detection outside{PetClass::Cat, 0.8, {0, 0, 39, 159}};
    config = {};
    config.overlap_threshold = 0.0;
    const auto touches = evaluate_roi(&outside, 1, 320, 240, config);
    assert(touches.valid && touches.pet_detected && !touches.pet_in_roi_raw);
    const Detection invalid{PetClass::Cat, 0.9, {3, 1, 3, 5}};
    assert(!evaluate_roi(&invalid, 1, 320, 240).valid);
    const Detection mixed[]{invalid, outside, edge, edge};
    const auto result = evaluate_roi(mixed, 4, 320, 240);
    assert(result.valid && result.pet_detected && result.pet_in_roi_raw);
    config.half_open_roi.y2 = 241;
    assert(!evaluate_roi(mixed, 4, 320, 240, config).valid);
}

void test_state()
{
    VisionStateTracker tracker;
    assert(tracker.tick(0).state == Presence::Unknown);
    assert(tracker.update(positive, 1, 100, 100).state == Presence::Absent);
    assert(tracker.update(negative, 2, 200, 200).state == Presence::Absent);
    assert(tracker.update(positive, 3, 300, 300).state == Presence::Absent);
    assert(tracker.update(positive, 4, 400, 400).state == Presence::Absent);
    assert(tracker.update(negative, 5, 500, 500).pet_present);

    for (uint32_t i = 6; i < 10; ++i) {
        assert(tracker.update(negative, i, i * 100, i * 100).pet_present);
    }
    assert(tracker.update(positive, 9, 999, 999).consecutive_negative == 4);
    assert(tracker.update(positive, 8, 1000, 1000).consecutive_negative == 4);
    const auto exit = tracker.update(negative, 10, 1000, 1000);
    assert(exit.state == Presence::Absent && exit.reason == VisionReason::ExitConfirmed);

    assert(tracker.update(positive, 12, 1200, 1200).reason == VisionReason::FrameGap);
    assert(!tracker.update({}, 13, 1300, 1300).valid);
    assert(tracker.update(positive, 14, 1400, 1400).window_count == 1);

    tracker.reset();
    assert(!tracker.tick(0).has_frame);
    assert(tracker.update(positive, UINT32_MAX, 0, 0).window_count == 1);
    assert(tracker.update(positive, 0, 100, 100).window_count == 2);
    assert(tracker.update(positive, 0x80000000u, 150, 150).frame_id == 0);
    assert(tracker.tick(2099).valid);
    const auto expired = tracker.tick(2100);
    assert(!expired.valid && !expired.pet_present && expired.reason == VisionReason::Stale);
    assert(tracker.update(positive, 0, 2101, 2101).reason == VisionReason::Stale);

    for (const VisionConfig config : {VisionConfig{0, 1, 1, 1}, VisionConfig{33, 1, 1, 1},
                                     VisionConfig{2, 3, 1, 1}, VisionConfig{2, 1, -1, 1},
                                     VisionConfig{2, 1, 1, 0}}) {
        assert(!VisionStateTracker::valid_config(config));
        assert(VisionStateTracker(config).update(positive, 1, 0, 0).reason ==
               VisionReason::InvalidConfig);
    }
}

void test_capture_freshness()
{
    VisionStateTracker tracker({1, 1, 5, 2000});
    const auto accepted = tracker.update(positive, 1, 100, 300);
    assert(accepted.pet_present);
    assert(tracker.tick(2099).pet_present);
    const auto late = tracker.update(positive, 2, 105, 2105);
    assert(!late.valid && !late.pet_present && late.reason == VisionReason::Stale);
    const auto recovery = tracker.update(positive, 3, 2110, 2120);
    assert(recovery.pet_present && recovery.reason == VisionReason::EnterConfirmed);
    assert(tracker.tick(4110).reason == VisionReason::Stale);
    assert(tracker.update(positive, 4, 4120, 4111).reason == VisionReason::InvalidTime);
    assert(tracker.update(positive, 5, 4112, 4112).pet_present);
    assert(tracker.update(positive, 6, 4110, 4113).reason == VisionReason::InvalidTime);
    assert(tracker.invalidate(VisionReason::CaptureError).state == Presence::Unknown);
}
}

int main()
{
    test_roi();
    test_state();
    test_capture_freshness();
}
