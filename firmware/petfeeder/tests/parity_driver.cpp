#include "roi.hpp"
#include "vision_state.hpp"

#include <array>
#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

using namespace petfeeder;

namespace {
double read_double()
{
    std::string value;
    std::cin >> value;
    return std::stod(value);
}

void compare_roi()
{
    int width, height;
    RoiConfig config;
    auto &roi = config.half_open_roi;
    std::cin >> width >> height >> config.width >> config.height
             >> roi.x1 >> roi.y1 >> roi.x2 >> roi.y2;
    config.confidence_threshold = read_double();
    config.overlap_threshold = read_double();
    config.min_area_ratio = read_double();

    size_t count;
    std::cin >> count;
    std::vector<Detection> detections(count);
    for (auto &det : detections) {
        int pet_class;
        std::cin >> pet_class;
        det.pet_class = static_cast<PetClass>(pet_class);
        det.score = read_double();
        auto &box = det.inclusive_box;
        std::cin >> box.x1 >> box.y1 >> box.x2 >> box.y2;
    }
    const auto result = evaluate_roi(detections.data(), count, width, height, config);
    std::cout << result.valid << ' ' << result.pet_detected << ' ' << result.pet_in_roi_raw << '\n';
}

void print_state(const VisionState &state)
{
    static constexpr std::array presence{"UNKNOWN", "ABSENT", "PRESENT"};
    static constexpr std::array reasons{
        "initial", "accumulating", "enter_confirmed", "present", "exit_confirmed",
        "invalid_roi", "stale", "stale_recovery", "frame_gap", "invalid_time",
        "inconsistent_roi_flags", "invalid_config", "capture_error", "decode_error",
        "inference_error"
    };
    std::cout << state.valid << ' ' << presence.at(static_cast<size_t>(state.state)) << ' '
              << state.pet_present << ' ' << state.pet_detected << ' ' << state.pet_in_roi_raw << ' ';
    if (state.has_frame) {
        std::cout << state.frame_id;
    } else {
        std::cout << "None";
    }
    std::cout << ' ' << state.window_count << ' ' << state.positive_count << ' '
              << state.consecutive_negative << ' ' << reasons.at(static_cast<size_t>(state.reason))
              << '\n';
}

void compare_state()
{
    VisionConfig config;
    size_t count;
    std::cin >> config.window_size >> config.enter_required_frames >> config.exit_consecutive_frames
             >> config.stale_timeout_ms >> count;
    VisionStateTracker tracker(config);
    for (size_t i = 0; i < count; ++i) {
        char op;
        int64_t time;
        std::cin >> op >> time;
        if (op == 'T') {
            print_state(tracker.tick(time));
        } else if (op == 'R') {
            tracker.reset();
            print_state(tracker.tick(time));
        } else if (op == 'U') {
            uint32_t frame;
            RoiFrameResult roi;
            std::cin >> frame >> roi.valid >> roi.pet_detected >> roi.pet_in_roi_raw;
            print_state(tracker.update(roi, frame, time, time));
        } else {
            std::exit(2);
        }
    }
}
}

int main()
{
    for (char command; std::cin >> command;) {
        switch (command) {
        case 'G': compare_roi(); break;
        case 'S': compare_state(); break;
        default: return 2;
        }
        if (!std::cin) {
            return 2;
        }
    }
}
