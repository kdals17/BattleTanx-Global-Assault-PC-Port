#pragma once

#include <array>
#include <chrono>
#include <cstdint>
#include <span>

namespace btga {

struct GuestTiming {
    std::uint64_t updates = 0;
    std::uint64_t active_updates = 0;
    std::uint32_t game_clock_ticks = 0;
    std::uint64_t guest_clock_rate_hz = 0;
    std::uint64_t world_draws = 0;
    std::uint64_t visibility_cap_hits = 0;
    std::uint64_t peripheral_vehicle_draws = 0;
    std::uint64_t peripheral_other_draws = 0;
    bool active = false;
    bool mission_one = false;
    std::chrono::steady_clock::time_point observed{};
};

bool active_campaign_mission_one(std::span<const std::uint8_t> rdram);
void observe_guest_update(std::span<const std::uint8_t> rdram);
GuestTiming guest_timing();

// True only for draw calls recovered by the 16:9 horizontal extension.
bool recover_peripheral_radius(std::span<const std::uint8_t> memory, std::uint32_t view,
                               float x, float y, float radius, unsigned kind);
bool recover_peripheral_footprint(std::span<const std::uint8_t> memory, std::uint32_t view,
                                  std::uint32_t points, unsigned kind);
void note_peripheral_draw(bool vehicle);

class WideWorldView {
public:
    explicit WideWorldView(std::span<std::uint8_t> rdram);
    ~WideWorldView();
    WideWorldView(const WideWorldView&) = delete;
    WideWorldView& operator=(const WideWorldView&) = delete;
    explicit operator bool() const { return !axes_.empty(); }

private:
    std::span<std::uint8_t> axes_;
    std::array<std::uint32_t, 2> original_{};
};

// The stock collector has 300 candidate columns and its caller allocates 256
// output slots. A wider view can expose more distinct objects in those columns.
bool collect_wide_world_objects(std::span<std::uint8_t> rdram, std::uint32_t output,
                                std::uint32_t view, std::uint32_t& count);

} // namespace btga
