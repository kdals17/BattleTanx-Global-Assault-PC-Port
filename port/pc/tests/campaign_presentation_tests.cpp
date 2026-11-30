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
