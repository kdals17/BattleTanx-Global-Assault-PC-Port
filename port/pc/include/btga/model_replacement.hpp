#pragma once

#include <array>
#include <cstdint>
#include <iosfwd>
#include <filesystem>
#include <optional>
#include <span>
#include <vector>

namespace btga {

struct HullMesh {
    std::array<std::array<std::int16_t, 3>, 256> vertices{};
    std::array<std::array<unsigned, 3>, 384> triangles{};
    std::array<std::array<std::uint8_t, 3>, 256> colors{};
    bool colored = false;
    unsigned vertex_count = 0;
    unsigned triangle_count = 0;
};

// MOD005-HULL 1, then vertex/triangle counts, signed XYZ vertices and
// zero-based triangle indices. No guest commands or addresses in the asset.
std::optional<HullMesh> read_hull_mesh(std::istream& input);
std::optional<HullMesh> load_hull_mesh(const std::filesystem::path& path);

// Indexed by the healthy M1A1 model slot.
inline constexpr std::array<const char*, 4> vehicle_components{"turret", "hull", "left_track", "right_track"};
struct VehicleMesh { std::array<HullMesh, 4> meshes; };
std::optional<VehicleMesh> load_vehicle_mesh(const std::filesystem::path& directory);
unsigned vehicle_component_mask(const char* selection);
bool healthy_m1a1(std::span<const std::uint8_t> memory, std::uint32_t tank);
std::optional<unsigned> vehicle_draw_slot(std::span<const std::uint8_t> memory, std::uint32_t model,
    std::uint32_t object, std::uint32_t stack, std::uint32_t flags, unsigned selection);

enum class HullMaterial { inherited, neutral };

inline constexpr std::uint8_t hull_rt64_opcode = 0x64;
bool neutral_hull_requested();
std::optional<unsigned> hull_tag_slot(std::uint32_t tag);

struct HullBounds {
    std::array<int, 3> minimum{};
    std::array<int, 3> maximum{};
};

struct HullSubmission {
    std::uint32_t geometry = 0;
    std::uint32_t vertices = 0;
    unsigned vertex_count = 0;
    unsigned triangle_count = 0;
    unsigned bank = 0;
    HullBounds bounds;
    unsigned slot = 1;
    unsigned batch_count = 1;
    unsigned arena_bytes = 0;
};

unsigned hull_batch_count(const HullMesh& mesh);
HullBounds hull_bounds(const HullMesh& mesh);
unsigned hull_allocation_slots(const HullMesh& mesh, HullMaterial material);
std::optional<HullSubmission> inspect_hull_submission(std::span<const std::uint8_t> memory,
                                                     std::uint32_t address);

// The live cursor is shared with the game's original display-list allocator.
std::optional<unsigned> active_hull_bank(std::span<const std::uint8_t> memory);
std::optional<std::uint32_t> next_hull_arena(std::span<const std::uint8_t> memory, unsigned slots);
std::optional<std::uint32_t> reserve_hull_arena(std::span<std::uint8_t> memory, unsigned slots,
                                                std::uint32_t expected_address = 0);

class HullGeometryRoutes {
public:
    static std::optional<HullGeometryRoutes> make(std::span<const std::uint8_t> memory,
        std::uint32_t original, std::uint32_t staged, std::uint32_t empty_list);
    std::optional<std::uint32_t> lookup(std::uint32_t geometry) const;

private:
    std::array<std::array<std::uint32_t, 2>, 48> routes_{};
    unsigned count_ = 0;
};

int hull_arena_bank(std::uint32_t address);

inline constexpr unsigned hull_descriptor_bytes = 16;

bool copy_hull_descriptor(std::span<std::uint8_t> memory, std::uint32_t address,
                          std::uint32_t model);
// A bounded plan for a direct VTX/TRI1/ENDDL original hull. Bytes stay in
// the current process and the translated graphics arena.
class HullRelocation {
public:
    static std::optional<HullRelocation> make(std::span<const std::uint8_t> memory,
                                               std::uint32_t model);
    unsigned slots() const { return static_cast<unsigned>(words_.size() / 2); }
    bool write(std::span<std::uint8_t> memory, std::uint32_t address) const;

private:
    std::vector<std::uint32_t> words_;
    std::vector<unsigned> pointers_;
};

std::optional<std::uint32_t> relocated_hull_submission(std::span<const std::uint8_t> memory,
                                                       std::uint32_t address);
std::optional<std::uint32_t> original_hull_submission(std::span<const std::uint8_t> memory,
                                                      std::uint32_t address);
std::optional<std::array<double, 16>> decode_hull_matrix(std::span<const std::uint8_t> memory,
                                                         std::uint32_t address);

bool is_hull_draw(std::span<const std::uint8_t> memory, std::uint32_t model,
                  std::uint32_t object, std::uint32_t stack, std::uint32_t flags);
bool write_hull_model(std::span<std::uint8_t> memory, std::uint32_t address,
                      std::uint32_t model, const HullMesh& mesh,
                      HullMaterial material = HullMaterial::inherited, unsigned slot = 1);
bool is_hull_submission(std::span<const std::uint8_t> memory, std::uint32_t address);

} // namespace btga
