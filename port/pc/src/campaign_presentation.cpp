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
constexpr std::size_t view_distance = 0x23A060;
constexpr float wide_lateral = 0.75F;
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

float load_float(std::span<const std::uint8_t> memory, std::size_t offset) {
    return std::bit_cast<float>(load_word(memory, offset));
}

bool is_drive_view(std::span<const std::uint8_t> memory) {
    return active_gameplay(memory) && memory[humans ^ 3] == 1 && memory[players ^ 3] == 1 &&
           memory[(first_view + 0x24) ^ 3] == 0;
}

bool eligible_peripheral_view(std::span<const std::uint8_t> memory, std::uint32_t view, unsigned kind) {
    return view == 0x80000000U + first_view && is_drive_view(memory) &&
           memory[(first_view + 0x25) ^ 3] == kind;
}

std::array<float, 2> to_view(std::span<const std::uint8_t> memory, float x, float y) {
    x += load_float(memory, first_view + 0x18);
    y += load_float(memory, first_view + 0x1C);
    return {load_float(memory, first_view + 0x10) * x - load_float(memory, first_view + 0x14) * y,
            load_float(memory, first_view + 0x08) * y + load_float(memory, first_view + 0x0C) * x};
}

// The retail footprint test first checks corners and then tests edges which
// cross a side plane. Keep those boundary rules and scale only lateral X.
bool overlaps_view(const std::array<std::array<float, 2>, 4>& points, float scale) {
    std::array<unsigned, 4> codes{};
    unsigned common = 7;
    for (unsigned i = 0; i < points.size(); ++i) {
        const auto [lateral, depth] = points[i];
        const float side = lateral * scale;
        if (depth >= 0.0F && std::abs(side) < depth) return true;
        codes[i] = (side > 0.0F ? 1U : 2U) | (depth < 0.0F ? 4U : 0U);
        common &= codes[i];
    }
    if (common) return false;
    for (unsigned i = 0; i < points.size(); ++i) {
        const auto next = (i + 1) % points.size();
        if ((codes[i] | codes[next]) == 3) return true;
        if ((codes[i] ^ codes[next]) == 7) {
            const auto [x, y] = points[i];
            const auto [nx, ny] = points[next];
            if (-x / (nx - x) * (ny - y) + y > 0.0F) return true;
        }
    }
    return false;
}

} // namespace

// USA Rev 0 func_8009AE38 selects campaign initialization for mode 1.
// Confirm the installed level as well as the progress table (func_8009A6F8).
bool active_campaign_mission_one(std::span<const std::uint8_t> rdram) {
    if (rdram.size() < campaign_index + 4 || !active_gameplay(rdram) ||
        load_word(rdram, camera_mode) != 1 || rdram[humans ^ 3] != 1 ||
        rdram[players ^ 3] != 1 || load_word(rdram, 0x21958C) != first_mission_config) return false;
    const auto index = load_word(rdram, campaign_index);
    return index < 34 && load_word(rdram, campaign_entries + index * 4) == first_mission_config;
}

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

bool recover_peripheral_radius(std::span<const std::uint8_t> memory, std::uint32_t view,
                               float x, float y, float radius, unsigned kind) {
    if (memory.size() < view_distance + 4 || !eligible_peripheral_view(memory, view, kind) ||
        !std::isfinite(radius) || radius < 0.0F) return false;
    const auto dx = std::abs(load_float(memory, first_view) - x);
    const auto dy = std::abs(load_float(memory, first_view + 4) - y);
    const float limit = static_cast<float>(std::bit_cast<std::int32_t>(load_word(memory, view_distance)));
    if (std::max(dx, dy) + std::min(dx, dy) * 3.0F / 8.0F > limit + radius) return false;
    const auto [lateral, depth] = to_view(memory, x, y);
    const auto margin = radius * 1.5;
    const auto side = std::abs(lateral);
    return depth + margin > 0.0 && side - margin >= depth && side * wide_lateral - margin < depth;
}

bool recover_peripheral_footprint(std::span<const std::uint8_t> memory, std::uint32_t view,
                                  std::uint32_t points, unsigned kind) {
    if (!eligible_peripheral_view(memory, view, kind) || points < 0x80000000U || (points & 3))
        return false;
    const std::size_t offset = points - 0x80000000U;
    if (offset > memory.size() || memory.size() - offset < 32) return false;
    std::array<std::array<float, 2>, 4> projected{};
    for (unsigned i = 0; i < projected.size(); ++i) {
        projected[i] = to_view(memory, load_float(memory, offset + i * 8),
                               load_float(memory, offset + i * 8 + 4));
        if (!std::isfinite(projected[i][0]) || !std::isfinite(projected[i][1])) return false;
    }
    return overlaps_view(projected, wide_lateral) && !overlaps_view(projected, 1.0F);
}

void note_peripheral_draw(bool vehicle) {
    const std::lock_guard lock(timing_mutex);
    if (vehicle) ++timing.peripheral_vehicle_draws;
    else ++timing.peripheral_other_draws;
}

WideWorldView::WideWorldView(std::span<std::uint8_t> rdram) {
    if (!is_drive_view(rdram)) return;
    const auto x = load_word(rdram, first_view + 0x10);
    const auto y = load_word(rdram, first_view + 0x14);
    const float ax = std::bit_cast<float>(x);
    const float ay = std::bit_cast<float>(y);
    if (!std::isfinite(ax) || !std::isfinite(ay) || (ax == 0.0F && ay == 0.0F)) return;
    // The horizontal test is abs(lateral) < depth. Rescale only the lateral
    // projection by (4/3)/(16/9) so its limits match the RT64 side planes.
    original_ = {x, y};
    axes_ = rdram.subspan(first_view + 0x10, sizeof(original_));
    const std::array scaled{ax * wide_lateral, ay * wide_lateral};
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
