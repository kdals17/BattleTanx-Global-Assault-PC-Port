#include "btga/model_replacement.hpp"

#include <cstring>
#include <istream>
#include <fstream>
#include <string>

namespace {
constexpr std::uint32_t hull_slot_address = 0x803A53A4;
constexpr std::uint32_t arena_base = 0x8017CEE0;
constexpr unsigned arena_bank_size = 0x10000;
constexpr unsigned geometry_offset = (4 + 6 + 10) * 4;
constexpr std::uint32_t marker = 0x4D303035;

bool range(std::span<const std::uint8_t> memory, std::uint32_t address, unsigned size) {
    return address >= 0x80000000U && address <= 0x807FFFFFU &&
           !(address & 3U) && size <= memory.size() &&
           address - 0x80000000U <= memory.size() - size;
}

bool arena_range(std::uint32_t address, unsigned size) {
    if (address < arena_base || address >= arena_base + 3 * arena_bank_size) return false;
    return size <= arena_bank_size - ((address - arena_base) % arena_bank_size);
}

std::uint32_t word(std::span<const std::uint8_t> memory, std::uint32_t address) {
    std::uint32_t result;
    std::memcpy(&result, memory.data() + (address - 0x80000000U), sizeof(result));
    return result;
}

bool valid_mesh(const btga::HullMesh& mesh) {
    if (mesh.vertex_count < 3 || mesh.vertex_count > mesh.vertices.size() ||
        !mesh.triangle_count || mesh.triangle_count > mesh.triangles.size()) return false;
    for (unsigned i = 0; i < mesh.triangle_count; ++i) {
        const auto [a, b, c] = mesh.triangles[i];
        if (a >= mesh.vertex_count || b >= mesh.vertex_count || c >= mesh.vertex_count ||
            a == b || b == c || a == c) return false;
        const auto& p = mesh.vertices[a];
        const auto& q = mesh.vertices[b];
        const auto& r = mesh.vertices[c];
        const long long ux = q[0] - p[0], uy = q[1] - p[1], uz = q[2] - p[2];
        const long long vx = r[0] - p[0], vy = r[1] - p[1], vz = r[2] - p[2];
        if (uy * vz == uz * vy && uz * vx == ux * vz && ux * vy == uy * vx) return false;
    }
    return true;
}
} // namespace

std::optional<btga::HullMesh> btga::read_hull_mesh(std::istream& input) {
    HullMesh mesh;
    std::string signature;
    unsigned version;
    input.width(32);
    if (!(input >> signature >> version >> mesh.vertex_count >> mesh.triangle_count) ||
        signature != "MOD005-HULL" || version != 1 ||
        mesh.vertex_count > mesh.vertices.size() || mesh.triangle_count > mesh.triangles.size()) {
        return std::nullopt;
    }
    for (unsigned i = 0; i < mesh.vertex_count; ++i) {
        for (auto& coordinate : mesh.vertices[i]) {
            if (!(input >> coordinate) || coordinate < -4096 || coordinate > 4096) {
                return std::nullopt;
            }
        }
    }
    for (unsigned i = 0; i < mesh.triangle_count; ++i) {
        for (auto& index : mesh.triangles[i]) {
            if (!(input >> index)) return std::nullopt;
        }
    }
    if (!valid_mesh(mesh) || (input >> std::ws).peek() != std::char_traits<char>::eof()) {
        return std::nullopt;
    }
    return mesh;
}

std::optional<btga::HullMesh> btga::load_hull_mesh(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    if (!input || input.tellg() < 0 || input.tellg() > 8192) return std::nullopt;
    input.seekg(0);
    return read_hull_mesh(input);
}

bool btga::is_hull_draw(std::span<const std::uint8_t> memory, std::uint32_t model,
                       std::uint32_t object, std::uint32_t stack, std::uint32_t flags) {
    return flags == 0 && range(memory, hull_slot_address, 4) &&
           range(memory, model, 16) && word(memory, hull_slot_address) == model &&
           range(memory, object, 68) && range(memory, stack, 40) &&
           word(memory, stack + 0x10) == 0 && (word(memory, stack + 0x14) & 15U) &&
           word(memory, stack + 0x1C) == 1 && word(memory, stack + 0x20) == 0 &&
           word(memory, stack + 0x24) == 0;
}

bool btga::write_hull_model(std::span<std::uint8_t> memory, std::uint32_t address,
                           std::uint32_t model, const HullMesh& mesh) {
    if (!valid_mesh(mesh) || (address & 7U) || !arena_range(address, hull_arena_words * 4) ||
        !range(memory, address, hull_arena_words * 4) || !range(memory, model, 16)) return false;

    const auto mode_word = word(memory, model + 12);
    const auto mode = mode_word >> 24;
    if (mode < 1 || mode > 3) return false;
    const auto original_lods = word(memory, model);
    if (!range(memory, original_lods, mode * 8)) return false;
    std::array<std::uint32_t, 3> original_parts{};
    for (unsigned lod = 0; lod < mode; ++lod) {
        original_parts[lod] = word(memory, original_lods + lod * 8);
        if (!(word(memory, original_lods + lod * 8 + 4) >> 24) ||
            !range(memory, original_parts[lod], 12)) return false;
        // Preserve the original state lists. Require a plausible direct geometry list.
        if (!range(memory, word(memory, original_parts[lod] + 8), 8)) return false;
    }

    const auto store = [&](std::uint32_t at, std::uint32_t value) {
        std::memcpy(memory.data() + (at - 0x80000000U), &value, sizeof(value));
    };
    const std::uint32_t lods = address + 16;
    const std::uint32_t parts = lods + 24;
    const std::uint32_t geometry = address + geometry_offset;
    const std::uint32_t vertices = geometry + (3 + mesh.triangle_count) * 8;
    store(address, lods);
    for (unsigned offset = 4; offset < 16; offset += 4) {
        store(address + offset, word(memory, model + offset));
    }
    for (unsigned lod = 0; lod < mode; ++lod) {
        const auto part = parts + lod * 12;
        store(lods + lod * 8, part);
        store(lods + lod * 8 + 4, 0x01000000);
        store(part, word(memory, original_parts[lod]));
        store(part + 4, word(memory, original_parts[lod] + 4));
        store(part + 8, geometry);
    }
    // F3DEX2 no-op marker, vertex load, triangle list, end. The original
    // material and texture lists still run, so this list does not alter RDP state.
    store(geometry, 0);
    store(geometry + 4, marker);
    store(geometry + 8, 0x01000000U | (mesh.vertex_count << 12) | (mesh.vertex_count << 1));
    store(geometry + 12, vertices);
    for (unsigned i = 0; i < mesh.triangle_count; ++i) {
        const auto [a, b, c] = mesh.triangles[i];
        store(geometry + 16 + i * 8, 0x05000000U | (a << 17) | (b << 9) | (c << 1));
        store(geometry + 20 + i * 8, 0);
    }
    store(vertices - 8, 0xDF000000);
    store(vertices - 4, 0);
    for (unsigned i = 0; i < mesh.vertex_count; ++i) {
        const auto [x, y, z] = mesh.vertices[i];
        const auto bits = [](std::int16_t value) { return std::uint32_t(std::uint16_t(value)); };
        const auto vertex = vertices + 16 * i;
        store(vertex, (bits(x) << 16) | bits(y));
        store(vertex + 4, bits(z) << 16);
        store(vertex + 8, (bits(x) << 16) | bits(z));
        store(vertex + 12, 0x007F00FF); // Up normal for the inherited lit material.
    }
    return true;
}

bool btga::is_hull_submission(std::span<const std::uint8_t> memory, std::uint32_t address) {
    if (!arena_range(address, 8) || !range(memory, address, 8)) return false;
    // func_8007B0E4 normally adds one command and a no-push branch to C.
    if (arena_range(address, 16) && range(memory, address, 16) &&
        word(memory, address + 8) == 0xDE010000) address = word(memory, address + 12);
    return arena_range(address, 16) && range(memory, address, 16) &&
           word(memory, address) == 0 && word(memory, address + 4) == marker &&
           (word(memory, address + 8) >> 24) == 1;
}
