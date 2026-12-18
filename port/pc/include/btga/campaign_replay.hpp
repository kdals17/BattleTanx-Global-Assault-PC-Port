#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <memory>
#include <span>

namespace btga {

// Guest callbacks are serialized by the cooperative N64 scheduler. Only
// finished crosses to the host loop. Install before start and read after joins.
class CampaignReplay {
public:
    static constexpr std::uint32_t seed = 18001;
    explicit CampaignReplay(const std::filesystem::path& directory, bool playback);
    void poll();
    void sample(std::uint16_t& buttons, float& x, float& y);
    void begin();
    void end(std::span<const std::uint8_t> memory, bool active_mission_one);
    bool playing() const { return playback_; }
    bool done() const { return finished_.load(); }
    bool complete() const { return done() && !failed_ && active_ == 90 && samples_ != 0; }

private:
    void stop(const char* reason);
    std::ofstream states_, recording_;
    std::ifstream inputs_;
    const bool playback_;
    std::atomic<bool> finished_{false};
    bool failed_ = false;
    unsigned tick_ = 0, poll_ = 0, active_ = 0, samples_ = 0;
};
extern std::unique_ptr<CampaignReplay> campaign_replay;

} // namespace btga
