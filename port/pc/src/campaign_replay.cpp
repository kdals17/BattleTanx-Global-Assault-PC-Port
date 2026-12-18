#include "btga/campaign_replay.hpp"
#include "btga/campaign_presentation.hpp"
#include "btga/gameplay_digest.hpp"

#include <bit>
#include <cmath>
#include <cstdio>
#include <stdexcept>

namespace btga {
std::unique_ptr<CampaignReplay> campaign_replay;

CampaignReplay::CampaignReplay(const std::filesystem::path& directory, bool playback, InputReader reader)
    : states_(directory / "qa.states"), trace_(directory / "qa.trace"),
      playback_(playback), reader_(reader) {
    if (!states_ || !trace_) throw std::runtime_error("Cannot open isolated campaign evidence");
    if (!playback) {
        recording_.open(directory / "qa.inputs");
        if (!recording_ || !reader) throw std::runtime_error("Cannot record campaign inputs");
        return;
    }
    std::ifstream inputs(directory / "qa.inputs");
    if (!inputs) throw std::runtime_error("Missing campaign inputs");
    while (inputs >> std::ws && !inputs.eof()) {
        unsigned phase, tick, mask;
        std::uint32_t xb, yb;
        if (!(inputs >> phase >> tick >> mask >> xb >> yb) || phase > 1 || mask > 65535)
            throw std::runtime_error("Invalid campaign input");
        auto& stream = phase ? mission_ : setup_;
        Input sample{static_cast<std::uint16_t>(mask), std::bit_cast<float>(xb), std::bit_cast<float>(yb)};
        if (tick != stream.size() + 1 || tick > (phase ? 90u : 9000u) ||
            (!phase && !mission_.empty()) || !(std::abs(sample.x) <= 1 && std::abs(sample.y) <= 1))
            throw std::runtime_error("Invalid campaign tick or axis");
        stream.push_back(sample);
    }
    if (mission_.size() != 90) throw std::runtime_error("Incomplete mission input");
}

void CampaignReplay::stop(const char* reason) {
    std::fprintf(stderr, "BTGA_QA stopped tick=%u poll=%u reason=%s\n", tick_, poll_, reason);
    failed_ = true;
    finished_ = true;
}

std::uint32_t CampaignReplay::seed_step() {
    ++seed_calls_;
    std::fprintf(stderr, "BTGA_QA seed_hook=%u value=%u\n", seed_calls_, seed);
    return seed;
}

void CampaignReplay::poll() {
    if (done()) return;
    if (++poll_ % 60 == 0) std::fprintf(stderr, "BTGA_QA poll=%u\n", poll_);
}

void CampaignReplay::sample(std::uint16_t& buttons, float& x, float& y) {
    buttons = current_.buttons;
    x = current_.x;
    y = current_.y;
    if (tick_ && !done()) ++reads_;
}

void CampaignReplay::begin(std::span<const std::uint8_t> memory, bool game_update) {
    if (done()) return;
    const bool active = game_update && active_campaign_mission_one(memory);
    if (tick_ && !active) return stop("activity_lost");
    if (active && !seed_calls_) return stop("seed_hook_missing");
    const unsigned index = active ? ++tick_ : ++setup_tick_;
    if (index > (active ? 90u : 9000u)) return stop("tick_budget");

    // Sample exactly once per guest dispatch, even on ticks with no SI reads.
    // Setup can end earlier or later on another host. Never let its counter
    // select a mission input. Neutral input covers excess loading updates.
    current_ = {};
    if (playback_) {
        const auto& stream = active ? mission_ : setup_;
        if (index <= stream.size()) current_ = stream[index - 1];
    } else {
        if (!reader_(0, &current_.buttons, &current_.x, &current_.y)) return stop("input_missing");
        recording_ << active << ' ' << index << ' ' << current_.buttons << ' '
                   << std::bit_cast<std::uint32_t>(current_.x) << ' '
                   << std::bit_cast<std::uint32_t>(current_.y) << '\n';
    }
    // Poll and read counts are diagnostics only. Never compare them as state.
    trace_ << game_update << ' ' << setup_tick_ << ' ' << tick_ << ' ' << poll_ << ' ' << reads_ << '\n';
}

void CampaignReplay::end(std::span<const std::uint8_t> memory) {
    if (done() || !tick_) return;
    if (!active_campaign_mission_one(memory)) return stop("activity_lost");
    const auto d = gameplay_state_digests(memory);
    states_ << tick_ << ' ' << d.combined << ' ' << d.tasks << ' ' << d.objects << ' '
            << d.player_gameplay << ' ' << d.random_seed << ' ' << d.frame_counter << ' '
            << campaign_progress_digest(memory) << ' ' << d.player_headers << ' '
            << d.team_info << ' ' << seed_calls_ << std::endl;
    if (!states_) return stop("write_error");
    if (tick_ < 90) return;
    if (!reads_) return stop("input_timing");
    if (!trace_.flush() || (!playback_ && !recording_.flush())) return stop("write_error");
    finished_ = true;
}
} // namespace btga
