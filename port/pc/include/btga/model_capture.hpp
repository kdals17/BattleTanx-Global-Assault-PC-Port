#pragma once

#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>

namespace btga {

struct ModelCaptureConfig {
    std::filesystem::path path;
    unsigned max_records = 128;
    unsigned max_frames = 1200;
    unsigned interval = 30;
    unsigned per_frame = 8;
    unsigned delay = 0;
    std::array<std::uint32_t, 32> slots{};
    unsigned slot_count = 0;
    std::string mode;
    static ModelCaptureConfig from_environment();
};

struct ModelCaptureRecord {
    std::uint32_t frame = 0;
    std::uint32_t model = 0;
    std::uint32_t replacement_model = 0;
    std::uint32_t routed_arena = 0;
    std::uint32_t transform = 0;
    std::uint32_t slot = 0xFFFFFFFFU;
    std::uint32_t part_list = 0;
    std::uint32_t first_part_a = 0;
    std::uint32_t first_part_b = 0;
    std::uint32_t first_part_c = 0;
    std::uint32_t commands = 0;
    std::uint32_t first_command_w0 = 0;
    std::uint32_t first_command_w1 = 0;
    std::uint32_t override_part = 0;
    std::uint32_t render_flags = 0;
    std::uint32_t part_transform = 0;
    std::uint32_t command_count = 0;
    std::uint8_t lod_mode = 0;
    std::uint8_t selected_lod = 0;
    std::uint8_t view = 0;
    std::uint8_t part_count = 0;
    std::array<int, 4> model_xz_bounds{};
    std::array<int, 6> original_vertex_bounds{};
    unsigned original_vertices_read = 0;
    unsigned original_lists_completed = 0;
    std::array<float, 16> matrix{};
};

class ModelCapture {
public:
    explicit ModelCapture(ModelCaptureConfig config);
    bool enabled() const { return output_.is_open(); }
    bool record(const ModelCaptureRecord& record);
    unsigned count() const;
    bool full() const;
    bool accepts_frame(std::uint32_t frame);
    bool accepts_slot(std::uint32_t slot) const;

private:
    ModelCaptureConfig config_;
    std::ofstream output_;
    mutable std::mutex mutex_;
    std::uint32_t first_frame_ = 0;
    unsigned count_ = 0;
    std::uint32_t last_sample_ = 0;
    unsigned sample_count_ = 0;
    bool started_ = false;
};

void observe_model_draw(const std::uint8_t* rdram, std::uint32_t model,
                        std::uint32_t object, std::uint32_t stack,
                        std::uint32_t render_flags, ModelCapture& capture, std::uint32_t frame,
                        std::uint32_t replacement_model = 0, std::uint32_t routed_arena = 0);

} // namespace btga
