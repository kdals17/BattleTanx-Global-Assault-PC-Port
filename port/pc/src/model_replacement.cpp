#include "btga/model_replacement.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <string_view>
#include <istream>
#include <fstream>
#include <string>

namespace {
constexpr std::uint32_t hull_slot_address = 0x803A53A4;
constexpr std::uint32_t arena_base = 0x8017CEE0;
constexpr unsigned arena_bank_size = 0x10000;
constexpr unsigned geometry_offset = (4 + 6 + 10) * 4;
constexpr std::uint32_t marker = 0x4D303035;

using Command = std::array<std::uint32_t, 2>;

constexpr std::uint32_t rt64(unsigned command) {
    return (std::uint32_t(btga::hull_rt64_opcode) << 24) | command;
}

// Scoped RT64 state stacks. The combiner emits SHADE for RGB and alpha in
// both cycles. Preserve the game's depth, blending and fog setup.
constexpr Command neutral_start[] = {
    {rt64(0x29), 0}, {rt64(0x1B), 0}, {rt64(0x19), 0},
    {0xD9B1F9FF, 0x00200404}, // Clear lighting, texture generation and cull bits.
    {0xE7000000, 0},
    {0xE2001E01, 0},          // Clear alpha compare.
    {0xFCFFFFFF, 0xFFFE793C}, // SHADE/SHADE, both cycles.
};
constexpr Command neutral_end[] = {
    {0xE7000000, 0}, {rt64(0x1A), 0}, {rt64(0x1C), 0}, {rt64(0x2A), 0},
};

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

bool btga::neutral_hull_requested() {
    const char* path = std::getenv("BTGA_REPLACEMENT_HULL");
    const char* mode = std::getenv("BTGA_REPLACEMENT_MATERIAL");
    return path && *path && (!mode || std::string_view{mode} != "inherited");
}

btga::HullBounds btga::hull_bounds(const HullMesh& mesh) {
    HullBounds result;
    if (!mesh.vertex_count || mesh.vertex_count > mesh.vertices.size()) return result;
    for (unsigned axis = 0; axis < 3; ++axis) {
        result.minimum[axis] = result.maximum[axis] = mesh.vertices[0][axis];
        for (unsigned i = 1; i < mesh.vertex_count; ++i) {
            result.minimum[axis] = std::min(result.minimum[axis], int(mesh.vertices[i][axis]));
            result.maximum[axis] = std::max(result.maximum[axis], int(mesh.vertices[i][axis]));
        }
    }
    return result;
}

unsigned btga::hull_allocation_slots(const HullMesh& mesh, HullMaterial material) {
    return geometry_offset / 8 + 3 + mesh.triangle_count + mesh.vertex_count * 2 +
           (material == HullMaterial::neutral ? std::size(neutral_start) + std::size(neutral_end) : 0);
}

bool btga::write_hull_model(std::span<std::uint8_t> memory, std::uint32_t address,
                           std::uint32_t model, const HullMesh& mesh, HullMaterial material) {
    if (!valid_mesh(mesh)) return false;
    const auto bytes = hull_allocation_slots(mesh, material) * 8;
    if ((address & 7U) || !arena_range(address, bytes) ||
        !range(memory, address, bytes) || !range(memory, model, 16)) return false;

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
    const std::uint32_t vertices = address + bytes - mesh.vertex_count * 16;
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
    auto command_address = geometry;
    const auto emit = [&](std::uint32_t w0, std::uint32_t w1) {
        store(command_address, w0);
        store(command_address + 4, w1);
        command_address += 8;
    };
    emit(0, marker);
    const bool neutral = material == HullMaterial::neutral;
    if (neutral) {
        for (auto [w0, w1] : neutral_start) emit(w0, w1);
    }
    emit(0x01000000U | (mesh.vertex_count << 12) | (mesh.vertex_count << 1), vertices);

    std::array<std::array<double, 3>, 32> normals{};
    for (unsigned i = 0; i < mesh.triangle_count; ++i) {
        const auto [a, b, c] = mesh.triangles[i];
        emit(0x05000000U | (a << 17) | (b << 9) | (c << 1), 0);
        const auto& p = mesh.vertices[a];
        const auto& q = mesh.vertices[b];
        const auto& r = mesh.vertices[c];
        const double ux = q[0] - p[0], uy = q[1] - p[1], uz = q[2] - p[2];
        const double vx = r[0] - p[0], vy = r[1] - p[1], vz = r[2] - p[2];
        for (unsigned index : {a, b, c}) {
            normals[index][0] += uy * vz - uz * vy;
            normals[index][1] += uz * vx - ux * vz;
            normals[index][2] += ux * vy - uy * vx;
        }
    }
    if (neutral) {
        for (auto [w0, w1] : neutral_end) emit(w0, w1);
    }
    emit(0xDF000000, 0);
    for (unsigned i = 0; i < mesh.vertex_count; ++i) {
        const auto [x, y, z] = mesh.vertices[i];
        const auto bits = [](std::int16_t value) { return std::uint32_t(std::uint16_t(value)); };
        const auto vertex = vertices + 16 * i;
        store(vertex, (bits(x) << 16) | bits(y));
        store(vertex + 4, bits(z) << 16);
        store(vertex + 8, (bits(x) << 16) | bits(z));

        auto [nx, ny, nz] = normals[i];
        const auto length = std::hypot(nx, ny, nz);
        if (length > 0) {
            nx /= length;
            ny /= length;
            nz /= length;
        } else {
            ny = 1.0;
        }
        if (neutral) {
            const unsigned gray = 130 + unsigned(std::lround(94 * std::max(0.0, ny)));
            store(vertex + 12, (gray << 24) | (gray << 16) | (gray << 8) | 255);
        } else {
            const auto component = [](double n) { return unsigned(std::uint8_t(std::lround(127 * n))); };
            store(vertex + 12, (component(nx) << 24) | (component(ny) << 16) |
                               (component(nz) << 8) | 255);
        }
    }
    return true;
}

namespace {
bool in_arena(std::span<const std::uint8_t> memory, std::uint32_t address, unsigned size) {
    return !(address & 7U) && arena_range(address, size) && range(memory, address, size);
}

bool same_bank(std::uint32_t first, std::uint32_t second) {
    return (first - arena_base) / arena_bank_size == (second - arena_base) / arena_bank_size;
}
} // namespace

std::optional<btga::HullSubmission> btga::inspect_hull_submission(
    std::span<const std::uint8_t> memory, std::uint32_t address) {
    if (!in_arena(memory, address, 16)) return std::nullopt;
    const auto entry = address;
    if (word(memory, address + 8) == 0xDE010000) address = word(memory, address + 12);
    if (!in_arena(memory, address, 16) || !same_bank(entry, address) ||
        word(memory, address) != 0 || word(memory, address + 4) != marker) return std::nullopt;

    auto cursor = address + 8;
    const bool neutral = word(memory, cursor) == rt64(0x29);
    auto verify = [&](const auto& commands) {
        for (auto [w0, w1] : commands) {
            if (!in_arena(memory, cursor, 8) || !same_bank(address, cursor) ||
                word(memory, cursor) != w0 || word(memory, cursor + 4) != w1) return false;
            cursor += 8;
        }
        return true;
    };
    if (neutral && !verify(neutral_start)) return std::nullopt;
    if (!in_arena(memory, cursor, 8) || !same_bank(address, cursor)) return std::nullopt;
    const auto vtx = word(memory, cursor);
    const auto count = (vtx >> 12) & 0xFF;
    const auto vertices = word(memory, cursor + 4);
    if ((vtx >> 24) != 1 || count < 3 || count > 32 || ((vtx >> 1) & 127) != count ||
        !in_arena(memory, vertices, count * 16) || !same_bank(address, vertices)) return std::nullopt;

    unsigned triangles = 0;
    for (cursor += 8; in_arena(memory, cursor, 8) && same_bank(address, cursor); cursor += 8) {
        const auto op = word(memory, cursor);
        if ((op >> 24) != 5) break;
        if (++triangles > 60 || ((op >> 17) & 127) >= count ||
            ((op >> 9) & 127) >= count || ((op >> 1) & 127) >= count) return std::nullopt;
    }
    if (!triangles || (neutral && !verify(neutral_end)) ||
        !in_arena(memory, cursor, 8) || cursor + 8 != vertices ||
        word(memory, cursor) != 0xDF000000 || word(memory, cursor + 4) != 0) return std::nullopt;

    HullMesh decoded;
    decoded.vertex_count = count;
    for (unsigned i = 0; i < count; ++i) {
        const auto xy = word(memory, vertices + i * 16);
        const auto zf = word(memory, vertices + i * 16 + 4);
        const auto signed_half = [](auto v) { return std::bit_cast<std::int16_t>(std::uint16_t(v)); };
        decoded.vertices[i] = {signed_half(xy >> 16), signed_half(xy), signed_half(zf >> 16)};
    }
    return HullSubmission{address, vertices, count, triangles,
                          (address - arena_base) / arena_bank_size, hull_bounds(decoded)};
}

bool btga::is_hull_submission(std::span<const std::uint8_t> memory, std::uint32_t address) {
    return inspect_hull_submission(memory, address).has_value();
}
