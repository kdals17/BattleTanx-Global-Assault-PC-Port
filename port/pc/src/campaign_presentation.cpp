#include "btga/campaign_presentation.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>
#include <mutex>

namespace btga {
namespace {

constexpr std::size_t world = 0x219498;
constexpr std::size_t humans = 0x2194A4;
constexpr std::size_t players = 0x2194A5;
constexpr std::size_t first_view = 0x2194B4;
constexpr std::size_t camera_mode = 0x117EB4;
constexpr std::size_t game_clock = 0x21945C;
constexpr std::size_t guest_os_clock_rate = 0x126E50;
constexpr std::size_t update_mode = 0x2195CC;
constexpr std::size_t game_mode = 0x2195DC;
// The USA Rev 0 progress index includes story cards. Identify the first
// playable entry by the configuration pointer used by func_800E9424.
constexpr std::size_t campaign_index = 0x3A8310;
constexpr std::size_t campaign_entries = 0x1254C0;
constexpr std::uint32_t first_mission_config = 0x80124B80;
constexpr std::size_t visibility_columns = 0x237180;
constexpr std::size_t column_count = 3 * 100;
constexpr std::size_t column_size = 8;
constexpr std::uint32_t empty_weight = std::bit_cast<std::uint32_t>(1.0e8F);
constexpr unsigned view_count = 4;

std::mutex timing_mutex;
GuestTiming timing;

std::uint32_t load_word(std::span<const std::uint8_t> memory, std::size_t offset) {
    std::uint32_t word;
    std::memcpy(&word, memory.data() + offset, sizeof(word));
    return word;
}

bool active_gameplay(std::span<const std::uint8_t> rdram) {
    return rdram.size() >= game_mode + 4 &&
           load_word(rdram, world) != 0 && rdram[humans ^ 3] != 0 &&
           load_word(rdram, game_mode) == 1 && load_word(rdram, update_mode) == 3 &&
           load_word(rdram, camera_mode) != 10; // Scripted sequence camera.
}

} // namespace

void observe_guest_update(std::span<const std::uint8_t> rdram) {
    if (rdram.size() < game_mode + 4) return;
    const std::lock_guard lock(timing_mutex);
    ++timing.updates;
    timing.active = active_gameplay(rdram);
    if (timing.active) ++timing.active_updates;
    timing.mission_one = false;
    if (timing.active && rdram[humans ^ 3] == 1 && rdram[players ^ 3] == 1 &&
        rdram.size() >= campaign_index + 4) {
        const auto index = load_word(rdram, campaign_index);
        timing.mission_one = index < 34 && load_word(rdram, campaign_entries + index * 4) == first_mission_config;
    }
    timing.game_clock_ticks = load_word(rdram, game_clock);
    timing.guest_clock_rate_hz = (std::uint64_t{load_word(rdram, guest_os_clock_rate)} << 32) |
                                 load_word(rdram, guest_os_clock_rate + 4);
    timing.observed = std::chrono::steady_clock::now();
}

GuestTiming guest_timing() {
    const std::lock_guard lock(timing_mutex);
    return timing;
}

WideWorldView::WideWorldView(std::span<std::uint8_t> rdram) {
    if (!active_gameplay(rdram) || rdram[humans ^ 3] != 1 || rdram[players ^ 3] != 1 ||
        rdram[(first_view + 0x24) ^ 3] != 0) return;
    const auto x = load_word(rdram, first_view + 0x10);
    const auto y = load_word(rdram, first_view + 0x14);
    const float ax = std::bit_cast<float>(x);
    const float ay = std::bit_cast<float>(y);
    if (!std::isfinite(ax) || !std::isfinite(ay) || (ax == 0.0F && ay == 0.0F)) return;
    // The horizontal test is abs(lateral) < depth. Rescale only the lateral
    // projection by (4/3)/(16/9) so its limits match the RT64 side planes.
    original_ = {x, y};
    axes_ = rdram.subspan(first_view + 0x10, sizeof(original_));
    const std::array scaled{ax * 0.75F, ay * 0.75F};
    std::memcpy(axes_.data(), scaled.data(), sizeof(scaled));
    const std::lock_guard lock(timing_mutex);
    ++timing.world_draws;
}

WideWorldView::~WideWorldView() {
    if (!axes_.empty()) std::memcpy(axes_.data(), original_.data(), sizeof(original_));
}

bool collect_wide_world_objects(std::span<std::uint8_t> rdram, std::uint32_t output,
                                std::uint32_t view, std::uint32_t& count) {
    std::array<std::uint32_t, 256> selected{};
    if (view >= view_count || output < 0x80000000U || (output & 3)) return false;
    const std::size_t start = visibility_columns + view * column_count * column_size;
    const std::size_t destination = output - 0x80000000U;
    if (rdram.size() < start + column_count * column_size ||
        destination > rdram.size() || rdram.size() - destination < sizeof(selected)) return false;

    count = 0;
    for (std::size_t column = 0; column < column_count; ++column) {
        const auto at = start + column * column_size;
        if (load_word(rdram, at) == empty_weight) continue;
        const auto value = load_word(rdram, at + 4);
        const auto end = selected.begin() + count;
        if (std::find(selected.begin(), end, value) != end) continue;
        if (count == selected.size()) {
            const std::lock_guard lock(timing_mutex);
            ++timing.visibility_cap_hits;
            break;
        }
        selected[count++] = value;
    }
    std::memcpy(rdram.data() + destination, selected.data(), count * sizeof(selected[0]));
    return true;
}

} // namespace btga
