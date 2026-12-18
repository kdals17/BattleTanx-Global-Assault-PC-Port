#include "btga/campaign_replay.hpp"
#include "btga/gameplay_digest.hpp"

#include <bit>
#include <cmath>
#include <cstdio>
#include <stdexcept>

namespace btga {
std::unique_ptr<CampaignReplay> campaign_replay;

CampaignReplay::CampaignReplay(const std::filesystem::path& directory, bool playback)
    : states_(directory / "qa.states"), playback_(playback) {
    if (playback) inputs_.open(directory / "qa.inputs");
    else recording_.open(directory / "qa.inputs");
    if (!states_ || (playback ? !inputs_ : !recording_))
        throw std::runtime_error("Cannot open isolated campaign fixture");
}

void CampaignReplay::stop(const char* reason) {
    std::fprintf(stderr, "BTGA_QA stopped tick=%u poll=%u reason=%s\n", tick_, poll_, reason);
    failed_ = true;
    finished_ = true;
}

void CampaignReplay::poll() {
    if (done()) return;
    if (++poll_ > 18000) return stop("poll_budget");
    if (poll_ % 60 == 0) std::fprintf(stderr, "BTGA_QA poll=%u\n", poll_);
}

void CampaignReplay::sample(std::uint16_t& buttons, float& x, float& y) {
    if (done()) return;
    if (++samples_ > 18000) return stop("sample_budget");
    if (playback_) {
        unsigned tick, poll, mask;
        std::uint32_t xb, yb;
        if (!(inputs_ >> tick >> poll >> mask >> xb >> yb) || mask > 65535)
            return stop("invalid_or_exhausted_input");
        if (tick != tick_ || poll != poll_) return stop("input_timing");
        buttons = static_cast<std::uint16_t>(mask);
        x = std::bit_cast<float>(xb);
        y = std::bit_cast<float>(yb);
        if (!(std::abs(x) <= 1 && std::abs(y) <= 1)) {
            x = y = 0;
            return stop("invalid_axis");
        }
    } else {
        recording_ << tick_ << ' ' << poll_ << ' ' << buttons << ' '
                   << std::bit_cast<std::uint32_t>(x) << ' ' << std::bit_cast<std::uint32_t>(y) << '\n';
    }
}

void CampaignReplay::begin() {
    if (!done() && ++tick_ > 9000) stop("tick_budget");
}

void CampaignReplay::end(std::span<const std::uint8_t> memory, bool active_mission_one) {
    if (done()) return;
    if (active_mission_one) ++active_;
    if (tick_ % 15 != 0 && !active_mission_one) return;
    const auto d = gameplay_state_digests(memory);
    states_ << tick_ << ' ' << active_ << ' ' << poll_ << ' ' << d.combined << ' '
            << d.tasks << ' ' << d.objects << ' ' << d.player_gameplay << ' '
            << d.random_seed << ' ' << d.frame_counter << std::endl;
    if (!states_) return stop("write_error");
    if (active_ < 90) return;
    if (playback_) {
        inputs_ >> std::ws;
        if (!inputs_.eof()) return stop("unused_input");
    } else if (!recording_.flush()) {
        return stop("write_error");
    }
    finished_ = true;
}
} // namespace btga
