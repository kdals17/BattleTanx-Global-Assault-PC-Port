#include "btga/campaign_presentation.hpp"
#include "btga/pc_settings.hpp"

#include <bit>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
}

int main() {
    // A standalone caller must link to the same exported observation/query
    // functions used by the translated hook and the RT64 adapter.
    std::vector<std::uint8_t> memory(8 * 1024 * 1024);
    const auto put = [&](std::size_t offset, std::uint32_t value) {
        std::memcpy(memory.data() + offset, &value, 4);
    };
    const auto word = [&](std::size_t offset) {
        std::uint32_t value;
        std::memcpy(&value, memory.data() + offset, 4);
        return value;
    };
    const auto get_float = [&](std::size_t offset) { return std::bit_cast<float>(word(offset)); };
    const auto before = btga::guest_timing();
    btga::observe_guest_update(memory);
    require(btga::guest_timing().updates == before.updates + 1, "entry hook was not counted");
    require(!btga::guest_timing().active, "empty frontend treated as gameplay");
    put(0x219498, 0x80050000U);
    put(0x2195DC, 1);
    put(0x2195CC, 3);
    put(0x21945C, 700);
    put(0x126E54, 62500000);
    memory[0x2194A4 ^ 3] = 1;
    memory[0x2194A5 ^ 3] = 1;
    put(0x3A8310, 3);
    put(0x1254C0 + 3 * 4, 0x80124B80U);
    btga::observe_guest_update(memory);
    auto sample = btga::guest_timing();
    require(sample.mission_one && sample.active && sample.active_updates == before.active_updates + 1 &&
            sample.game_clock_ticks == 700 && sample.guest_clock_rate_hz == 62500000, "single-player gameplay timing unavailable");

    constexpr std::size_t axes = 0x2194B4 + 0x10;
    put(axes, std::bit_cast<std::uint32_t>(2.0F));
    put(axes + 4, std::bit_cast<std::uint32_t>(-4.0F));
    put(0x23A060, 3400);
    {
        const btga::WideWorldView view{memory};
        require(bool(view), "single-player gameplay did not enter wide pass");
        require(get_float(axes) == 1.5F && get_float(axes + 4) == -3.0F,
                "16:9 side planes did not match the projection");
        // A world edge 25% past the old side plane is inside the new one.
        require(1.25F * get_float(axes) < 2.0F, "wide edge remained outside");
        require(word(0x23A060) == 3400, "wide pass altered native draw distance");
    }
    require(get_float(axes) == 2.0F && get_float(axes + 4) == -4.0F, "guest cull basis was not restored");
    require(btga::guest_timing().world_draws == before.world_draws + 1, "wide draw was not recorded");
    memory[0x2194A5 ^ 3] = 2;
    btga::observe_guest_update(memory);
    require(!btga::WideWorldView{memory} && !btga::guest_timing().mission_one,
            "split-screen entered the mission one pass");
    memory[0x2194A5 ^ 3] = 1;
    put(0x3A8310, 5);
    btga::observe_guest_update(memory);
    require(btga::guest_timing().active && !btga::guest_timing().mission_one,
            "later campaign entered the mission one pass");
    put(0x3A8310, 0xFFFFFFFFU);
    btga::observe_guest_update(memory);
    require(!btga::guest_timing().mission_one, "invalid campaign index entered the mission one pass");
    put(0x3A8310, 3);
    put(0x2195CC, 5);
    btga::observe_guest_update(memory);
    require(!btga::WideWorldView{memory} && !btga::guest_timing().active,
            "non-gameplay entered the wide pass or active timing");
    put(0x2195CC, 3);
    put(0x117EB4, 10);
    btga::observe_guest_update(memory);
    require(!btga::WideWorldView{memory} && !btga::guest_timing().mission_one && !btga::guest_timing().active,
            "scripted camera entered the wide pass or active timing");
    put(0x117EB4, 0);
    memory[(0x2194B4 + 0x24) ^ 3] = 1;
    require(!btga::WideWorldView{memory}, "unrestricted camera entered the wide pass");

    constexpr std::size_t columns = 0x237180;
    constexpr std::size_t destination = 0x701000;
    for (std::uint32_t i = 0; i < 300; ++i) {
        put(columns + 8 * i, std::bit_cast<std::uint32_t>(i == 0 ? 1.0e8F : 10.0F));
        put(columns + 8 * i + 4, i == 3 ? 2 : i);
    }
    put(destination + 256 * 4, 0xDEADBEEFU);
    std::uint32_t count = 0;
    require(btga::collect_wide_world_objects(memory, 0x80000000U + destination, 0, count) &&
            count == 256 && word(destination) == 1 && word(destination + 4) == 2 &&
            word(destination + 8) == 4 && word(destination + 256 * 4) == 0xDEADBEEFU,
            "visible object list did not preserve order and its caller's capacity");
    require(btga::guest_timing().visibility_cap_hits == before.visibility_cap_hits + 1 &&
            !btga::collect_wide_world_objects(memory, 0x807FFFFCU, 0, count),
            "unsafe visibility extent was accepted");

    constexpr std::uint32_t view_address = 0x802194B4U;
    constexpr std::uint32_t points_address = 0x80702000U;
    const auto float_word = [&](std::size_t offset, float value) {
        put(offset, std::bit_cast<std::uint32_t>(value));
    };
    memory[(0x2194B4 + 0x24) ^ 3] = 0;
    memory[(0x2194B4 + 0x25) ^ 3] = 4;
    float_word(0x2194B4 + 0x08, 1);
    float_word(0x2194B4 + 0x10, 1);
    float_word(0x2194B4 + 0x14, 0);
    put(0x23A060, 1500);
    const auto radius = [&](float x, float z) {
        return btga::recover_peripheral_radius(memory, view_address, x, z, 12.0F, 4);
    };
    const std::array<std::array<float, 2>, 4> footprint{{
        {1070, 980}, {1120, 980}, {1120, 1020}, {1070, 1020},
    }};
    for (unsigned i = 0; i < footprint.size(); ++i) {
        for (unsigned j = 0; j < 2; ++j) {
            float_word((points_address - 0x80000000U) + i * 8 + j * 4, footprint[i][j]);
        }
    }
    const auto original_rdram = memory;
    require(radius(1090, 1000) && radius(-1090, 1000), "radius rejected the widened side of the camera");
    require(!radius(900, 1000) && !radius(1420, 1000) && !radius(104, -800),
            "radius recovery modified center, far distance or behind-camera eligibility");
    const auto footprint_recovers = [&] {
        return btga::recover_peripheral_footprint(memory, view_address, points_address, 4);
    };
    require(footprint_recovers(), "active vehicle footprint disappeared in the widened strip");
    require(!btga::recover_peripheral_footprint(memory, view_address, points_address + 1, 4) &&
            !btga::recover_peripheral_footprint(memory, view_address + 40, points_address, 4) &&
            !btga::recover_peripheral_footprint(memory, view_address, points_address, 1),
            "nonmatching view, address or kind was admitted");
    require(memory == original_rdram, "render-only query wrote to guest state");
    memory[0x2194A5 ^ 3] = 2;
    require(!radius(1090, 1000) && !footprint_recovers(), "split-screen recovery enabled");
    memory[0x2194A5 ^ 3] = 1;
    put(0x117EB4, 10);
    require(!radius(1090, 1000), "scripted-camera recovery enabled");
    put(0x117EB4, 0);
    float_word(0x2194B4 + 0x08, 0);
    float_word(0x2194B4 + 0x0C, 1);
    float_word(0x2194B4 + 0x10, 0);
    float_word(0x2194B4 + 0x14, 1);
    require(radius(1000, 1090) && !radius(1090, 1000), "camera turn did not rotate the widened strip");
    const auto before_recovery = btga::guest_timing();
    btga::note_peripheral_draw(true);
    btga::note_peripheral_draw(false);
    require(btga::guest_timing().peripheral_vehicle_draws == before_recovery.peripheral_vehicle_draws + 1 &&
            btga::guest_timing().peripheral_other_draws == before_recovery.peripheral_other_draws + 1,
            "peripheral counters are unavailable");

    auto settings = btga::PcSettings::defaults();
    settings.apply_presentation_preset(*btga::presentation_preset("remastered"));
    require(settings.wide_world_visibility && settings.frame_limit == 60 &&
            settings.render_scale == 6.0F && settings.tonality > 0 &&
            !settings.mod_extended_visibility, "wrong faithful presentation defaults");
    const float default_tone = settings.tonality;
    const float default_atmosphere = settings.world_atmosphere;
    const float default_shading = settings.world_surface_shading;
    require(default_atmosphere > 0 && default_shading > 0, "missing remastered world effects");
    settings.apply_presentation_preset(*btga::presentation_preset("enhanced"));
    require(settings.tonality > default_tone && settings.world_atmosphere > default_atmosphere &&
            settings.world_surface_shading > default_shading, "enhanced settings are not visible");
    settings.apply_presentation_preset(*btga::presentation_preset("material-remastered"));
    require(settings.render_scale == 6.0F && settings.frame_limit == 60 && settings.antialiasing == 2 &&
            settings.world_surface_shading > default_shading &&
            !settings.mod_independent_turret, "material remaster changed original gameplay defaults");
    const float material_surface = settings.world_surface_shading;
    settings.apply_presentation_preset(*btga::presentation_preset("ultra"));
    require(settings.render_scale == 6.0F && settings.frame_limit == 60 &&
            settings.world_surface_shading > material_surface, "ultra needs distinct effects at the same presentation target");
    settings.render_scale = 9.0F;
    settings.validate();
    require(settings.render_scale == 9.0F, "4K internal target rejected");
    settings.apply_presentation_preset(*btga::presentation_preset("vertical-slice"));
    require(settings.mission_one_look && settings.render_scale == 6.0F && settings.frame_limit == 60 &&
            settings.antialiasing == 2 && !settings.mod_independent_turret && !settings.mod_extended_visibility,
            "vertical slice changed gameplay or presentation targets");
    settings.apply_presentation_preset(*btga::presentation_preset("performance"));
    require(!settings.mission_one_look && settings.world_atmosphere == 0 && settings.world_surface_shading == 0,
            "performance preset enables world effects");
    settings.apply_presentation_preset(*btga::presentation_preset("original"));
    require(!settings.wide_world_visibility && settings.tonality == 0 && !settings.texture_packs_enabled &&
            settings.frame_limit == 0, "original fallback enabled remaster enhancements");
    std::cout << "Campaign culling, timing linkage and graphics presets passed\n";
}
