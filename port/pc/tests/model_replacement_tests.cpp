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
    require(argc == 11, "expected legacy assets and all production profiles");
    const auto box = btga::load_hull_mesh(argv[2]);
    require(box && box->vertex_count == 8 && box->triangle_count == 12, "invalid diagnostic box");
    const auto box_bounds = btga::hull_bounds(*box);
    require(box_bounds.minimum == std::array{-24, 0, -47} &&
            box_bounds.maximum == std::array{24, 26, 47}, "incorrect diagnostic box bounds");
    unsigned edges[8][8]{};
    for (unsigned index = 0; index < box->triangle_count; ++index) {
        const auto [a, b, c] = box->triangles[index];
        ++edges[a][b];
        ++edges[b][c];
        ++edges[c][a];
    }
    for (unsigned a = 0; a < 8; ++a) {
        for (unsigned b = 0; b < 8; ++b) {
            require(edges[a][b] == edges[b][a] && edges[a][b] <= 1, "box edge is open or duplicated");
        }
    }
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
    constexpr std::uint32_t copy = destination + 0xA00;
    require(btga::copy_hull_descriptor(memory, copy, original), "descriptor control rejected");
    for (unsigned offset = 0; offset < 16; offset += 4) {
        require(access(memory, copy + offset) == access(memory, original + offset),
                "descriptor control changed original LOD pointer or metadata");
    }
    require(!btga::copy_hull_descriptor(memory, copy + 4, original), "unaligned descriptor accepted");
    require(!btga::copy_hull_descriptor(memory, copy, original + 16), "unrelated slot accepted");
    require(btga::original_hull_submission(memory, geometry) == geometry,
            "original geometry association missing");

    constexpr std::uint32_t source_dl = 0x80304000, source_vertices = source_dl + 24;
    access(memory, source_dl, 0x01003006);
    access(memory, source_dl + 4, source_vertices);
    access(memory, source_dl + 8, 0x05000204);
    access(memory, source_dl + 16, 0xDF000000);
    for (unsigned i = 0; i < 12; ++i) access(memory, source_vertices + 4 * i, i + 1);
    for (unsigned lod = 0; lod < 3; ++lod) {
        access(memory, lods + lod * 8 + 4, 0x01000000);
        access(memory, parts + lod * 12 + 8, source_dl);
    }
    const auto relocated = btga::HullRelocation::make(memory, original);
    require(relocated.has_value(), "valid direct lists could not be re-encoded");
    constexpr std::uint32_t relocated_address = destination + 0x1000;
    require(!relocated->write(memory, destination + 0xFFF8), "relocation crossed bank boundary");
    require(relocated->write(memory, relocated_address), "could not write relocated geometry");
    const auto new_lods = access(memory, relocated_address);
    const auto new_parts = access(memory, new_lods);
    const auto new_dl = access(memory, new_parts + 8);
    const auto new_vertices = access(memory, new_dl + 12);
    require(btga::relocated_hull_submission(memory, new_dl) == new_dl, "not recognized as relocated");
    require(access(memory, new_parts) == access(memory, parts) &&
            access(memory, new_parts + 4) == access(memory, parts + 4), "relocation changed material");
    require(access(memory, new_dl + 8) == 0x01003006 &&
            access(memory, new_dl + 16) == 0x05000204 &&
            access(memory, new_dl + 24) == 0xDF000000, "relocation changed draw commands");
    require(new_vertices != source_vertices && new_vertices % 8 == 0, "incorrect relocated DMA pointer");
    for (unsigned i = 0; i < 12; ++i) {
        require(access(memory, new_vertices + 4 * i) == access(memory, source_vertices + 4 * i),
                "relocation changed vertex data");
    }
    require(access(memory, parts + 8) == source_dl, "relocation modified the source part");
    access(memory, source_dl + 8, 0x05000206);
    require(!btga::HullRelocation::make(memory, original), "unloaded index accepted");
    access(memory, source_dl + 8, 0xDE000000);
    require(!btga::HullRelocation::make(memory, original), "nested list accepted");

    constexpr std::uint32_t matrix_addr = 0x80305000;
    access(memory, matrix_addr, 0x00010000);
    access(memory, matrix_addr + 24, 0xFFFE0040);
    access(memory, matrix_addr + 56, 0x80004000);
    const auto matrix = btga::decode_hull_matrix(memory, matrix_addr);
    require(matrix && (*matrix)[0] == 1.0 && (*matrix)[12] == -1.5 && (*matrix)[13] == 64.25,
            "fixed-point matrix decoded incorrectly");
    require(!btga::decode_hull_matrix(memory, matrix_addr + 2), "unaligned matrix accepted");
    constexpr std::uint32_t arena_state = 0x80114510;
    for (unsigned generation = 0; generation < 7; ++generation) {
        const unsigned bank = generation % 3;
        const auto bank_base = destination + 0x10000 * bank;
        access(memory, arena_state, (bank << 8) | 0x5A);
        require(btga::active_hull_bank(memory) == bank, "invalid bank lane decode");
        require(btga::next_hull_arena(memory, 2) == bank_base &&
                access(memory, arena_state) == ((bank << 8) | 0x5A),
                "checking the free tail consumed slots");
        require(!btga::reserve_hull_arena(memory, 2, bank_base + 8) &&
                access(memory, arena_state) == ((bank << 8) | 0x5A),
                "failed publication changed the cursor");
        const auto desc = btga::reserve_hull_arena(memory, 2, bank_base);
        require(desc == bank_base && btga::copy_hull_descriptor(memory, *desc, original),
                "banked descriptor reservation failed");
        const auto authored = btga::reserve_hull_arena(memory,
            btga::hull_allocation_slots(*mesh, btga::HullMaterial::inherited) + 1);
        require(authored == bank_base + 16 && btga::write_hull_model(memory, *authored, original, *mesh),
                "authored allocation overlapped descriptor");
        const auto authored_empty = *authored +
            8 * btga::hull_allocation_slots(*mesh, btga::HullMaterial::inherited);
        access(memory, authored_empty, 0xDF000000);
        access(memory, authored_empty + 4, 0);
        const auto routes = btga::HullGeometryRoutes::make(memory, original, *authored, authored_empty);
        require(routes && routes->lookup(source_dl) && !routes->lookup(source_dl + 8),
                "authored routing did not preserve unrelated draw pointers");
        require(btga::is_hull_submission(memory, *routes->lookup(source_dl)),
                "routed geometry is not a complete authored list");
        require((access(memory, arena_state) & 0xFFFF) == ((bank << 8) | 0x5A),
                "reservation overwrote the bank flags");
        require(access(memory, original) == lods && access(memory, *desc) == lods,
                "descriptor reservation changed original LOD data");
    }
    access(memory, arena_state, 0x1FFF025A);
    require(!btga::reserve_hull_arena(memory, 2) && access(memory, arena_state) == 0x1FFF025A,
            "failed allocation changed cursor or crossed bank");
    require(btga::reserve_hull_arena(memory, 1) == destination + 0x2FFF8,
            "last legal slot was rejected");
    require(!btga::reserve_hull_arena(memory, 1), "full bank returned memory");
    access(memory, arena_state, 0xFFFF005A);
    require(!btga::reserve_hull_arena(memory, 1), "negative guest cursor accepted");
    access(memory, arena_state, 0x0000035A);
    require(!btga::reserve_hull_arena(memory, 1), "invalid bank accepted");

    require(!btga::copy_hull_descriptor(memory, copy, original + 0x100), "non-slot descriptor copied");
    access(memory, original, 0x807FFFFC);
    require(!btga::copy_hull_descriptor(memory, copy, original), "truncated descriptor LOD table copied");
    access(memory, original, lods);
    const auto relocated_routes = btga::HullGeometryRoutes::make(memory, original, relocated_address, 0);
    require(relocated_routes && relocated_routes->lookup(source_dl) == new_dl,
            "relocated routes did not preserve source geometry selection");

    constexpr std::uint32_t second_parts = 0x80306000;
    access(memory, lods, second_parts);
    access(memory, lods + 4, 0x02000000);
    access(memory, second_parts + 8, source_dl);
    access(memory, second_parts + 20, source_dl);
    access(memory, destination + 0x500, 0xDF000000);
    access(memory, destination + 0x504, 0);
    require(!btga::HullGeometryRoutes::make(memory, original, destination, destination + 0x500),
            "ambiguous shared geometry was routed");
    const auto scout = btga::load_vehicle_mesh(argv[3]);
    require(scout && btga::load_vehicle_mesh(argv[4]), "generated package is invalid");
    require(!btga::load_vehicle_mesh(std::filesystem::path(argv[3]) / "missing"), "missing package loaded");
    require(btga::vehicle_component_mask(nullptr) == 15 && btga::vehicle_component_mask("tracks") == 12 &&
            btga::vehicle_component_mask("turret") == 1 && btga::vehicle_component_mask("invalid") == 0,
            "incorrect component mask");
    const auto turret = btga::hull_bounds(scout->meshes[0]);
    const auto left = btga::hull_bounds(scout->meshes[2]);
    const auto right = btga::hull_bounds(scout->meshes[3]);
    require(turret.minimum[1] == 26 && turret.maximum[2] == 84, "turret assembly is miscalibrated");
    require(left.minimum[0] > 0 && right.maximum[0] < 0 && left.minimum[1] == right.minimum[1],
            "track placement is incorrect");

    constexpr std::uint32_t tank = 0x80308000;
    access(memory, tank + 0x1D4, 100);
    access(memory, tank + 0x1D8, 51);
    require(btga::healthy_m1a1(memory, tank), "healthy tank rejected");
    access(memory, tank + 0x1D8, 50);
    require(!btga::healthy_m1a1(memory, tank), "damaged tank accepted");
    access(memory, tank + 0x1D8, 100);
    access(memory, tank + 0x98, 1);
    require(!btga::healthy_m1a1(memory, tank), "unrelated vehicle accepted");
    access(memory, 0x80114510, 0);
    for (unsigned slot = 0; slot < 4; ++slot) {
        const auto source = tank + 0x200 + 16 * slot;
        access(memory, 0x803A53A0 + 4 * slot, source);
        access(memory, source, lods);
        access(memory, source + 12, 0x03000000);
        const auto prefix = slot < 2 ? 1U : 2U;
        access(memory, stack + 0x1C, prefix);
        require(btga::vehicle_draw_slot(memory, source, object, stack, 0, 15) == slot,
                "incorrect healthy slot selected");
        require(!btga::vehicle_draw_slot(memory, source, object, stack, 0, 15 ^ (1U << slot)),
                "disabled slot selected");
        const auto allocation = btga::reserve_hull_arena(memory,
            btga::hull_allocation_slots(scout->meshes[slot], btga::HullMaterial::neutral));
        require(allocation && btga::write_hull_model(memory, *allocation, source, scout->meshes[slot],
                    btga::HullMaterial::neutral, slot), "component encoding failed");
        const auto component_lods = access(memory, *allocation);
        const auto component_parts = access(memory, component_lods);
        const auto component_geo = access(memory, component_parts + 8);
        const auto prefix_address = btga::reserve_hull_arena(memory, prefix + 1);
        require(prefix_address.has_value(), "component prefix allocation failed");
        access(memory, *prefix_address, 0xFB000000);
        if (prefix == 2) access(memory, *prefix_address + 8, 0xF2000000);
        access(memory, *prefix_address + prefix * 8, 0xDE010000);
        access(memory, *prefix_address + prefix * 8 + 4, component_geo);
        const auto submission = btga::inspect_hull_submission(memory, *prefix_address);
        require(submission && submission->slot == slot &&
                submission->vertex_count == scout->meshes[slot].vertex_count,
                "component identity was lost in the render prefix");
    }
    const auto standard = btga::load_vehicle_mesh(argv[5]);
    const auto enhanced = btga::load_vehicle_mesh(argv[6]);
    const auto cinder_standard = btga::load_vehicle_mesh(argv[7]);
    const auto cinder_enhanced = btga::load_vehicle_mesh(argv[8]);
    const auto breakwater = btga::load_vehicle_mesh(argv[9]);
    const auto freight = btga::load_hull_mesh(argv[10]);
    require(standard && enhanced && cinder_standard && cinder_enhanced && breakwater && freight && freight->colored,
            "invalid production package");
    require(btga::hull_bounds(breakwater->meshes[0]).maximum[2] == 84 &&
            btga::hull_bounds(breakwater->meshes[2]).minimum[0] > 0 &&
            btga::hull_bounds(breakwater->meshes[3]).maximum[0] < 0,
            "Breakwater native transforms no longer match the component contract");
    require(btga::hull_tag_slot(0x4D303035) == 1 && btga::hull_tag_slot(0x53303903) == 3 &&
            !btga::hull_tag_slot(0), "RT64 observer does not recognize the authored geometry tags");
    for (const auto* vehicle : {&*standard, &*enhanced, &*cinder_standard, &*cinder_enhanced, &*breakwater}) {
        access(memory, 0x80114510, 0x00000200);
        unsigned slots_used = 0;
        for (unsigned slot = 0; slot < vehicle->meshes.size(); ++slot) {
            const auto& detail = vehicle->meshes[slot];
            require(detail.colored && btga::hull_batch_count(detail) > 1, "multi-batch color path not exercised");
            const auto slots = btga::hull_allocation_slots(detail, btga::HullMaterial::neutral);
            const auto address = btga::reserve_hull_arena(memory, slots);
            const auto src = tank + 0x200 + slot * 16;
            require(address == destination + 0x20000 + slots_used * 8 &&
                    btga::write_hull_model(memory, *address, src, detail,
                                           btga::HullMaterial::neutral, slot),
                    "could not stage production mesh");
            slots_used += slots;
            const auto staged_part = access(memory, access(memory, *address));
            const auto geometry_address = access(memory, staged_part + 8);
            const auto checked = btga::inspect_hull_submission(memory, geometry_address);
            require(checked && checked->batch_count == btga::hull_batch_count(detail) &&
                    checked->triangle_count == detail.triangle_count &&
                    checked->bounds.minimum == btga::hull_bounds(detail).minimum &&
                    checked->bounds.maximum == btga::hull_bounds(detail).maximum, "decoded mesh differs");
            unsigned index = 0;
            std::uint32_t vertex_address = 0;
            for (auto dl = geometry_address + 8; dl < checked->vertices; dl += 8) {
                const auto command = access(memory, dl);
                if ((command >> 24) == 1) vertex_address = access(memory, dl + 4);
                if ((command >> 24) != 5) continue;
                const std::array<unsigned, 3> face{(command >> 17) & 127,
                                                   (command >> 9) & 127, (command >> 1) & 127};
                for (unsigned corner = 0; corner < 3; ++corner) {
                    const auto at = vertex_address + 16 * face[corner];
                    require(std::array{guest_half(at), guest_half(at + 2), guest_half(at + 4)} ==
                            detail.vertices[detail.triangles[index][corner]], "batch remap changed authored winding");
                }
                ++index;
            }
            require(index == detail.triangle_count, "batch decoder lost triangles");
        }
        require(slots_used < 4096, "production packages exceed total arena budget");
    }
    std::istringstream oversized("BTGA-MESH 2 257 1");
    require(!btga::read_hull_mesh(oversized), "oversized production mesh accepted");
    std::istringstream bad_color("BTGA-MESH 2 3 1 0 0 0 256 0 0");
    require(!btga::read_hull_mesh(bad_color), "invalid production color accepted");
    std::cout << "Hull adapter checks passed\n";
}
