#pragma once
#include "weight_channel.hpp"
#include <cstddef>
#include <cstring>

namespace petfeeder::hx711 {
// Separate deployment namespace. Keep the S08 payload intact; flags=0 is a tombstone.
struct Record {
    Calibration data{};
    uint32_t version = 2;
    uint32_t revision = 0;
    uint32_t crc = 0;
    uint32_t reserved = 0;

    uint32_t checksum() const
    {
        const auto *p = reinterpret_cast<const unsigned char *>(this);
        uint32_t value = UINT32_MAX;
        for (size_t i = 0; i < offsetof(Record, crc); ++i) {
            value ^= p[i];
            for (int j = 0; j < 8; ++j)
                value = (value >> 1) ^ ((value & 1) ? 0xedb88320U : 0U);
        }
        return ~value;
    }

    bool valid(Channel id) const
    {
        if (version != 2 || !revision || reserved || crc != checksum() ||
            data.channel != id || data.version != Calibration::current_version) return false;
        return data.flags ? valid_calibration(data, id)
                          : data.tare_offset == 0 && data.counts_per_gram == 0;
    }

    bool install(WeightChannel &target, Channel id, bool saved, bool manual_tare) const
    {
        if (!saved || !valid(id)) return false;
        if (data.flags) target.apply_calibration(data, manual_tare);
        else target.restore(nullptr, system_state::CalibrationStatus::Missing);
        target.set_revision(revision);
        return true;
    }
};
static_assert(sizeof(Record) == 32 && offsetof(Record, crc) == 24);

// ESP-IDF returns zero on success. Never treat a short read as a full record.
template<class Set, class Commit, class Get>
int save_verified(const Record &candidate, int mismatch, Set set, Commit commit, Get get)
{
    int error = set();
    if (error) return error;
    error = commit();
    if (error) return error;
    Record check;
    size_t size = sizeof(check);
    error = get(check, size);
    if (error) return error;
    return size == sizeof(check) && !std::memcmp(&check, &candidate, size) ? 0 : mismatch;
}
}
