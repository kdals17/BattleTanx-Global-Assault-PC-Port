#include "hle/rt64_application.h"
#include "hle/rt64_rdp.h"
#include "hle/rt64_state.h"

#include <SDL.h>

#include <array>
#include <atomic>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string_view>
#include <thread>
#include <vector>

int main(int argc, char **argv) {
    if (argc != 4) {
        std::cerr << "usage: btga_rt64_material_preview atlas.rgba capture-dir|- pack-dir|-\n";
        return 2;
    }
    if (SDL_Init(SDL_INIT_VIDEO) < 0) { std::cerr << SDL_GetError() << '\n'; return 2; }
    auto *window = SDL_CreateWindow("MOD-014 synthetic RT64", 0, 0, 960, 720, SDL_WINDOW_VULKAN);
    if (!window) { std::cerr << SDL_GetError() << '\n'; return 2; }
    std::vector<uint8_t> rdram(8U << 20);
    std::array<uint8_t, 4096> dmem{}, imem{};
    std::array<uint8_t, 64> header{};
    std::array<uint32_t, 8> dp{};
    uint32_t interrupt = 0;
    uint32_t viStatus = 0x00003203, viOrigin = 0x1000, viWidth = 320, viIntr = 0,
        viLine = 0, viTiming = 0, viVSync = 525, viHSync = 0, viLeap = 0,
        viHStart = (108 << 16) | 748, viVStart = (34 << 16) | 514, viBurst = 0,
        viXScale = 0x200, viYScale = 0x400;
    RT64::Application::Core core{window, header.data(), rdram.data(), dmem.data(), imem.data(),
        &interrupt, &dp[0], &dp[1], &dp[2], &dp[3], &dp[4], &dp[5], &dp[6], &dp[7], &viStatus,
        &viOrigin, &viWidth, &viIntr, &viLine, &viTiming, &viVSync, &viHSync, &viLeap,
        &viHStart, &viVStart, &viBurst, &viXScale, &viYScale, +[] {}};
    RT64::ApplicationConfiguration config;
    config.detectDataPath = false;
    config.useConfigurationFile = false;
    config.dataPath = std::filesystem::temp_directory_path() / "btga-synthetic-rt64";
    std::atomic<unsigned> submitted{0};
    config.frameCallback = [&](const RT64::PresentQueue::FrameSample& sample) {
        if (sample.submitted && sample.sourceWidth && sample.sourceHeight) ++submitted;
    };
    RT64::Application app(core, config);
    app.userConfig.graphicsAPI = RT64::UserConfiguration::GraphicsAPI::Vulkan;
    app.userConfig.resolution = RT64::UserConfiguration::Resolution::Manual;
    app.userConfig.resolutionMultiplier = 3;
    app.userConfig.filtering = RT64::UserConfiguration::Filtering::Linear;
    app.userConfig.upscale2D = RT64::UserConfiguration::Upscale2D::All;
    if (const auto result = app.setup(0); result != RT64::Application::SetupResult::Success) {
        std::cerr << "Setup result " << int(result) << '\n';
        return 2;
    }
    app.textureCache->trackReplacementHashes = true;
    if (std::string(argv[3]) != "-" &&
            !app.textureCache->loadReplacementDirectories({RT64::ReplacementDirectory(argv[3])})) return 3;
    if (std::string(argv[2]) != "-") {
        std::filesystem::create_directories(argv[2]);
        app.state->dumpingTexturesDirectory = argv[2];
        app.state->dumpTileMetadataOnly = true;
    }
    std::ifstream atlas(argv[1], std::ios::binary);
    // Guest memory is word-swapped on the host. The atlas is tightly packed RGBA8888.
    constexpr int sourceAddress = 0x80000;
    constexpr int tileBytes = 32 * 32 * 4;
    for (int byte = 0; byte < tileBytes * 10; byte++) {
        char channel;
        if (!atlas.get(channel)) return 4;
        rdram[(sourceAddress + byte) ^ 3] = static_cast<uint8_t>(channel);
    }

    auto &rdp = *app.state->rdp;
    bool replacementSampled = false;
    for (int frame = 0; frame < 120; frame++) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {}
        viOrigin = frame % 2 == 0 ? 0x1000 : 0x100000;
        rdp.setColorImage(0, 3, 320, viOrigin);
        rdp.setScissor(0, 0, 0, 320 * 4, 240 * 4);
        rdp.setOtherMode(G_CYC_FILL, 0);
        rdp.setFillColor(0x263139FF);
        rdp.fillRect(0, 0, 319 * 4, 239 * 4);
        rdp.setOtherMode(G_TF_BILERP, 0);
        // Route TEXEL0 directly to RGB and alpha in both combiner cycles.
        rdp.setCombine((1ULL << 47) | (1ULL << 41) | (1ULL << 38) | (1ULL << 32));
        for (int tile = 0; tile < 10; tile++) {
            const bool wrap = tile < 4 || tile == 5 || tile == 7;
            rdp.setTextureImage(0, 3, 32, sourceAddress + tile * tileBytes);
            rdp.setTile(0, 0, 3, 8, 0, 0, wrap ? 0 : 2, wrap ? 0 : 2, wrap ? 5 : 0, wrap ? 5 : 0, 0, 0);
            rdp.loadTile(0, 0, 0, 31 * 4, 31 * 4);
            rdp.setTileSize(0, 0, 0, 31 * 4, 31 * 4);
            const int x = (tile % 5) * 64 + 4;
            const int y = (tile / 5) * 65 + 47;
            constexpr uint32_t alphaThreshold = 1;
            constexpr uint32_t translucentBlender = FORCE_BL | (1U << 22);
            const uint32_t blend = tile == 8 ? alphaThreshold : (tile == 9 ? translucentBlender : 0);
            rdp.setOtherMode(G_TF_BILERP, blend);
            rdp.setBlendColor(0x00000080);
            rdp.drawTexRect(x * 4, y * 4, (x + 56) * 4, (y + 56) * 4, 0, 0, 0, 585, 585, false);
        }
        app.state->fullSync();
        app.updateScreen();
        if (frame == 40) {
            const auto counts = app.textureCache->replacementUsageCounts();
            replacementSampled = counts.second > 0;
            std::cout << "READY " << counts.first << " resident, " << counts.second << " distinct used" << std::endl;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(28));
    }
    app.end();
    SDL_DestroyWindow(window);
    SDL_Quit();
    std::cout << "Successful visible presentations " << submitted << '\n';
    return submitted && (std::string_view(argv[3]) == "-" || replacementSampled) ? 0 : 5;
}
