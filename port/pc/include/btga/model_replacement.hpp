#pragma once

#include <array>
#include <cstdint>
#include <iosfwd>
#include <filesystem>
#include <optional>
#include <span>

namespace btga {

struct HullMesh {
    std::array<std::array<std::int16_t, 3>, 32> vertices{};
    std::array<std::array<unsigned, 3>, 60> triangles{};
    unsigned vertex_count = 0;
    unsigned triangle_count = 0;
};

// MOD005-HULL 1, then vertex/triangle counts, signed XYZ vertices and
// zero-based triangle indices. No guest commands or addresses in the asset.
std::optional<HullMesh> read_hull_mesh(std::istream& input);
std::optional<HullMesh> load_hull_mesh(const std::filesystem::path& path);

inline constexpr unsigned hull_arena_words = 4 + 6 + 10 + 6 + 60 * 2 + 32 * 4;

bool is_hull_draw(std::span<const std::uint8_t> memory, std::uint32_t model,
                  std::uint32_t object, std::uint32_t stack, std::uint32_t flags);
bool write_hull_model(std::span<std::uint8_t> memory, std::uint32_t address,
                      std::uint32_t model, const HullMesh& mesh);
bool is_hull_submission(std::span<const std::uint8_t> memory, std::uint32_t address);

} // namespace btga
