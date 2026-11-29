#include "btga/model_replacement.hpp"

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
        const auto wrapper = destination + 0xF000;
        access(memory, wrapper + 8, 0xDE010000);
        access(memory, wrapper + 12, geometry_dl);
        require(btga::is_hull_submission(memory, wrapper), "prefixed submission missing");
    }
    require(access(memory, original) == lods && access(memory, parts + 8) == geometry,
            "original model was modified");
    require(!btga::is_hull_submission(memory, geometry), "original reported as replacement");
    std::cout << "Hull adapter checks passed\n";
}
