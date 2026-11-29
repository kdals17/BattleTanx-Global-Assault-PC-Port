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
constexpr std::uint32_t arena_state = 0x80114510;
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

std::optional<btga::VehicleMesh> btga::load_vehicle_mesh(const std::filesystem::path& directory) {
    std::ifstream manifest(directory / "vehicle.txt", std::ios::binary | std::ios::ate);
    if (!manifest || manifest.tellg() != 15) return std::nullopt;
    manifest.seekg(0);
    std::string header;
    if (!std::getline(manifest, header) || header != "BTGA-VEHICLE 1") return std::nullopt;
    VehicleMesh vehicle;
    for (unsigned slot = 0; slot < vehicle_components.size(); ++slot) {
        const auto mesh = load_hull_mesh(directory / (std::string(vehicle_components[slot]) + ".hull"));
        if (!mesh) return std::nullopt;
        vehicle.meshes[slot] = *mesh;
    }
    return vehicle;
}

unsigned btga::vehicle_component_mask(const char* selection) {
    const std::string_view value = selection ? selection : "all";
    if (value == "all") return 15;
    if (value == "tracks") return 12;
    for (unsigned slot = 0; slot < vehicle_components.size(); ++slot) {
        if (value == vehicle_components[slot]) return 1U << slot;
    }
    return 0;
}

bool btga::healthy_m1a1(std::span<const std::uint8_t> memory, std::uint32_t tank) {
    if (!range(memory, tank, 0x1DC) || word(memory, tank + 0x98) != 0) return false;
    const auto maximum = std::bit_cast<std::int32_t>(word(memory, tank + 0x1D4));
    const auto health = std::bit_cast<std::int32_t>(word(memory, tank + 0x1D8));
    return maximum > 0 && health > maximum / 2;
}

std::optional<unsigned> btga::vehicle_draw_slot(std::span<const std::uint8_t> memory,
    std::uint32_t model, std::uint32_t object, std::uint32_t stack, std::uint32_t flags, unsigned selection) {
    constexpr auto table = hull_slot_address - 4;
    if (flags || !range(memory, table, 16) || !range(memory, model, 16) ||
        !range(memory, object, 68) || !range(memory, stack, 40) ||
        word(memory, stack + 0x10) || !(word(memory, stack + 0x14) & 15U) ||
        word(memory, stack + 0x20) || word(memory, stack + 0x24)) return std::nullopt;
    std::optional<unsigned> match;
    for (unsigned slot = 0; slot < vehicle_components.size(); ++slot) {
        if (word(memory, table + 4 * slot) != model) continue;
        if (match) return std::nullopt;
        match = slot;
    }
    if (!match || !(selection & (1U << *match)) ||
        word(memory, stack + 0x1C) != (*match < 2 ? 1U : 2U)) return std::nullopt;
    return match;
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
    const char* control = std::getenv("BTGA_REPLACEMENT_CONTROL");
    const std::string_view selected = control ? control : "";
    const char* vehicle = std::getenv("BTGA_REPLACEMENT_VEHICLE");
    return ((path && *path) || (vehicle && *vehicle)) && selected != "descriptor" && selected != "relocated" &&
           (!mode || std::string_view{mode} != "inherited");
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
                           std::uint32_t model, const HullMesh& mesh, HullMaterial material, unsigned slot) {
    if (slot >= vehicle_components.size() || !valid_mesh(mesh)) return false;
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
    emit(0, slot == 1 ? marker : 0x53303900U + slot);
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
            constexpr std::array<unsigned, 4> base_shade{150, 130, 95, 95};
            const unsigned gray = base_shade[slot] + unsigned(std::lround(94 * std::max(0.0, ny)));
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

int btga::hull_arena_bank(std::uint32_t address) {
    return arena_range(address, 1) ? static_cast<int>((address - arena_base) / arena_bank_size) : -1;
}

std::optional<unsigned> btga::active_hull_bank(std::span<const std::uint8_t> memory) {
    if (!range(memory, arena_state, 4)) return std::nullopt;
    const auto bank = (word(memory, arena_state) >> 8) & 255U;
    return bank < 3 ? std::optional{bank} : std::nullopt;
}

std::optional<std::uint32_t> btga::next_hull_arena(std::span<const std::uint8_t> memory, unsigned slots) {
    const auto bank = active_hull_bank(memory);
    if (!bank || !slots || slots > arena_bank_size / 8) return std::nullopt;
    const auto state = word(memory, arena_state);
    const unsigned cursor = state >> 16;
    if (cursor > arena_bank_size / 8 - slots) return std::nullopt;
    const auto address = arena_base + *bank * arena_bank_size + cursor * 8;
    if (!in_arena(memory, address, slots * 8)) return std::nullopt;
    return address;
}

std::optional<std::uint32_t> btga::reserve_hull_arena(std::span<std::uint8_t> memory, unsigned slots,
                                                      std::uint32_t expected_address) {
    const auto address = next_hull_arena(memory, slots);
    if (!address || (expected_address && expected_address != *address)) return std::nullopt;
    const auto state = word(memory, arena_state);
    const unsigned cursor = state >> 16;
    // D_80114510 is the high halfword in the word-swapped RDRAM word.
    // D_80114512 and the adjoining byte are owned by the game.
    const auto updated = ((cursor + slots) << 16) | (state & 0xFFFFU);
    std::memcpy(memory.data() + (arena_state - 0x80000000U), &updated, sizeof(updated));
    return address;
}

std::optional<btga::HullGeometryRoutes> btga::HullGeometryRoutes::make(
    std::span<const std::uint8_t> memory, std::uint32_t original, std::uint32_t staged,
    std::uint32_t empty_list) {
    if (!range(memory, original, hull_descriptor_bytes) || !in_arena(memory, staged, hull_descriptor_bytes)) {
        return std::nullopt;
    }
    const auto lod_count = word(memory, original + 12) >> 24;
    const auto original_lods = word(memory, original), staged_lods = word(memory, staged);
    if (!lod_count || lod_count > 3 || (word(memory, staged + 12) >> 24) != lod_count ||
        !range(memory, original_lods, lod_count * 8) ||
        !in_arena(memory, staged_lods, lod_count * 8) || !same_bank(staged, staged_lods)) {
        return std::nullopt;
    }
    if (empty_list && (!in_arena(memory, empty_list, 8) || !same_bank(staged, empty_list) ||
                       word(memory, empty_list) != 0xDF000000 || word(memory, empty_list + 4) != 0)) {
        return std::nullopt;
    }

    HullGeometryRoutes result;
    for (unsigned lod = 0; lod < lod_count; ++lod) {
        const auto parts = word(memory, original_lods + lod * 8);
        const auto count = word(memory, original_lods + lod * 8 + 4) >> 24;
        const auto staged_parts = word(memory, staged_lods + lod * 8);
        const auto staged_count = word(memory, staged_lods + lod * 8 + 4) >> 24;
        // Part records use 4-byte alignment and a 12-byte stride in the
        // authored staging layout. Only the RSP command lists need 8 bytes.
        if (!count || count > 16 || staged_count != (empty_list ? 1U : count) ||
            !range(memory, parts, count * 12) ||
            !range(memory, staged_parts, staged_count * 12) ||
            !arena_range(staged_parts, staged_count * 12) || !same_bank(staged, staged_parts)) {
            return std::nullopt;
        }
        for (unsigned index = 0; index < count; ++index) {
            const auto from = word(memory, parts + index * 12 + 8);
            const auto to = empty_list && index ? empty_list : word(memory, staged_parts + index * 12 + 8);
            if (!range(memory, from, 8) || !in_arena(memory, to, 8) || !same_bank(staged, to)) return std::nullopt;
            if (const auto existing = result.lookup(from)) {
                // A C pointer shared between first and later parts cannot be routed by address.
                if (*existing != to) return std::nullopt;
            } else {
                result.routes_[result.count_++] = {from, to};
            }
        }
    }
    return result;
}

std::optional<std::uint32_t> btga::HullGeometryRoutes::lookup(std::uint32_t geometry) const {
    for (unsigned index = 0; index < count_; ++index) {
        if (routes_[index][0] == geometry) return routes_[index][1];
    }
    return std::nullopt;
}

bool btga::copy_hull_descriptor(std::span<std::uint8_t> memory, std::uint32_t address,
                                std::uint32_t model) {
    if (!in_arena(memory, address, hull_descriptor_bytes) ||
        !range(memory, model, hull_descriptor_bytes) ||
        (model < arena_base + 3 * arena_bank_size && model + hull_descriptor_bytes > arena_base) ||
        !range(memory, hull_slot_address, 4) ||
        word(memory, hull_slot_address) != model) return false;
    const auto count = word(memory, model + 12) >> 24;
    const auto lods = word(memory, model);
    if (!count || count > 3 || !range(memory, lods, count * 8)) return false;
    for (unsigned i = 0; i < count; ++i) {
        const auto parts = word(memory, lods + i * 8);
        const auto n = word(memory, lods + i * 8 + 4) >> 24;
        if (!n || n > 16 || !range(memory, parts, n * 12)) return false;
    }
    std::memcpy(memory.data() + (address - 0x80000000U),
                memory.data() + (model - 0x80000000U), hull_descriptor_bytes);
    return true;
}

namespace {
constexpr std::uint32_t relocated_marker = 0x4D303037;
constexpr unsigned max_relocated_words = 8192;

std::uint32_t unwrap_hull_list(std::span<const std::uint8_t> memory, std::uint32_t address) {
    for (const unsigned prefix : {1U, 2U}) {
        if (in_arena(memory, address, (prefix + 1) * 8) &&
            word(memory, address + prefix * 8) == 0xDE010000) {
            return word(memory, address + prefix * 8 + 4);
        }
    }
    return address;
}
} // namespace

std::optional<btga::HullRelocation> btga::HullRelocation::make(
    std::span<const std::uint8_t> memory, std::uint32_t model) {
    if (!range(memory, hull_slot_address, 4) || word(memory, hull_slot_address) != model ||
        !range(memory, model, hull_descriptor_bytes)) return std::nullopt;

    const auto lod_count = word(memory, model + 12) >> 24;
    const auto lods = word(memory, model);
    if (!lod_count || lod_count > 3 || !range(memory, lods, lod_count * 8)) return std::nullopt;

    HullRelocation result;
    auto& words = result.words_;
    words = {16, word(memory, model + 4), word(memory, model + 8), word(memory, model + 12)};
    words.resize(4 + 2 * lod_count);
    result.pointers_.push_back(0);
    // Distinct LODs can share a C list. Keep one relocated list per source address.
    std::vector<std::pair<std::uint32_t, unsigned>> geometry_offsets;

    const auto pointer = [&](unsigned entry, unsigned target) {
        words[entry] = target * 4;
        result.pointers_.push_back(entry);
    };
    for (unsigned lod = 0; lod < lod_count; ++lod) {
        const auto parts = word(memory, lods + lod * 8);
        const auto count_word = word(memory, lods + lod * 8 + 4);
        const auto count = count_word >> 24;
        if (!count || count > 16 || !range(memory, parts, count * 12)) return std::nullopt;

        const auto part_base = static_cast<unsigned>(words.size());
        pointer(4 + lod * 2, part_base);
        words[5 + lod * 2] = count_word;
        words.resize(words.size() + ((count * 3 + 1) & ~1U));
        for (unsigned index = 0; index < count; ++index) {
            const auto part = parts + index * 12;
            const auto target = part_base + index * 3;
            words[target] = word(memory, part);
            words[target + 1] = word(memory, part + 4);
            const auto geometry = word(memory, part + 8);
            const auto seen = std::find_if(geometry_offsets.begin(), geometry_offsets.end(),
                [&](const auto& item) { return item.first == geometry; });
            if (seen != geometry_offsets.end()) {
                pointer(target + 2, seen->second);
                continue;
            }
            const auto list_base = static_cast<unsigned>(words.size());
            geometry_offsets.emplace_back(geometry, list_base);
            pointer(target + 2, list_base);
            words.insert(words.end(), {0, relocated_marker});

            struct Load { unsigned entry; std::uint32_t source; unsigned count; };
            std::vector<Load> loads;
            std::uint32_t populated_slots = 0;
            bool ended = false;
            bool drew = false;
            for (unsigned cmd = 0; cmd < 64; ++cmd) {
                const auto address = geometry + 8 * cmd;
                if (!range(memory, address, 8) || (address & 7U)) return std::nullopt;
                const auto w0 = word(memory, address), w1 = word(memory, address + 4);
                if (w0 == 0xDF000000 && w1 == 0) {
                    words.insert(words.end(), {w0, w1});
                    ended = true;
                    break;
                }
                if ((w0 >> 24) == 1) {
                    const auto n = (w0 >> 12) & 255U, end = (w0 >> 1) & 127U;
                    if (!n || n > end || end > 32 || (w1 & 7U) ||
                        !range(memory, w1, n * 16) ||
                        w0 != (0x01000000U | (n << 12) | (end << 1))) return std::nullopt;
                    for (unsigned slot = end - n; slot < end; ++slot) populated_slots |= 1U << slot;
                    loads.push_back({static_cast<unsigned>(words.size()) + 1, w1, n});
                    words.insert(words.end(), {0x01000000U | (n << 12) | (end << 1), 0});
                } else if ((w0 >> 24) == 5 && w1 == 0 && !(w0 & 0x00010101U)) {
                    const auto a = (w0 >> 17) & 127U, b = (w0 >> 9) & 127U, c = (w0 >> 1) & 127U;
                    if (a >= 32 || b >= 32 || c >= 32 ||
                        !(populated_slots & (1U << a)) || !(populated_slots & (1U << b)) ||
                        !(populated_slots & (1U << c))) return std::nullopt;
                    words.insert(words.end(), {0x05000000U | (a << 17) | (b << 9) | (c << 1), 0});
                    drew = true;
                } else {
                    // Branches, state commands and other opcodes need their original interpretation.
                    return std::nullopt;
                }
            }
            if (!ended || !drew || words.size() > max_relocated_words) return std::nullopt;
            for (const auto& load : loads) {
                const auto count_words = load.count * 4;
                if (words.size() + count_words > max_relocated_words) return std::nullopt;
                pointer(load.entry, static_cast<unsigned>(words.size()));
                for (unsigned w = 0; w < count_words; ++w) {
                    words.push_back(word(memory, load.source + w * 4));
                }
            }
        }
    }
    return result;
}

bool btga::HullRelocation::write(std::span<std::uint8_t> memory, std::uint32_t address) const {
    const auto bytes = slots() * 8;
    if (!bytes || !in_arena(memory, address, bytes)) return false;
    auto* output = memory.data() + (address - 0x80000000U);
    std::memcpy(output, words_.data(), bytes);
    for (auto entry : pointers_) {
        const auto fixed = address + words_[entry];
        std::memcpy(output + entry * 4, &fixed, sizeof(fixed));
    }
    return true;
}

std::optional<std::uint32_t> btga::relocated_hull_submission(
    std::span<const std::uint8_t> memory, std::uint32_t address) {
    const auto entry = address;
    address = unwrap_hull_list(memory, address);
    if (!in_arena(memory, entry, 8) || !in_arena(memory, address, 8) ||
        !same_bank(entry, address) || word(memory, address) != 0 ||
        word(memory, address + 4) != relocated_marker) return std::nullopt;
    return address;
}

std::optional<std::uint32_t> btga::original_hull_submission(
    std::span<const std::uint8_t> memory, std::uint32_t address) {
    if (!range(memory, hull_slot_address, 4)) return std::nullopt;
    const auto model = word(memory, hull_slot_address);
    if (!range(memory, model, hull_descriptor_bytes)) return std::nullopt;
    const auto lod_count = word(memory, model + 12) >> 24;
    const auto lods = word(memory, model);
    if (!lod_count || lod_count > 3 || !range(memory, lods, lod_count * 8)) return std::nullopt;
    const auto direct = address;
    address = unwrap_hull_list(memory, address);
    for (unsigned lod = 0; lod < lod_count; ++lod) {
        const auto parts = word(memory, lods + lod * 8);
        const auto count = word(memory, lods + lod * 8 + 4) >> 24;
        if (!count || !range(memory, parts, count * 12)) continue;
        for (unsigned index = 0; index < count; ++index) {
            const auto geometry = word(memory, parts + index * 12 + 8);
            if (geometry && (address == geometry || direct == geometry)) return geometry;
        }
    }
    return std::nullopt;
}

std::optional<std::array<double, 16>> btga::decode_hull_matrix(
    std::span<const std::uint8_t> memory, std::uint32_t address) {
    if ((address & 7U) || !range(memory, address, 64)) return std::nullopt;
    std::array<double, 16> result;
    for (unsigned i = 0; i < result.size(); ++i) {
        const auto shift = (i & 1U) ? 0U : 16U;
        const auto integer = (word(memory, address + (i / 2) * 4) >> shift) & 0xFFFF;
        const auto fraction = (word(memory, address + 32 + (i / 2) * 4) >> shift) & 0xFFFF;
        result[i] = std::bit_cast<std::int32_t>((integer << 16) | fraction) / 65536.0;
    }
    return result;
}

std::optional<btga::HullSubmission> btga::inspect_hull_submission(
    std::span<const std::uint8_t> memory, std::uint32_t address) {
    if (!in_arena(memory, address, 16)) return std::nullopt;
    const auto entry = address;
    address = unwrap_hull_list(memory, address);
    if (!in_arena(memory, address, 16) || !same_bank(entry, address) ||
        word(memory, address) != 0) return std::nullopt;
    const auto tag = word(memory, address + 4);
    const auto slot = tag == marker ? 1U : tag - 0x53303900U;
    if (slot >= vehicle_components.size()) return std::nullopt;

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
                          (address - arena_base) / arena_bank_size, hull_bounds(decoded), slot};
}

bool btga::is_hull_submission(std::span<const std::uint8_t> memory, std::uint32_t address) {
    return inspect_hull_submission(memory, address).has_value();
}
