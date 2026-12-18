// Exercise the real Linux host, scheduler, timer, polling patches and munmap.
// Substitute only the translated guest entry point and graphics device.
#include <array>
#include <chrono>
#include <thread>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include "librecomp/game.hpp"

void btga_join_timer();
extern "C" int btga_dedicated_enabled() { return 0; }
extern "C" int btga_dedicated_client_enabled() { return 0; }
extern "C" void func_80098B40(uint8_t*, recomp_context*);
extern "C" void func_800A1384(uint8_t*, recomp_context*);
extern "C" void func_80079FF0(uint8_t*, recomp_context*);
extern "C" void func_8007A818(uint8_t*, recomp_context*);

namespace {
std::atomic<uint8_t*> memory{};
std::atomic<bool> entered{}, unwound{}, renderer_closed{};
int scenario;

class Renderer final : public ultramodern::renderer::RendererContext {
public:
    Renderer() { setup_result = ultramodern::renderer::SetupResult::Success; }
    bool valid() override { return true; }
    bool update_config(const ultramodern::renderer::GraphicsConfig&,
                       const ultramodern::renderer::GraphicsConfig&) override { return true; }
    void enable_instant_present() override {}
    void send_dl(const OSTask*) override {}
    void send_dummy_workload(uint32_t) override {}
    void update_screen() override {}
    void shutdown() override { renderer_closed = unwound.load(); }
    uint32_t get_display_framerate() const override { return 60; }
    float get_resolution_scale() const override { return 1.0F; }
};

std::unique_ptr<ultramodern::renderer::RendererContext> create_renderer(
    uint8_t* rdram, ultramodern::renderer::WindowHandle, bool) {
    memory = rdram;
    return std::make_unique<Renderer>();
}

void drive(void*) {
    static bool started = false;
    auto* rdram = memory.load();
    if (!rdram) return;
    if (!started) {
        started = true;
        // One active guest and one suspended guest. A long timer must be
        // interrupted without waiting for its deadline.
        osCreateThread(rdram, 0x80001000, 1, 1, 0, 0x80004000, 1);
        osCreateThread(rdram, 0x80002000, 2, 2, 0, 0x80008000, 1);
        if (scenario % 2) osSetTimer(rdram, 0x80003000, 468750000, 0, 0, 0);
        osStartThread(rdram, 0x80001000);
    } else if (entered) {
        ultramodern::quit();
        ultramodern::quit(); // A second request cannot reset the deadline.
    }
}
}

extern std::atomic_bool exited;
extern "C" void __real_yield_self_1ms(uint8_t* rdram);
extern "C" void __wrap_yield_self_1ms(uint8_t* rdram) {
    entered = true;
    if (scenario >= 10) {
        // Force the check/use race. Keep this guest in flight past the
        // cleaner's 10 ms dequeue timeout, then touch its still-live mapping.
        while (!exited.load()) std::this_thread::yield();
        std::this_thread::sleep_for(std::chrono::milliseconds(30));
        if (*static_cast<volatile uint8_t*>(rdram + 0x40000) != 0) std::abort();
    }
    __real_yield_self_1ms(rdram);
}

extern "C" int __real_munmap(void*, size_t);
extern "C" int __wrap_munmap(void* address, size_t size) {
    if (address == memory.load() && !renderer_closed) {
        std::fputs("unexpected_unmap\n", stderr);
        std::abort();
    }
    return __real_munmap(address, size);
}

// GNU ld --wrap redirects the scheduler's call to run_thread_function.
extern "C" void __wrap__Z19run_thread_functionPhmmm(
    uint8_t* rdram, uint64_t entry, uint64_t, uint64_t) {
    if (entry != 1) std::abort();
    constexpr int32_t state = 0x80010000;
    MEM_W(0, int32_t(0x80219230)) = 1;
    MEM_W(0, int32_t(0x801144F8)) = state;
    MEM_W(0, int32_t(0x80114500)) = state;
    MEM_W(0xC4, state) = 1;
    if (scenario % 5 == 4) {
        MEM_H(0xB0, state) = -1;
        MEM_H(0xB2, state) = 0;
        MEM_H(0xB4, state) = 1;
        MEM_H(0xB6, state) = 2;
    }
    try {
        if (scenario >= 20) {
            entered = true;
            if (scenario == 23) {
                // Deliberately ignore cancellation. Only the watchdog may end this process.
                for (;;) std::this_thread::sleep_for(std::chrono::milliseconds(50));
            }
            if (scenario == 20) ultramodern::wait_for_external_message(rdram);
            while (!exited.load()) std::this_thread::yield();
            if (scenario == 21) ultramodern::run_next_thread_and_wait(rdram);
            if (scenario == 22) osCreateThread(rdram, 0x80005000, 3, 3, 0, 0x80009000, 1);
            std::abort();
        }
        constexpr auto polls = std::array{func_80098B40, func_800A1384, func_80079FF0,
                                          func_8007A818, func_8007A818};
        polls[scenario % polls.size()](rdram, nullptr);
        std::abort(); // Must unwind, never resume translated execution.
    } catch (const ultramodern::thread_terminated&) {
        unwound = true;
        throw;
    }
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    scenario = std::atoi(argv[1]);
    btga_join_timer(); // Pre-init is a no-op.
    recomp::register_config_path(std::filesystem::current_path() / ("shutdown-" + std::to_string(scenario)));
    recomp::start({.window_handle = reinterpret_cast<SDL_Window*>(1),
                   .renderer_callbacks = {.create_render_context = create_renderer},
                   .gfx_callbacks = {.update_gfx = drive}});
    btga_join_timer(); // Already joined.
    if (!entered || !unwound || !renderer_closed) return 1;
    std::puts("SYNTHETIC_SHUTDOWN host_cleanup_complete");
}
