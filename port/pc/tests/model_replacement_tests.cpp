#include "btga/model_replacement.hpp"

#include <bit>
#include <cstring>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

std::uint32_t access(std::vector<std::uint8_t>& memory, std::uint32_t guest,
                     std::optional<std::uint32_t> value = {}) {
    auto* location = memory.data() + (guest - 0x80000000U);
    if (value) std::memcpy(location, &*value, 4);
    std::uint32_t result;
    std::memcpy(&result, location, 4);
    return result;
}
} // namespace

int main(int argc, char** argv) {
    require(argc == 2, "expected demo asset argument");
    const auto mesh = btga::load_hull_mesh(argv[1]);
    require(mesh && mesh->vertex_count == 8 && mesh->triangle_count == 12, "invalid bundled hull");
    std::istringstream invalid("MOD005-HULL 1 3 1 0 0 0 1 0 0 0 1 0 0 1 3");
    require(!btga::read_hull_mesh(invalid), "out-of-range triangle accepted");
    std::istringstream flat("MOD005-HULL 1 3 1 0 0 0 1 0 0 2 0 0 0 1 2");
    require(!btga::read_hull_mesh(flat), "degenerate triangle accepted");
    require(!btga::load_hull_mesh("missing-mod005-demo.hull"), "missing mesh accepted");

    std::vector<std::uint8_t> memory(8U * 1024 * 1024);
    constexpr std::uint32_t original = 0x80310000, lods = original + 16;
    constexpr std::uint32_t parts = lods + 24, geometry = parts + 36;
    constexpr std::uint32_t object = 0x80311000, stack = 0x80312000;
    constexpr std::uint32_t destination = 0x8017CEE0;
    access(memory, 0x803A53A4, original);
    access(memory, original, lods);
    access(memory, original + 12, 0x03000000);
    access(memory, stack + 0x14, 1);
    access(memory, stack + 0x1C, 1);
    for (unsigned lod = 0; lod < 3; ++lod) {
        const auto part = parts + 12 * lod;
        access(memory, lods + 8 * lod, part);
        access(memory, lods + 8 * lod + 4, 0x05000000);
        access(memory, part, 0x80320000 + lod * 8);
        access(memory, part + 4, 0x80320100 + lod * 8);
        access(memory, part + 8, geometry);
    }
    require(btga::is_hull_draw(memory, original, object, stack, 0), "healthy hull rejected");
    require(!btga::is_hull_draw(memory, original + 16, object, stack, 0), "other slot accepted");
    require(!btga::is_hull_draw(memory, original, object, stack, 1), "translucent draw accepted");
    require(!btga::write_hull_model(memory, 0, original, *mesh), "invalid allocation accepted");
    require(!btga::write_hull_model(memory, destination + 0xFFF8, original, *mesh), "cross-bank allocation accepted");
    require(btga::write_hull_model(memory, destination, original, *mesh), "could not encode hull");
    const auto replacement_lods = access(memory, destination);
    const auto guest_half = [&](std::uint32_t address) {
        const auto hi = memory[(address & 0x7FFFFF) ^ 3U];
        const auto lo = memory[((address + 1) & 0x7FFFFF) ^ 3U];
        return std::bit_cast<std::int16_t>(std::uint16_t((hi << 8) | lo));
    };
    for (unsigned lod = 0; lod < 3; ++lod) {
        const auto part = access(memory, replacement_lods + 8 * lod);
        require(access(memory, part) == 0x80320000 + lod * 8, "material association changed");
        require(access(memory, part + 4) == 0x80320100 + lod * 8, "texture association changed");
        require(access(memory, replacement_lods + 8 * lod + 4) == 0x01000000, "incorrect part count");
        const auto geometry_dl = access(memory, part + 8);
        require(btga::is_hull_submission(memory, geometry_dl), "direct submission missing");
        require(access(memory, geometry_dl + 8) == 0x01008010, "incorrect F3DEX2 vertex load");
        require(access(memory, geometry_dl + 16) == 0x05000204, "incorrect F3DEX2 triangle");
        require(access(memory, geometry_dl + 16 + 12 * 8) == 0xDF000000, "missing list end");
        const auto decoded = btga::inspect_hull_submission(memory, geometry_dl);
        require(decoded && decoded->bounds.minimum == std::array{-33, 0, -73} &&
                decoded->bounds.maximum == std::array{33, 30, 71}, "incorrect calibrated bounds");
        const auto vtx = access(memory, geometry_dl + 12);
        require(vtx % 8 == 0, "vertex DMA address would be rounded down");
        for (unsigned index = 0; index < mesh->vertex_count; ++index) {
            const auto at = vtx + 16 * index;
            require(std::array{guest_half(at), guest_half(at + 2), guest_half(at + 4)} ==
                    mesh->vertices[index], "incorrect vertex byte layout");
            require(guest_half(at + 6) == 0, "vertex flag is not zero");
        }
        for (unsigned index = 0; index < mesh->triangle_count; ++index) {
            const auto command = access(memory, geometry_dl + 16 + 8 * index);
            require((command >> 24) == 5 &&
                    std::array{(command >> 17) & 127, (command >> 9) & 127, (command >> 1) & 127} ==
                    mesh->triangles[index], "triangle decode does not match the authored face");
        }
        const auto wrapper = destination + 0xF000;
        access(memory, wrapper + 8, 0xDE010000);
        access(memory, wrapper + 12, geometry_dl);
        require(btga::is_hull_submission(memory, wrapper), "prefixed submission missing");
    }
    require(access(memory, original) == lods && access(memory, parts + 8) == geometry,
            "original model was modified");
    require(!btga::is_hull_submission(memory, geometry), "original reported as replacement");
    constexpr std::uint32_t neutral = destination + 0x800;
    require(btga::write_hull_model(memory, neutral, original, *mesh, btga::HullMaterial::neutral),
            "could not encode neutral hull");
    const auto neutral_lods = access(memory, neutral);
    const auto neutral_part = access(memory, neutral_lods);
    const auto neutral_dl = access(memory, neutral_part + 8);
    const auto neutral_draw = btga::inspect_hull_submission(memory, neutral_dl);
    require(neutral_draw && neutral_draw->vertex_count == 8 && neutral_draw->triangle_count == 12,
            "could not validate neutral geometry and state stack");
    require(neutral + btga::hull_allocation_slots(*mesh, btga::HullMaterial::neutral) * 8 ==
            neutral_draw->vertices + mesh->vertex_count * 16, "incorrect allocation size");
    const auto shade = access(memory, neutral_draw->vertices + 12);
    require((shade >> 24) == ((shade >> 16) & 255) && (shade >> 24) == ((shade >> 8) & 255) &&
            (shade & 255) == 255, "neutral vertex is not opaque gray");
    const auto state_pop = neutral_draw->vertices - 16;
    require(access(memory, state_pop) == 0x6400002A, "geometry mode would leak to next draw");
    access(memory, state_pop, 0);
    require(!btga::inspect_hull_submission(memory, neutral_dl), "unbalanced state accepted");
    access(memory, state_pop, 0x6400002A);
    access(memory, neutral_dl + 72, 0x0500FE00);
    require(!btga::inspect_hull_submission(memory, neutral_dl), "out-of-range encoded index accepted");
    std::cout << "Hull adapter checks passed\n";
}
