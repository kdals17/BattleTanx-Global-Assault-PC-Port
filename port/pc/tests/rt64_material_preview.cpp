#include "hle/rt64_application.h"
#include "hle/rt64_rdp.h"
#include "hle/rt64_rsp.h"
#include "hle/rt64_state.h"

#include <SDL.h>

#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string_view>
#include <thread>
#include <vector>

namespace {

constexpr uint32_t atlas_address = 0x80000;
constexpr int tile_bytes = 32 * 32 * 4;
// Route TEXEL0 directly to RGB and alpha in both combiner cycles.
constexpr uint64_t combine_texture = (1ULL << 47) | (1ULL << 41) | (1ULL << 38) | (1ULL << 32);

void bind_swatch(RT64::RDP& rdp, int tile) {
    const bool wrap = tile < 4 || tile == 5 || tile == 7;
    rdp.setTextureImage(0, 3, 32, atlas_address + tile * tile_bytes);
    rdp.setTile(0, 0, 3, 8, 0, 0, wrap ? 0 : 2, wrap ? 0 : 2, wrap ? 5 : 0, wrap ? 5 : 0, 0, 0);
    rdp.loadTile(0, 0, 0, 31 * 4, 31 * 4);
    rdp.setTileSize(0, 0, 0, 31 * 4, 31 * 4);
}

struct Point {
    int x, y, z;
};

void draw_street(RT64::Application& app, std::vector<uint8_t>& memory) {
    auto& rdp = *app.state->rdp;
    auto& rsp = *app.state->rsp;
    rsp.reset();
    rsp.cullBothMask = 0x600; // F3DEX2 culling bits.
    rsp.cullFrontMask = 0x200;
    rsp.projectionMatrixChanged = true;
    rsp.modelViewProjChanged = true;
    rsp.viewportChanged = true;
    const auto projection = hlslpp::float4x4{
        1.55f, 0.0f, 0.0f, 0.0f,
        0.0f, 2.0f, 0.0f, 0.0f,
        0.0f, 0.0f, 1.018f, 1.0f,
        0.0f, 0.0f, -124.0f, 0.0f
    };
    rsp.viewMatrixStack[0] = hlslpp::float4x4::identity();
    rsp.modelMatrixStack[0] = hlslpp::float4x4::identity();
    rsp.projMatrixStack[0] = rsp.viewProjMatrixStack[0] = projection;
    rsp.viewportStack[0].scale = {160.0f, 120.0f, 0.5f};
    rsp.viewportStack[0].translate = {160.0f, 120.0f, 0.5f};
    rsp.setTexture(0, 0, 1, 0xFFFF, 0xFFFF);
    rdp.setCombine(combine_texture);
    rdp.setFogColor(0x657B90FF);
    rdp.setOtherMode(G_TF_BILERP | G_TP_PERSP, Z_CMP | Z_UPD);
    const auto quad = [&](int tile, Point a, Point b, Point c, Point d, int repeat_x, int repeat_y) {
        bind_swatch(rdp, tile);
        const std::array points{a, b, c, d};
        std::array<RT64::RSP::Vertex, 4> vertices{};
        for (int i = 0; i < 4; ++i) {
            const auto [x, y, z] = points[i];
            const float height = y - 230.0f;
            vertices[i].x = x;
            vertices[i].y = std::lround(0.986f * height + 0.167f * z);
            vertices[i].z = std::lround(0.986f * z - 0.167f * height);
            vertices[i].s = (i == 1 || i == 2) ? 32 * 32 * repeat_x : 0;
            vertices[i].t = (i >= 2) ? 32 * 32 * repeat_y : 0;
            vertices[i].color = {255, 255, 255, 255};
        }
        constexpr uint32_t vertex_address = 0xA0000;
        std::memcpy(memory.data() + vertex_address, vertices.data(), sizeof(vertices));
        rsp.setVertex(vertex_address, 4, 0);
        rsp.drawIndexedTri(0, 1, 2);
        rsp.drawIndexedTri(0, 2, 3);
    };
    const auto plane = [&](int tile, int left, int right, int elevation, int near, int far, int u, int v) {
        quad(tile, {left, elevation, far}, {right, elevation, far},
             {right, elevation, near}, {left, elevation, near}, u, v);
    };
    const auto wall = [&](int tile, int left, int right, int bottom, int top, int z) {
        quad(tile, {left, top, z}, {right, top, z}, {right, bottom, z}, {left, bottom, z}, 1, 1);
    };

    plane(0, -370, 370, 0, 140, 3650, 2, 9);
    plane(1, -1200, -430, 0, 140, 3650, 3, 10);
    plane(1, 430, 1200, 0, 140, 3650, 3, 10);
    plane(2, -430, -370, 4, 140, 3650, 1, 10);
    plane(2, 370, 430, 4, 140, 3650, 1, 10);
    wall(6, -930, -470, 0, 560, 1030);
    wall(6, -630, -345, 0, 450, 1680);
    wall(2, 460, 1020, 0, 420, 1430);
    wall(7, 490, 830, 24, 330, 1420);
    wall(6, 330, 680, 0, 520, 2300);
    wall(6, -340, -20, 0, 430, 3100);
    wall(6, 115, 420, 0, 480, 3250);
    wall(2, -360, 360, 0, 185, 3650);
    wall(5, -170, -100, 10, 80, 615);
    wall(5, 100, 170, 10, 80, 615);
    quad(4, {-112, 143, 666}, {112, 143, 666}, {147, 53, 615}, {-147, 53, 615}, 1, 1);
    plane(4, -112, 112, 143, 666, 765, 1, 1);
    wall(3, -79, 79, 142, 218, 700);

    // An independent translucent warm swatch in a depth-tested 3D draw.
    rdp.setOtherMode(G_TF_BILERP | G_TP_PERSP, Z_CMP | ZMODE_XLU | FORCE_BL | (1U << 22));
    wall(9, 105, 455, 0, 350, 880);

    // Screen-space witness, painted in constant colors after the 3D passes.
    rdp.setOtherMode(G_CYC_FILL, 0);
    rdp.setFillColor(0x1B252EFF);
    rdp.fillRect(117 * 4, 219 * 4, 203 * 4, 235 * 4);
    rdp.setFillColor(0xBC9F50FF);
    for (int x : {123, 142, 161, 180}) rdp.fillRect(x * 4, 225 * 4, (x + 14) * 4, 230 * 4);
}

} // namespace

int main(int argc, char **argv) {
    const std::string_view mode = argc == 5 ? argv[4] : "";
    const bool scene = mode == "scene-old" || mode == "scene-slice" || mode == "scene-gate-off";
    if ((argc != 4 && argc != 5) || (argc == 5 && !scene)) {
        std::cerr << "usage: btga_rt64_material_preview atlas.rgba capture-dir|- pack-dir|- "
                     "[scene-old|scene-slice|scene-gate-off]\n";
        return 2;
    }
    if (SDL_Init(SDL_INIT_VIDEO) < 0) { std::cerr << SDL_GetError() << '\n'; return 2; }
    auto *window = SDL_CreateWindow("BattleTanx synthetic RT64", 0, 0, scene ? 1280 : 960, 720, SDL_WINDOW_VULKAN);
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
    std::atomic<unsigned> submitted{0}, source_width{0}, source_height{0};
    config.frameCallback = [&](const RT64::PresentQueue::FrameSample& sample) {
        if (sample.submitted && sample.sourceWidth && sample.sourceHeight) {
            ++submitted;
            source_width = sample.sourceWidth;
            source_height = sample.sourceHeight;
        }
    };
    RT64::Application app(core, config);
    app.userConfig.graphicsAPI = RT64::UserConfiguration::GraphicsAPI::Vulkan;
    app.userConfig.resolution = RT64::UserConfiguration::Resolution::Manual;
    app.userConfig.resolutionMultiplier = 3;
    app.userConfig.filtering = RT64::UserConfiguration::Filtering::Linear;
    app.userConfig.upscale2D = RT64::UserConfiguration::Upscale2D::All;
    if (scene) {
        app.userConfig.aspectRatio = RT64::UserConfiguration::AspectRatio::Manual;
        app.userConfig.aspectTarget = 16.0 / 9.0;
        app.userConfig.extAspectRatio = RT64::UserConfiguration::AspectRatio::Manual;
        app.userConfig.extAspectTarget = 16.0 / 9.0;
        app.userConfig.antialiasing = RT64::UserConfiguration::Antialiasing::MSAA2X;
        app.userConfig.worldAtmosphere = 0.68f;
        app.userConfig.worldSurfaceShading = 0.80f;
        app.userConfig.missionOneLook = mode != "scene-old";
    }
    if (const auto result = app.setup(0); result != RT64::Application::SetupResult::Success) {
        std::cerr << "Setup result " << int(result) << '\n';
        return 2;
    }
    RT64::GBI fixture_microcode{};
    if (scene) {
        app.interpreter->hleGBI = &fixture_microcode;
        app.state->campaignWorldPresentation = true;
        app.state->missionOnePresentation = mode == "scene-slice";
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
    for (int byte = 0; byte < tile_bytes * 10; byte++) {
        char channel;
        if (!atlas.get(channel)) return 4;
        rdram[(atlas_address + byte) ^ 3] = static_cast<uint8_t>(channel);
    }

    auto &rdp = *app.state->rdp;
    bool replacementSampled = false;
    for (int frame = 0; frame < 120; frame++) {
        SDL_Event event;
        while (SDL_PollEvent(&event)) {}
        const uint32_t color_address = frame % 2 == 0 ? 0x1000 : 0x100000;
        // The VI origin points one row beyond the rendered framebuffer start.
        viOrigin = color_address + viWidth * 4;
        if (scene) {
            constexpr uint32_t depth_address = 0x180000;
            rdp.setDepthImage(depth_address);
            rdp.setColorImage(0, 2, 320, depth_address);
            rdp.setScissor(0, 0, 0, 320 * 4, 240 * 4);
            rdp.setOtherMode(G_CYC_FILL, 0);
            rdp.setFillColor(0xFFFCFFFC);
            rdp.fillRect(0, 0, 319 * 4, 239 * 4);
        }
        rdp.setColorImage(0, 3, 320, color_address);
        rdp.setScissor(0, 0, 0, 320 * 4, 240 * 4);
        rdp.setOtherMode(G_CYC_FILL, 0);
        rdp.setFillColor(0x263139FF);
        rdp.fillRect(0, 0, 319 * 4, 239 * 4);
        rdp.setOtherMode(G_TF_BILERP, 0);
        rdp.setCombine(combine_texture);
        if (scene) draw_street(app, rdram);
        for (int tile = 0; !scene && tile < 10; tile++) {
            bind_swatch(rdp, tile);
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
    std::cout << "Successful visible presentations " << submitted << ", source "
              << source_width << 'x' << source_height << '\n';
    if (scene && (source_width != 1280 || source_height != 720)) {
        std::cerr << "The street preview did not present its 1280x720 GPU framebuffer\n";
        return 6;
    }
    return submitted && (std::string_view(argv[3]) == "-" || replacementSampled) ? 0 : 5;
}
