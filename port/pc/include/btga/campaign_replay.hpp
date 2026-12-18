#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <memory>
#include <span>
#include <vector>

namespace btga {

// Guest callbacks are serialized by the cooperative N64 scheduler. Only
// finished crosses to the host loop. Install before start and read after joins.
class CampaignReplay {
public:
    using InputReader = bool (*)(int, std::uint16_t*, float*, float*);
    static constexpr std::uint32_t seed = 18001;
    CampaignReplay(const std::filesystem::path& directory, bool playback, InputReader reader);
    std::uint32_t seed_step();
    void poll();
    void sample(std::uint16_t& buttons, float& x, float& y);
    void begin(std::span<const std::uint8_t> memory, bool game_update);
    void end(std::span<const std::uint8_t> memory);
    bool done() const { return finished_.load(); }
    bool complete() const { return done() && !failed_ && tick_ == 90 && seed_calls_ && reads_; }

private:
    struct Input {
        std::uint16_t buttons{};
        float x{}, y{};
    };
    void stop(const char* reason);
    std::ofstream states_, recording_, trace_;
    const bool playback_;
    InputReader reader_;
    std::vector<Input> setup_, mission_;
    Input current_;
    std::atomic<bool> finished_{false};
    bool failed_ = false;
    unsigned setup_tick_ = 0, tick_ = 0, poll_ = 0, reads_ = 0, seed_calls_ = 0;
};
extern std::unique_ptr<CampaignReplay> campaign_replay;

} // namespace btga
