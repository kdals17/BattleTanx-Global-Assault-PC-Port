// ROM-free witness for the replay runner. This is not a campaign simulation.
#include "btga/campaign_replay.hpp"
#include "btga/controller_pak.hpp"

#include <array>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <vector>

namespace {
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
    btga::CampaignReplay replay(dir, std::string_view(mode) == "verify");
    std::vector<std::uint8_t> ram(8U << 20);
    std::uint32_t state = replay.seed;
    for (unsigned i = 1; !replay.done(); ++i) {
        replay.begin();
        replay.poll();
        std::uint16_t buttons = i % 3;
        float x = i % 2 ? 0.5F : -0.5F, y = 1.0F;
        replay.sample(buttons, x, y);
        state = state * 33 + buttons + (x > 0) + (y > 0);
        std::memcpy(ram.data() + 0x114C80, &state, sizeof(state));
        replay.end(ram, true);
    }
    if (!replay.complete() || !save_reload(dir, state)) return 1;
    std::cout << "SYNTHETIC_SHUTDOWN pak_reloaded host_cleanup_complete\n";
}
