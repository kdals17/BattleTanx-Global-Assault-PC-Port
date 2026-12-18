// ROM-free witness for the replay runner. This is not a campaign simulation.
#include "btga/campaign_replay.hpp"
#include "btga/controller_pak.hpp"
#include "btga/campaign_presentation.hpp"
#include "btga/gameplay_digest.hpp"

#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <vector>

namespace {
unsigned samples = 0;
bool read_input(int controller, std::uint16_t* buttons, float* x, float* y) {
    if (controller != 0) return false;
    *buttons = ++samples % 3;
    *x = samples % 2 ? 0.5F : -0.5F;
    *y = 1.0F;
    return true;
}

bool save_reload(const std::filesystem::path& directory, std::uint32_t state) {
    using Pak = btga::ControllerPak;
    Pak original, restored;
    Pak::Name name{.company_code = 1, .game_code = 18};
    int slot = -1;
    std::array<std::uint8_t, Pak::block_size> data{}, readback{};
    std::memcpy(data.data(), &state, sizeof(state));
    if (original.allocate(name, Pak::page_size, slot) != Pak::Error::none ||
        original.write(slot, 0, data) != Pak::Error::none) return false;
    const auto path = directory / "synthetic.mpk";
    const auto bytes = original.image();
    std::ofstream(path, std::ios::binary).write(reinterpret_cast<const char*>(bytes.data()), bytes.size());
    std::array<std::uint8_t, Pak::image_size> image{};
    std::ifstream input(path, std::ios::binary);
    return input.read(reinterpret_cast<char*>(image.data()), image.size()) &&
           restored.import_image(image) && restored.find(name, slot) == Pak::Error::none &&
           restored.read(slot, 0, readback) == Pak::Error::none && data == readback;
}
}

int main() {
    const char* dir = std::getenv("BTGA_DATA_DIR");
    const char* mode = std::getenv("BTGA_CAMPAIGN_QA");
    if (!dir || !mode || !std::filesystem::is_regular_file(std::filesystem::path(dir) / "qa.isolated"))
        return 2;
    const bool verify = std::string_view(mode) == "verify";
    btga::CampaignReplay replay(dir, verify, read_input);
    std::vector<std::uint8_t> ram(8U << 20);
    const auto put = [&](unsigned offset, std::uint32_t word) {
        std::memcpy(ram.data() + offset, &word, sizeof(word));
    };
    std::uint32_t state = replay.seed_step();
    // Setup takes different numbers of guest dispatches on each side.
    for (unsigned i = 0; i < (verify ? 9u : 5u); ++i) {
        replay.poll();
        replay.begin(ram, false);
    }
    put(0x219498, 0x80050000);
    put(0x2195DC, 1);
    put(0x2195CC, 3);
    ram[0x2194A4 ^ 3] = ram[0x2194A5 ^ 3] = 1;
    put(0x3A8310, 3);
    put(0x1254C0 + 3 * 4, 0x80124B80);
    put(0x21958C, 0x80124B80);
    put(0x117EB4, 1);
    if (!btga::active_campaign_mission_one(ram)) return 1;
    for (const auto offset : {0x2195DC, 0x2195CC, 0x117EB4, 0x21958C, 0x3A8310}) {
        auto altered = ram;
        altered[offset] ^= 1;
        if (btga::active_campaign_mission_one(altered)) return 1;
    }
    const auto before = btga::campaign_progress_digest(ram);
    put(0x3A8314, 42);
    if (btga::campaign_progress_digest(ram) == before) return 1;

    for (unsigned i = 1; !replay.done(); ++i) {
        replay.begin(ram, true);
        std::uint16_t buttons{};
        float x{}, y{};
        // One read on record, multiple reads and irregular polls on replay.
        for (unsigned j = 0; j < (verify ? 2 + i % 4 : 1); ++j) {
            if (!verify || i % 7) replay.poll();
            const auto old = buttons;
            const float old_x = x, old_y = y;
            replay.sample(buttons, x, y);
            if (j && (buttons != old || x != old_x || y != old_y)) return 1;
        }
        state = state * 33 + buttons + (x > 0) + (y > 0);
        put(0x114C80, state);
        put(0x3A8314, state);
        put(0x21945C, i);
        replay.end(ram);
    }
    if (samples != (verify ? 0u : 95u)) return 1;
    if (!replay.complete() || !save_reload(dir, state)) return 1;
    std::cout << "SYNTHETIC_SHUTDOWN pak_reloaded host_cleanup_complete\n";
}
