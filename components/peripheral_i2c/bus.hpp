#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace petfeeder::peripheral {

enum class Result { Ok, InvalidAddress, NoDevice, Timeout, Bus, Crc, LinesLow, AddressConflict, WriteFailed };
enum class Slot { Sensor, Display };

constexpr bool valid_address(uint8_t address)
{
    return address >= 0x08 && address <= 0x77;
}

// Zero means the slot is disabled. The backend owns the platform API calls.
template <class Backend>
class Bus {
public:
    Bus(Backend &backend, uint8_t sensor, uint8_t display)
        : backend_(backend), addresses_{sensor, display} {}
    Bus(const Bus &) = delete;
    Bus &operator=(const Bus &) = delete;

    ~Bus()
    {
        disconnect(Slot::Sensor);
        disconnect(Slot::Display);
        if (handle_) {
            backend_.destroy(handle_);
        }
    }

    Result init()
    {
        const auto [sensor, display] = addresses_;
        if ((sensor && !valid_address(sensor)) || (display && !valid_address(display)) ||
            (sensor && sensor == display)) {
            return Result::InvalidAddress;
        }
        return handle_ ? Result::Ok : backend_.create(handle_);
    }

    Result connect(Slot slot)
    {
        const auto index = static_cast<std::size_t>(slot);
        const auto address = addresses_[index];
        if (!handle_ || !address) {
            return Result::Bus;
        }
        if (devices_[index]) {
            return Result::Ok;
        }
        const auto result = backend_.probe(handle_, address, short_timeout_ms);
        return result == Result::Ok ? backend_.add(handle_, address, devices_[index]) : result;
    }

    // This path owns only the display slot. Probe both candidates even if the
    // first ACKs so two distinct responding addresses fail closed.
    Result connect_single_oled()
    {
        auto &device = devices_[static_cast<std::size_t>(Slot::Display)];
        if (!handle_ || addresses_[0] || device) return Result::Bus;
        const auto first = backend_.probe(handle_, 0x3c, short_timeout_ms);
        if (first != Result::Ok && first != Result::NoDevice) return first;
        const auto second = backend_.probe(handle_, 0x3d, short_timeout_ms);
        if (second != Result::Ok && second != Result::NoDevice) return second;
        if (first == second) return first == Result::Ok ? Result::AddressConflict : Result::NoDevice;
        auto &address = addresses_[static_cast<std::size_t>(Slot::Display)];
        address = first == Result::Ok ? 0x3c : 0x3d;
        return backend_.add(handle_, address, device);
    }

    uint8_t display_address() const { return addresses_[static_cast<std::size_t>(Slot::Display)]; }

    Result write_oled(const uint8_t *data, std::size_t size, bool pixels)
    {
        auto device = devices_[static_cast<std::size_t>(Slot::Display)];
        if (!device) return Result::NoDevice;
        const auto result = pixels ? backend_.write_frame(device, data, size, 40)
                                   : backend_.write(device, data, size, 40);
        if (result == Result::Ok) return result;
        if (!backend_.lines_high()) return Result::LinesLow;
        return result == Result::Timeout ? result : Result::WriteFailed;
    }

    void disconnect(Slot slot)
    {
        auto &device = devices_[static_cast<std::size_t>(slot)];
        if (device && backend_.remove(device)) {
            device = {};
        }
    }

    Result write(Slot slot, const uint8_t *data, std::size_t size)
    {
        auto device = devices_[static_cast<std::size_t>(slot)];
        return device ? diagnose(slot, backend_.write(device, data, size, short_timeout_ms))
                      : Result::NoDevice;
    }

    Result read(Slot slot, uint8_t *data, std::size_t size)
    {
        auto device = devices_[static_cast<std::size_t>(slot)];
        return device ? diagnose(slot, backend_.read(device, data, size, short_timeout_ms))
                      : Result::NoDevice;
    }

    Result write_frame(const uint8_t *data, std::size_t size)
    {
        auto device = devices_[static_cast<std::size_t>(Slot::Display)];
        // Full 1024-byte transfer takes about 93 ms at 100 kHz.
        return device ? diagnose(Slot::Display, backend_.write_frame(device, data, size, 150))
                      : Result::NoDevice;
    }

private:
    Result diagnose(Slot slot, Result result)
    {
        if (result == Result::Bus) {
            // IDF synchronous transfers can report INVALID_STATE for both NACK
            // and timeout. A targeted probe distinguishes a persistent bus fault.
            const auto probe = backend_.probe(handle_, addresses_[static_cast<std::size_t>(slot)],
                                              short_timeout_ms);
            if (probe == Result::NoDevice || probe == Result::Timeout) {
                return probe;
            }
        }
        return result;
    }

    static constexpr int short_timeout_ms = 50;
    Backend &backend_;
    std::array<uint8_t, 2> addresses_;
    typename Backend::Handle handle_{};
    std::array<typename Backend::Device, 2> devices_{};
};
}
