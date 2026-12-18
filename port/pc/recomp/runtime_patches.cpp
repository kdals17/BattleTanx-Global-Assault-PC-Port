#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cstdlib>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <unordered_map>

#include "recomp.h"
#ifdef __linux__
#include "ultramodern/ultramodern.hpp"
extern std::atomic_bool exited;
#endif
#include "btga/campaign_presentation.hpp"
#include "btga/campaign_replay.hpp"
#include "btga/gameplay_digest.hpp"
#include "btga/model_capture.hpp"
#include "btga/model_replacement.hpp"
#include "btga/online_bootstrap.hpp"
#include "dedicated_runtime_bridge.hpp"
#include "dedicated_client_bridge.hpp"

#ifdef BTGA_HAS_RT64
namespace btga::renderer {
bool online_simulation_frame_barrier();
}
#endif

extern "C" void yield_self_1ms(std::uint8_t* rdram);
extern "C" bool btga_extended_visibility_enabled();
extern "C" bool btga_wide_world_visibility_enabled();
extern "C" bool btga_independent_turret_enabled();
extern "C" float btga_turret_stick_x(int player);
extern "C" bool btga_turret_aim_active(int player);
extern "C" float btga_screen_shake_intensity();
extern "C" float btga_music_volume_setting();
extern "C" float btga_effects_volume_setting();
extern "C" void func_8009C524(std::uint8_t* rdram, recomp_context* ctx);

extern "C" void func_80092C38(std::uint8_t*, recomp_context*);
extern "C" void func_800AE184(std::uint8_t*, recomp_context*);
extern "C" void func_8007B0E4(std::uint8_t*, recomp_context*);
extern "C" void func_800B0268(std::uint8_t*, recomp_context*);
extern "C" void func_800D8088(std::uint8_t*, recomp_context*);
extern "C" void func_800D8A80(std::uint8_t*, recomp_context*);
extern "C" void func_800DC214(std::uint8_t*, recomp_context*);
extern "C" void func_800ECEBC(std::uint8_t*, recomp_context*);
extern "C" void func_800F7F84(std::uint8_t*, recomp_context*);
extern "C" void func_800A5858(std::uint8_t*, recomp_context*);

namespace {
std::int32_t effects_master_requested = 0x7FFF;
std::int32_t music_master_requested = 0x7FFF;

struct OnlineClockSample {
    std::uint8_t* rdram = nullptr;
    std::uint32_t frame = 0;
};

thread_local OnlineClockSample online_clock_sample;
thread_local bool drawing_wide_world = false;
enum class PeripheralDraw { none, vehicle, other };
thread_local PeripheralDraw peripheral_draw = PeripheralDraw::none;
thread_local bool running_tank_draw = false;

constexpr std::size_t n64_rdram_size = 8U * 1024U * 1024U;

struct ReplayEquivalenceProbe {
    std::unique_ptr<std::uint8_t[]> rdram;
    recomp_context entry_context{};
    recomp_context first_exit_context{};
    recomp_context replay_exit_context{};
    bool captured = false;
    bool replaying = false;
    bool replay_end_seen = false;
    bool finished = false;
};

thread_local ReplayEquivalenceProbe replay_probe;

bool replay_probe_requested() {
    static const bool requested = [] {
        const char* value = std::getenv("BTGA_REPLAY_EQUIVALENCE_PROBE");
        return value != nullptr && value[0] != '\0' && std::strcmp(value, "0") != 0;
    }();
    return requested;
}

bool deterministic_network_clock_enabled() {
    return btga::campaign_replay || btga::preboot_online_seed().has_value() ||
           btga_dedicated_enabled() != 0 ||
           btga_dedicated_client_enabled() != 0;
}

constexpr std::uint64_t synthetic_n64_clock(std::uint32_t frame) {
    constexpr std::uint64_t n64_ticks_per_network_frame = UINT64_C(1'562'500);
    return static_cast<std::uint64_t>(frame) * n64_ticks_per_network_frame;
}

std::uint64_t fnv1a64(const std::uint8_t* bytes, std::size_t size) {
    std::uint64_t hash = UINT64_C(1469598103934665603);
    for (std::size_t index = 0; index < size; ++index) {
        hash ^= bytes[index];
        hash *= UINT64_C(1099511628211);
    }
    return hash;
}

void report_replay_difference(const std::uint8_t* expected,
                              const std::uint8_t* actual,
                              bool context_equal) {
    std::size_t first = n64_rdram_size;
    std::size_t count = 0;
    for (std::size_t index = 0; index < n64_rdram_size; ++index) {
        if (expected[index] == actual[index]) continue;
        if (first == n64_rdram_size) first = index;
        ++count;
    }
    std::fprintf(stderr,
                 "BTGA_REPLAY_PROBE FAIL rdram_differences=%zu first=0x%06zx "
                 "expected_hash=%016llx actual_hash=%016llx context_equal=%d\n",
                 count, first,
                 static_cast<unsigned long long>(fnv1a64(expected, n64_rdram_size)),
                 static_cast<unsigned long long>(fnv1a64(actual, n64_rdram_size)),
                 context_equal ? 1 : 0);
    std::fflush(stderr);
}

float read_guest_float(std::uint8_t* rdram, std::uint32_t address) {
    const gpr guest_address = static_cast<gpr>(static_cast<std::int32_t>(address));
    return std::bit_cast<float>(static_cast<std::uint32_t>(MEM_W(0, guest_address)));
}

std::atomic_uint32_t model_render_frame{0};
thread_local bool inside_tank_draw = false;
struct StagedComponent {
    std::uint32_t frame = 0;
    const std::uint8_t* memory = nullptr;
    std::uint32_t model = 0;
    std::uint32_t address = 0;
    std::optional<unsigned> bank;
    std::optional<btga::HullGeometryRoutes> routes;
};
thread_local std::array<StagedComponent, 4> staged_components;
thread_local bool inside_model_draw = false;
thread_local const StagedComponent* active_component = nullptr;
thread_local unsigned active_prefix_count = 1;

gpr guest_pointer(std::uint32_t address) {
    return static_cast<gpr>(std::bit_cast<std::int32_t>(address));
}

enum class HullControl { none, descriptor, relocated };

HullControl hull_control() {
    static const auto control = [] {
        const char* value = std::getenv("BTGA_REPLACEMENT_CONTROL");
        if (value && std::string_view{value} == "descriptor") return HullControl::descriptor;
        if (value && std::string_view{value} == "relocated") return HullControl::relocated;
        return HullControl::none;
    }();
    return control;
}

const btga::HullMesh* replacement_hull() {
    static const auto mesh = []() -> std::optional<btga::HullMesh> {
        const char* path = std::getenv("BTGA_REPLACEMENT_HULL");
        if (!path || !*path) return std::nullopt;
        if (auto loaded = btga::load_hull_mesh(path)) return loaded;
        std::fprintf(stderr, "BTGA_HULL original fallback: invalid or missing mesh\n");
        return std::nullopt;
    }();
    return mesh ? &*mesh : nullptr;
}

const btga::VehicleMesh* replacement_vehicle() {
    static const auto meshes = []() -> std::optional<btga::VehicleMesh> {
        const auto* path = std::getenv("BTGA_REPLACEMENT_VEHICLE");
        if (!path || !*path) return std::nullopt;
        if (auto result = btga::load_vehicle_mesh(path)) return result;
        std::fprintf(stderr, "BTGA_VEHICLE fallback: invalid or missing package\n");
        return std::nullopt;
    }();
    return meshes ? &*meshes : nullptr;
}

unsigned vehicle_selection() {
    static const auto mask = btga::vehicle_component_mask(std::getenv("BTGA_REPLACEMENT_COMPONENTS"));
    return mask;
}

bool hull_enabled() {
    return hull_control() != HullControl::none || replacement_hull() != nullptr ||
           (replacement_vehicle() && vehicle_selection());
}

bool model_capture_enabled() {
    static const bool requested = [] {
        const auto* path = std::getenv("BTGA_MODEL_CAPTURE_PATH");
        return path && *path;
    }();
    return requested;
}

bool queue_capture_enabled() {
    static const bool requested = [] {
        const auto* value = std::getenv("BTGA_QUEUE_CAPTURE");
        if (!value) value = std::getenv("BTGA_REPLACEMENT_DIAGNOSTICS");
        return value && std::string_view{value} == "1";
    }();
    return requested;
}

extern "C" int btga_run_tank_draw(std::uint8_t* rdram, recomp_context* ctx) {
    if (running_tank_draw) return 0;
    const bool artwork = hull_enabled() &&
        (!replacement_vehicle() || btga::healthy_m1a1({rdram, n64_rdram_size}, static_cast<std::uint32_t>(ctx->r4)));
    const bool wide = btga_wide_world_visibility_enabled();
    if (!artwork && !wide) return 0;
    const auto previous = peripheral_draw;
    if (wide) peripheral_draw = PeripheralDraw::vehicle;
    running_tank_draw = true;
    inside_tank_draw = artwork;
    func_80092C38(rdram, ctx);
    inside_tank_draw = false;
    running_tank_draw = false;
    peripheral_draw = previous;
    return 1;
}

extern "C" int btga_run_peripheral_draw(std::uint8_t* rdram, recomp_context* ctx, unsigned entry) {
    if (peripheral_draw != PeripheralDraw::none || !btga_wide_world_visibility_enabled()) return 0;
    using Draw = void (*)(std::uint8_t*, recomp_context*);
    static constexpr std::array<Draw, 6> draws{
        func_800D8088, func_800D8A80, func_800DC214, func_800ECEBC, func_800F7F84, func_800A5858
    };
    if (entry >= draws.size()) return 0;
    peripheral_draw = entry < 2 ? PeripheralDraw::vehicle : PeripheralDraw::other;
    draws[entry](rdram, ctx);
    peripheral_draw = PeripheralDraw::none;
    return 1;
}

extern "C" int btga_recover_peripheral_draw(std::uint8_t* rdram, recomp_context* ctx, int footprint) {
    if (peripheral_draw == PeripheralDraw::none || drawing_wide_world) return 0;
    const std::span<const std::uint8_t> memory{rdram, n64_rdram_size};
    const bool recovered = footprint
        ? btga::recover_peripheral_footprint(memory, static_cast<std::uint32_t>(ctx->r6),
                                            static_cast<std::uint32_t>(ctx->r4), ctx->r5 & 0xFF)
        : btga::recover_peripheral_radius(memory, static_cast<std::uint32_t>(MEM_W(16, ctx->r29)),
                                        ctx->f12.fl, ctx->f14.fl,
                                        std::bit_cast<float>(static_cast<std::uint32_t>(ctx->r6)),
                                        ctx->r7 & 0xFF);
    if (!recovered) return 0;
    ctx->r2 = 1;
    btga::note_peripheral_draw(peripheral_draw == PeripheralDraw::vehicle);
    return 1;
}

extern "C" void btga_model_draw_frame() {
    if (model_capture_enabled() || queue_capture_enabled() || hull_enabled()) {
        model_render_frame.fetch_add(1, std::memory_order_relaxed);
    }
}

bool replacement_diagnostics() {
    static const bool enabled = [] {
        const char* value = std::getenv("BTGA_REPLACEMENT_DIAGNOSTICS");
        return value && std::string_view{value} == "1";
    }();
    return enabled;
}

thread_local std::uint32_t queued_matrix = 0;
thread_local std::uint32_t queued_matrix_frame = 0;

extern "C" void btga_note_hull_matrix(recomp_context* ctx) {
    if (!queue_capture_enabled()) return;
    // In F3DEX2 this flag emits a model-view load with no push.
    if (static_cast<std::uint8_t>(ctx->r5) != 2) return;
    queued_matrix = static_cast<std::uint32_t>(ctx->r4);
    queued_matrix_frame = model_render_frame.load(std::memory_order_relaxed);
}

extern "C" void btga_note_hull_submission(std::uint8_t* rdram, recomp_context* ctx) {
    struct Samples {
        std::atomic_uint remaining{12};
        std::atomic_uint32_t last_frame{0};
        std::atomic_uint32_t first_match{0};
    };
    static std::array<Samples, 4> samples;
    if (!queue_capture_enabled()) return;
    const auto frame = model_render_frame.load(std::memory_order_relaxed);
    const bool vehicle = replacement_vehicle() != nullptr;
    const auto sample_due = [frame](Samples& sample) {
        const auto previous = sample.last_frame.load(std::memory_order_relaxed);
        return sample.remaining.load(std::memory_order_relaxed) && (!previous || frame - previous >= 301);
    };
    if (vehicle ? std::none_of(samples.begin(), samples.end(), sample_due)
                : !sample_due(samples[1])) return;
    const auto address = static_cast<std::uint32_t>(ctx->r4);
    const auto memory = std::span<const std::uint8_t>{rdram, n64_rdram_size};
    const auto control = hull_control();
    const bool authored = control == HullControl::none && (replacement_hull() || vehicle);
    const auto draw = authored ? btga::inspect_hull_submission(memory, address) : std::nullopt;
    const auto relocated = control == HullControl::relocated ?
        btga::relocated_hull_submission(memory, address) : std::nullopt;
    // Do not let an original pass consume the authored or relocated sample.
    const auto original = authored || control == HullControl::relocated ?
        std::nullopt : btga::original_hull_submission(memory, address);
    if (!draw && !relocated && !original) return;
    auto& [remaining, last_frame, first_match] = samples[draw && vehicle ? draw->slot : 1];
    if (!sample_due(samples[draw && vehicle ? draw->slot : 1])) return;
    auto previous = last_frame.load(std::memory_order_relaxed);
    static const unsigned delay = btga::ModelCaptureConfig::from_environment().delay;
    auto first = first_match.load(std::memory_order_relaxed);
    if (!first && first_match.compare_exchange_strong(first, frame, std::memory_order_relaxed)) first = frame;
    if (frame - first < delay ||
        !last_frame.compare_exchange_strong(previous, frame, std::memory_order_relaxed)) return;
    auto budget = remaining.load(std::memory_order_relaxed);
    while (budget && !remaining.compare_exchange_weak(budget, budget - 1,
                                                       std::memory_order_relaxed)) {}
    if (!budget) return;
    const auto matrix = queued_matrix_frame == frame ? btga::decode_hull_matrix(memory, queued_matrix)
                                                     : std::nullopt;
    // Match by live geometry address. Original parts may share it, so this
    // is a queue association, not an exclusive instance ID.
    char matrix_text[384] = "null";
    if (matrix) {
        auto* output = matrix_text;
        std::size_t available = sizeof(matrix_text);
        for (unsigned i = 0; i < matrix->size(); ++i) {
            const int amount = std::snprintf(output, available, "%c%.7g%s",
                i ? ',' : '[', (*matrix)[i], i + 1 == matrix->size() ? "]" : "");
            if (amount < 0 || std::size_t(amount) >= available) return;
            output += amount;
            available -= amount;
        }
    }
    if (draw) {
        const auto& [min, max] = draw->bounds;
        std::fprintf(stderr, "BTGA_QUEUE {\"frame\":%u,\"slot\":%u,\"bank\":%u,\"list\":%u,\"geometry\":%u,"
                             "\"vertices\":%u,\"vertex_count\":%u,\"triangles\":%u,\"batches\":%u,\"arena_bytes\":%u,"
                             "\"bounds\":[%d,%d,%d,%d,%d,%d],\"matrix_addr\":%u,\"queue_matrix\":%s}\n",
                     frame, draw->slot, draw->bank, address, draw->geometry, draw->vertices, draw->vertex_count,
                     draw->triangle_count, draw->batch_count, draw->arena_bytes, min[0], min[1], min[2], max[0], max[1], max[2],
                     matrix ? queued_matrix : 0, matrix_text);
    } else if (relocated) {
        std::fprintf(stderr, "BTGA_QUEUE {\"frame\":%u,\"bank\":%d,\"list\":%u,\"relocated_geometry\":%u,"
                             "\"matrix_addr\":%u,\"queue_matrix\":%s}\n",
                     frame, btga::hull_arena_bank(address), address, *relocated, matrix ? queued_matrix : 0, matrix_text);
    } else {
        std::fprintf(stderr, "BTGA_QUEUE {\"frame\":%u,\"bank\":%d,\"list\":%u,\"original_geometry\":%u,"
                             "\"matrix_addr\":%u,\"queue_matrix\":%s}\n",
                     frame, btga::hull_arena_bank(address), address, *original, matrix ? queued_matrix : 0, matrix_text);
    }
}

std::uint32_t prepare_hull(std::span<std::uint8_t> memory, std::uint32_t frame,
                           std::uint32_t model, unsigned slot) {
    auto& cached = staged_components[slot];
    const auto bank = btga::active_hull_bank(memory);
    if (cached.frame == frame && cached.model == model &&
        cached.memory == memory.data() && cached.bank == bank) return cached.address;

    cached.frame = frame;
    cached.memory = memory.data();
    cached.model = model;
    cached.bank = bank;
    cached.address = 0;
    cached.routes.reset();

    const auto control = hull_control();
    const auto* vehicle = replacement_vehicle();
    const auto* mesh = control == HullControl::none ?
        (vehicle ? &vehicle->meshes[slot] : replacement_hull()) : nullptr;
#ifdef BTGA_HAS_RT64
    static const auto material = btga::neutral_hull_requested() ?
        btga::HullMaterial::neutral : btga::HullMaterial::inherited;
#else
    constexpr auto material = btga::HullMaterial::inherited;
#endif
    const auto report_fallback = [frame, slot](const char* reason) {
        static thread_local std::array<unsigned, 4> reported{};
        if (replacement_diagnostics() && reported[slot] < 4) {
            ++reported[slot];
            std::fprintf(stderr, "BTGA_HULL fallback frame=%u slot=%u reason=%s\n", frame, slot, reason);
        }
    };
    if (!bank) {
        report_fallback("invalid_graphics_bank");
        return 0;
    }
    std::optional<btga::HullRelocation> relocation;
    unsigned slots = btga::hull_descriptor_bytes / 8;
    unsigned geometry_slots = 0;
    if (control == HullControl::relocated) {
        relocation = btga::HullRelocation::make(memory, model);
        if (!relocation) {
            report_fallback("unsupported_original_geometry");
            return 0;
        }
        slots = relocation->slots();
    } else if (mesh) {
        geometry_slots = btga::hull_allocation_slots(*mesh, material);
        slots = geometry_slots + 1; // ENDDL for superseded geometry references.
    }
    // The stock renderer owns the cursor. Stage in its free tail and publish
    // once the entire route is known, without calling guest code in between.
    const auto address = btga::next_hull_arena(memory, slots);
    if (!address) {
        report_fallback("arena_cursor_or_budget");
        return 0;
    }
    const bool written = relocation ? relocation->write(memory, *address) : mesh ?
        btga::write_hull_model(memory, *address, model, *mesh, material, slot) :
        btga::copy_hull_descriptor(memory, *address, model);
    if (!written) {
        report_fallback("descriptor_or_arena_layout");
        return 0;
    }
    if (control != HullControl::descriptor) {
        const auto empty_list = mesh ? *address + geometry_slots * 8 : 0U;
        if (empty_list) {
            constexpr std::array<std::uint32_t, 2> end{0xDF000000, 0};
            std::memcpy(memory.data() + (empty_list - 0x80000000U), end.data(), sizeof(end));
        }
        cached.routes = btga::HullGeometryRoutes::make(memory, model, *address, empty_list);
        if (!cached.routes) {
            report_fallback("unsupported_geometry_routing");
            return 0;
        }
    }
    if (!btga::reserve_hull_arena(memory, slots, *address)) {
        cached.routes.reset();
        report_fallback("arena_changed_before_publish");
        return 0;
    }
    cached.address = *address;
    return cached.address;
}

extern "C" int btga_run_hull_prefix(std::uint8_t* rdram, recomp_context* ctx) {
    if (!active_component || static_cast<std::uint32_t>(ctx->r5) != active_prefix_count) return 0;
    const auto target = active_component->routes->lookup(static_cast<std::uint32_t>(ctx->r6));
    if (!target || btga::active_hull_bank({rdram, n64_rdram_size}) != active_component->bank) return 0;
    const auto* component = active_component;
    const auto source = ctx->r6;
    active_component = nullptr;
    ctx->r6 = guest_pointer(*target);
    func_8007B0E4(rdram, ctx);
    if (ctx->r6 == guest_pointer(*target)) ctx->r6 = source;
    active_component = component;
    return 1;
}

extern "C" int btga_run_model_draw(std::uint8_t* rdram, recomp_context* ctx) {
    if (inside_model_draw || (!inside_tank_draw && !model_capture_enabled())) return 0;
    const auto frame = model_render_frame.load(std::memory_order_relaxed);
    const auto model = static_cast<std::uint32_t>(ctx->r4);
    const auto object = static_cast<std::uint32_t>(ctx->r6);
    const auto stack = static_cast<std::uint32_t>(ctx->r29);
    const auto flags = static_cast<std::uint32_t>(ctx->r7);
    auto memory = std::span<std::uint8_t>{rdram, n64_rdram_size};
    std::optional<unsigned> slot;
    if (inside_tank_draw) {
        if (replacement_vehicle()) {
            slot = btga::vehicle_draw_slot(memory, model, object, stack, flags, vehicle_selection());
        } else if (btga::is_hull_draw(memory, model, object, stack, flags)) {
            slot = 1;
        }
    }
    const auto replacement = slot ? prepare_hull(memory, frame, model, *slot) : 0U;
    const bool descriptor = hull_control() == HullControl::descriptor;
    if (model_capture_enabled()) {
        static btga::ModelCapture capture{btga::ModelCaptureConfig::from_environment()};
        btga::observe_model_draw(rdram, model, object, stack, flags, capture, frame,
                                 descriptor ? replacement : 0U, descriptor ? 0U : replacement);
    }
    if (!replacement) return 0;

    // The descriptor control alone changes the model argument. Geometry modes
    // use the original descriptor. The translated draw consumes the routing
    // table synchronously, before its guest display lists reach RT64.
    const auto original_arg = ctx->r4;
    inside_model_draw = true;
    if (descriptor) ctx->r4 = guest_pointer(replacement);
    else {
        active_component = &staged_components[*slot];
        active_prefix_count = *slot < 2 ? 1U : 2U;
    }
    func_800AE184(rdram, ctx);
    active_component = nullptr;
    inside_model_draw = false;
    if (descriptor && ctx->r4 == guest_pointer(replacement)) ctx->r4 = original_arg;
    return 1;
}

extern "C" void btga_online_seed_step(std::uint8_t*, recomp_context* ctx) {
    if (btga::campaign_replay) ctx->r4 = btga::campaign_replay->seed_step();
    else if (const auto seed = btga::preboot_online_seed()) ctx->r4 = *seed;
}

extern "C" void btga_replay_probe_begin(std::uint8_t* rdram, recomp_context* ctx) {
    if (btga::campaign_replay) return btga::campaign_replay->begin({rdram, n64_rdram_size}, true);
    btga_dedicated_tick_begin(rdram, ctx);
    btga_dedicated_client_tick_begin(rdram, ctx);
    if (replay_probe.replaying || replay_probe.finished || !replay_probe_requested()) return;
    if (!btga::preboot_online_seed()) return;
    if (!btga::gameplay_frame_input_active({rdram, n64_rdram_size})) return;
    if (!replay_probe.rdram) replay_probe.rdram = std::make_unique<std::uint8_t[]>(n64_rdram_size);
    std::memcpy(replay_probe.rdram.get(), rdram, n64_rdram_size);
    replay_probe.entry_context = *ctx;
    replay_probe.captured = true;
}

extern "C" void btga_replay_probe_end(std::uint8_t* rdram, recomp_context* ctx) {
    if (btga::campaign_replay) return btga::campaign_replay->end({rdram, n64_rdram_size});
    btga_dedicated_tick_end(rdram, ctx);
    btga_dedicated_client_tick_end(rdram, ctx);
    if (replay_probe.replaying) {
        replay_probe.replay_exit_context = *ctx;
        replay_probe.replay_end_seen = true;
        return;
    }
    if (replay_probe.finished || !replay_probe.captured) return;

    std::unique_ptr<std::uint8_t[]> first_result =
        std::make_unique<std::uint8_t[]>(n64_rdram_size);
    std::memcpy(first_result.get(), rdram, n64_rdram_size);
    replay_probe.first_exit_context = *ctx;

    std::memcpy(rdram, replay_probe.rdram.get(), n64_rdram_size);
    *ctx = replay_probe.entry_context;
    replay_probe.replaying = true;
    replay_probe.replay_end_seen = false;
    func_8009C524(rdram, ctx);
    replay_probe.replaying = false;

    const bool rdram_equal =
        std::memcmp(first_result.get(), rdram, n64_rdram_size) == 0;
    const bool context_equal = replay_probe.replay_end_seen &&
        std::memcmp(&replay_probe.first_exit_context,
                    &replay_probe.replay_exit_context,
                    sizeof(recomp_context)) == 0;
    if (rdram_equal && context_equal) {
        std::fprintf(stderr,
                     "BTGA_REPLAY_PROBE PASS hash=%016llx bytes=%zu\n",
                     static_cast<unsigned long long>(fnv1a64(rdram, n64_rdram_size)),
                     n64_rdram_size);
        std::fflush(stderr);
    } else {
        report_replay_difference(first_result.get(), rdram, context_equal);
        if (!context_equal) {
            std::fprintf(stderr, "BTGA_REPLAY_PROBE FAIL cpu_context_differs=1\n");
            std::fflush(stderr);
        }
    }

    // The outer invocation still has its epilogue to execute.  Preserve its
    // pre-epilogue CPU context while retaining the replayed RDRAM result.
    *ctx = replay_probe.first_exit_context;
    replay_probe.finished = true;
    replay_probe.captured = false;
}

extern "C" void btga_online_clock_begin(std::uint8_t* rdram, recomp_context*) {
    if (replay_probe.replaying) return;
    btga::observe_guest_update({rdram, n64_rdram_size});
    if (!deterministic_network_clock_enabled()) return;
    // The legacy peer mode needs a frame rendezvous. Dedicated sessions are
    // already paced by canonical authority frames and must not enter the
    // peer-to-peer renderer barrier.
    if (btga::preboot_online_seed()) {
#ifdef BTGA_HAS_RT64
        (void)btga::renderer::online_simulation_frame_barrier();
#endif
    }
    constexpr gpr frame_counter = static_cast<gpr>(static_cast<std::int32_t>(0x8021945CU));
    online_clock_sample.rdram = rdram;
    online_clock_sample.frame = static_cast<std::uint32_t>(MEM_W(0, frame_counter));
}

extern "C" void btga_online_clock_source(std::uint8_t* rdram, recomp_context* ctx) {
    if (!deterministic_network_clock_enabled()) return;
    constexpr gpr frame_counter = static_cast<gpr>(static_cast<std::int32_t>(0x8021945CU));
    const auto frame = static_cast<std::uint32_t>(MEM_W(0, frame_counter));
    const std::uint64_t clock = synthetic_n64_clock(frame);
    ctx->r2 = static_cast<std::uint32_t>(clock >> 32U);
    ctx->r3 = static_cast<std::uint32_t>(clock);
}

extern "C" void btga_online_clock_end(std::uint8_t* rdram, recomp_context*) {
    if (replay_probe.replaying) {
        constexpr gpr frame_counter = static_cast<gpr>(static_cast<std::int32_t>(0x8021945CU));
        constexpr gpr frame_step = static_cast<gpr>(static_cast<std::int32_t>(0x80219488U));
        constexpr gpr time_mode = static_cast<gpr>(static_cast<std::int32_t>(0x802195CCU));
        const std::uint32_t mode = static_cast<std::uint32_t>(MEM_W(0, time_mode));
        const bool paused = mode == 5U || mode == 6U || mode == 7U;
        MEM_W(0, frame_counter) = static_cast<std::int32_t>(
            online_clock_sample.frame + (paused ? 0U : 1U));
        MEM_W(0, frame_step) = static_cast<std::int32_t>(std::bit_cast<std::uint32_t>(1.0F));
        return;
    }
    if (!deterministic_network_clock_enabled() ||
        online_clock_sample.rdram != rdram) return;
    constexpr gpr frame_counter = static_cast<gpr>(static_cast<std::int32_t>(0x8021945CU));
    constexpr gpr frame_step = static_cast<gpr>(static_cast<std::int32_t>(0x80219488U));
    constexpr gpr time_mode = static_cast<gpr>(static_cast<std::int32_t>(0x802195CCU));
    const std::uint32_t mode = static_cast<std::uint32_t>(MEM_W(0, time_mode));
    const bool paused = mode == 5U || mode == 6U || mode == 7U;
    MEM_W(0, frame_counter) = static_cast<std::int32_t>(
        online_clock_sample.frame + (paused ? 0U : 1U));
    MEM_W(0, frame_step) = static_cast<std::int32_t>(std::bit_cast<std::uint32_t>(1.0F));
    const std::uint64_t clock = synthetic_n64_clock(online_clock_sample.frame);
    const auto high = static_cast<std::int32_t>(clock >> 32U);
    const auto low = static_cast<std::int32_t>(clock);
    for (const std::uint32_t address : {UINT32_C(0x80219250),
                                        UINT32_C(0x80219478),
                                        UINT32_C(0x80219480)}) {
        const gpr target = static_cast<gpr>(static_cast<std::int32_t>(address));
        MEM_W(0, target) = high;
        MEM_W(4, target) = low;
    }
}

void apply_audio_bus_volumes(std::uint8_t* rdram) {
    constexpr gpr effects_master = static_cast<gpr>(static_cast<std::int32_t>(0x803AD98CU));
    constexpr gpr music_master = static_cast<gpr>(static_cast<std::int32_t>(0x803AD98EU));
    const auto effects = static_cast<std::int32_t>(effects_master_requested * btga_effects_volume_setting());
    const auto music = static_cast<std::int32_t>(music_master_requested * btga_music_volume_setting());
    MEM_H(0, effects_master) = std::clamp(effects, 0, 0x7FFF);
    MEM_H(0, music_master) = std::clamp(music, 0, 0x7FFF);
}
}

extern "C" int btga_draw_wide_world(std::uint8_t* rdram, recomp_context* ctx) {
    if (drawing_wide_world || !btga_wide_world_visibility_enabled()) return 0;
    btga::WideWorldView view{{rdram, n64_rdram_size}};
    if (!view) return 0;
    drawing_wide_world = true;
    func_800B0268(rdram, ctx);
    drawing_wide_world = false;
    return 1;
}

extern "C" int btga_bound_wide_world_list(std::uint8_t* rdram, recomp_context* ctx) {
    if (!drawing_wide_world) return 0;
    std::uint32_t count = 0;
    btga::collect_wide_world_objects({rdram, n64_rdram_size}, static_cast<std::uint32_t>(ctx->r4),
                                    static_cast<std::uint32_t>(ctx->r5), count);
    ctx->r2 = count;
    return 1;
}

extern "C" void btga_shield_flash_step(std::uint8_t* rdram, recomp_context* ctx) {
    // The retail routine truncates the frame step before subtracting it from
    // the shield-hit flash lifetime. On N64 the step is just over 1.0; at an
    // exact host 60 Hz it can be just under 1.0 and truncate to zero, leaving
    // every translucent shield shard alive forever. Preserve the intended
    // elapsed-time behavior by supplying the original fractional step.
    constexpr std::uint32_t frame_step_address = 0x80219488U;
    ctx->f2.fl = read_guest_float(rdram, frame_step_address);
}

extern "C" void btga_turn_step(std::uint8_t* rdram, recomp_context* ctx) {
    constexpr std::uint32_t frame_step_address = 0x80219488U;
    const float step = read_guest_float(rdram, frame_step_address);
    const std::int32_t amount = step > 0.0F ? static_cast<std::int32_t>(step * 1024.0F) : 0;
    ctx->r6 = std::min(amount, 0xFFFF);
}

extern "C" void btga_deadline_step(std::uint8_t* rdram, recomp_context* ctx) {
    constexpr std::uint32_t frame_step_address = 0x80219488U;
    static std::unordered_map<std::uint32_t, float> fractional_steps;
    float& remainder = fractional_steps[static_cast<std::uint32_t>(ctx->r20)];
    const float total = read_guest_float(rdram, frame_step_address) + remainder;
    const std::int32_t whole = total > 0.0F ? static_cast<std::int32_t>(total) : 0;
    remainder = total - static_cast<float>(whole);
    ctx->r3 = whole;
}

extern "C" void btga_score_count_step(std::uint8_t* rdram, recomp_context* ctx) {
    constexpr std::uint32_t hud_step_address = 0x803A5948U;
    const float step = read_guest_float(rdram, hud_step_address);
    if (static_cast<std::int32_t>(ctx->r3) == 0 && step > 0.0F) {
        ctx->r3 = 1;
    }
}

extern "C" void btga_cutscene_far_plane(std::uint8_t*, recomp_context* ctx) {
    // The cutscene camera reads the gameplay draw-distance global before it
    // has necessarily been initialized. Avoid a degenerate near=16/far=0
    // matrix while preserving every valid scripted or gameplay distance.
    constexpr std::int32_t near_plane = 16;
    constexpr std::int32_t fallback_far_plane = 32767;
    if (static_cast<std::int32_t>(ctx->r3) <= near_plane) {
        ctx->r3 = fallback_far_plane;
    }
}

extern "C" void btga_visibility_mod_step(std::uint8_t* rdram, recomp_context*) {
    if (!btga_extended_visibility_enabled()) return;
    constexpr gpr far_plane = static_cast<gpr>(static_cast<std::int32_t>(0x8023A060U));
    // 32767 is already used by the port's safe cutscene fallback and remains
    // representable by all original signed distance paths.
    MEM_W(0, far_plane) = 32767;
}

extern "C" void btga_disable_fog_step(std::uint8_t*, recomp_context* ctx) {
    if (btga_extended_visibility_enabled()) {
        // func_8007A250 branches over the geometry-mode, fog-color and
        // fog-position commands when func_800B0444 returns zero.
        ctx->r2 = 0;
    }
}

extern "C" void btga_projection_far_step(std::uint8_t*, recomp_context* ctx) {
    if (btga_extended_visibility_enabled()) ctx->f4.fl = 32767.0F;
}

extern "C" void btga_turret_right_test(std::uint8_t* rdram, recomp_context* ctx) {
    if (!btga_independent_turret_enabled()) return;
    // This runs after retail has evaluated btnTurretR and before its branch.
    // Override only the boolean result; no guest object or pad is modified.
    const int controller = MEM_BU(0x95, ctx->r18);
    if (controller < 4 && btga_turret_stick_x(controller) < 0.0F) ctx->r2 = 1;
}

extern "C" void btga_turret_left_test(std::uint8_t* rdram, recomp_context* ctx) {
    if (!btga_independent_turret_enabled()) return;
    // Positive mouse/right-stick motion matches the former direct hook's
    // decreasing-angle direction, which is retail's btnTurretL path.
    const int controller = MEM_BU(0x95, ctx->r18);
    if (controller < 4 && btga_turret_stick_x(controller) > 0.0F) ctx->r2 = 1;
}

extern "C" void btga_turret_control_scheme_step(std::uint8_t* rdram, recomp_context* ctx) {
    if (!btga_independent_turret_enabled()) return;
    const int controller = MEM_BU(0x95, ctx->r18);
    if (controller >= 4 || !btga_turret_aim_active(controller)) return;
    // Scheme 2 deliberately turns the hull toward the turret while moving.
    // While aim mode is held, use retail's normal hull-steering path instead:
    // W/S move on the hull heading and A/D turn it. Once aim mode is released,
    // leave this register untouched and the selected retail scheme resumes.
    ctx->r3 = 0;
}

extern "C" void btga_turret_camera_step(std::uint8_t* rdram, recomp_context* ctx) {
    // Forcing transform mode 1 globally also affects vehicle previews during
    // campaign selection and can stall the guest state before gameplay begins.
    // Keep this hook inert until it can be gated by the active gameplay camera;
    // independent turret steering itself is handled by the input-update hook.
    (void)rdram;
    (void)ctx;
}

extern "C" void btga_screen_shake_step(std::uint8_t*, recomp_context* ctx) {
    // func_800A6588 passes the current shake amplitude in f12 to each of its
    // three random camera-offset calls. Scale that transient argument while
    // leaving the retail shake state and decay untouched.
    ctx->f12.fl *= btga_screen_shake_intensity();
}

extern "C" void MusSetMasterVolume(std::uint8_t* rdram, recomp_context* ctx) {
    const std::int32_t type = static_cast<std::int32_t>(ctx->r4);
    const std::int32_t requested = std::clamp(static_cast<std::int32_t>(ctx->r5), 0, 0x7FFF);
    if (type & 1) effects_master_requested = requested;
    if (type & 2) music_master_requested = requested;
    apply_audio_bus_volumes(rdram);
}

extern "C" void btga_audio_volume_step(std::uint8_t* rdram, recomp_context*) {
    apply_audio_bus_volumes(rdram);
}

namespace {
// Unwind to the scheduler instead of returning to translated callers. Only
// the worker joins in shutdown.patch guarantee that RDRAM is still mapped.
void check_guest_exit() {
#ifdef __linux__
    if (exited.load(std::memory_order_acquire)) throw ultramodern::thread_terminated{};
#endif
}
}

extern "C" void func_80098B40(std::uint8_t* rdram, recomp_context*) {
    check_guest_exit();
    constexpr gpr controller_read_pending = static_cast<gpr>(static_cast<std::int32_t>(0x80219230U));
    // The authority has no local controller DMA. Its canonical controller
    // state was frozen from authenticated network samples before this update.
    if (btga_dedicated_enabled() || btga_dedicated_client_enabled()) return;
    while (MEM_W(0, controller_read_pending) != 0) {
        // The R4300 is preempted by VI interrupts in this loop. Cooperatively
        // yield on the host so the scheduler and controller worker can run.
        yield_self_1ms(rdram);
        check_guest_exit();
    }
}

extern "C" void func_800A1384(std::uint8_t* rdram, recomp_context*) {
    check_guest_exit();
    constexpr gpr scheduler_state = static_cast<gpr>(static_cast<std::int32_t>(0x80222930U));
    for (;;) {
        const std::uint16_t kind = MEM_HU(0x1F0, scheduler_state);
        const std::uint16_t valid = MEM_HU(0x1F4, scheduler_state);
        const std::int32_t pointer = MEM_W(0x1FC, scheduler_state);
        if (valid == 0 && pointer == 0 && kind >= 5) {
            return;
        }
        // The original repeatedly snapshots this record until an interrupt
        // updates it. Let the cooperative scheduler deliver that interrupt.
        yield_self_1ms(rdram);
        check_guest_exit();
    }
}

extern "C" void func_80079FF0(std::uint8_t* rdram, recomp_context*) {
    check_guest_exit();
    constexpr gpr state_global = static_cast<gpr>(static_cast<std::int32_t>(0x801144F8U));
    const gpr state = MEM_W(0, state_global);
    const gpr source = ADD32(state, 0xC8);

    while (!btga_dedicated_enabled() && !btga_dedicated_client_enabled() &&
           MEM_W(0xC4, MEM_W(0, state_global)) != 0) {
        // The original loop is interrupted by the N64 scheduler. Yield to the
        // cooperative host scheduler so the task-completion interrupt can run.
        yield_self_1ms(rdram);
        check_guest_exit();
    }

    const gpr destination = ADD32(state, 0x90 + (MEM_HU(0xC0, state) << 4));
    MEM_W(0, source) = MEM_W(4, destination);
    MEM_W(4, source) = MEM_W(8, destination);
    MEM_W(8, source) = ADD32(MEM_W(12, destination), 0x40);
    // func_8009D3A4 dispatches the front end here instead of func_8009C524.
    // Advance unasserted setup on the guest loop, never on a VI or host poll.
    constexpr gpr mode = static_cast<std::int32_t>(0x802195DCU);
    if (btga::campaign_replay && MEM_W(0, mode) != 1)
        btga::campaign_replay->begin({rdram, n64_rdram_size}, false);
}

namespace {
std::int16_t find_free_render_slot(std::uint8_t* rdram, gpr context) {
    for (std::int16_t index = 0; index < 3; ++index) {
        if (index != MEM_H(0xB6, context) &&
            index != MEM_H(0xB4, context) &&
            index != MEM_H(0xB2, context)) {
            return index;
        }
    }
    return -1;
}
}

extern "C" void func_8007A818(std::uint8_t* rdram, recomp_context*) {
    check_guest_exit();
    constexpr gpr context_global = static_cast<gpr>(static_cast<std::int32_t>(0x80114500U));
    const gpr context = MEM_W(0, context_global);

    while (MEM_H(0xB0, context) != -1) {
        yield_self_1ms(rdram);
        check_guest_exit();
    }

    while (find_free_render_slot(rdram, context) == -1) {
        yield_self_1ms(rdram);
        check_guest_exit();
    }

    const gpr current_context = MEM_W(0, context_global);
    MEM_H(0xB0, current_context) = find_free_render_slot(rdram, current_context);
}
