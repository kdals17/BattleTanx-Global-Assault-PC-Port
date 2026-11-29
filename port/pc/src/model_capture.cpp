#include "btga/model_capture.hpp"

#include <algorithm>
#include <bit>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string_view>

namespace {
constexpr std::size_t rdram_size = 8U * 1024U * 1024U;

bool guest_range(std::uint32_t address, std::size_t size) {
    const std::uint32_t segment = address & 0xFF800000U;
    const std::size_t offset = address & 0x007FFFFFU;
    return (segment == 0x80000000U || segment == 0xA0000000U) &&
           size <= rdram_size && offset <= rdram_size - size;
}

std::uint32_t guest_word(const std::uint8_t* rdram, std::uint32_t address) {
    std::uint32_t result = 0;
    std::memcpy(&result, rdram + (address & 0x007FFFFFU), sizeof(result));
    return result;
}

std::uint8_t guest_byte(const std::uint8_t* rdram, std::uint32_t address) {
    return rdram[(address & 0x007FFFFFU) ^ 3U];
}

float guest_float(const std::uint8_t* rdram, std::uint32_t address) {
    return std::bit_cast<float>(guest_word(rdram, address));
}

std::uint32_t direct_dma_address(std::uint32_t address) {
    const auto segment = address & 0xFF000000U;
    if (segment != 0 && segment != 0x80000000U) return 0;
    const auto physical = address & 0x00FFFFF8U;
    return physical < rdram_size ? 0x80000000U | physical : 0;
}

std::int16_t signed_half(std::uint32_t word) {
    return std::bit_cast<std::int16_t>(std::uint16_t(word));
}

void sample_original_geometry(const std::uint8_t* rdram, btga::ModelCaptureRecord& record) {
    for (unsigned part = 0; part < std::min<unsigned>(32, record.part_count); ++part) {
        const auto ref = record.part_list + part * 12;
        if (!guest_range(ref, 12)) break;
        const auto geometry = direct_dma_address(guest_word(rdram, ref + 8));
        if (!geometry) continue;
        for (unsigned index = 0; index < 64; ++index) {
            const auto command = geometry + index * 8;
            if (!guest_range(command, 8)) break;
            const auto w0 = guest_word(rdram, command);
            if ((w0 >> 24) == 0xDF) {
                ++record.original_lists_completed;
                break;
            }
            if ((w0 >> 24) == 0xDE) break; // No recursive or segmented list reads.
            if ((w0 >> 24) != 0x01) continue;
            const auto count = (w0 >> 12) & 0xFFU;
            const auto vertices = direct_dma_address(guest_word(rdram, command + 4));
            if (!count || count > 32 || !guest_range(vertices, count * 16)) continue;
            for (unsigned v = 0; v < count; ++v) {
                const auto xy = guest_word(rdram, vertices + v * 16);
                const auto zf = guest_word(rdram, vertices + v * 16 + 4);
                const std::array<int, 3> xyz{signed_half(xy >> 16), signed_half(xy), signed_half(zf >> 16)};
                for (unsigned axis = 0; axis < 3; ++axis) {
                    auto& low = record.original_vertex_bounds[axis];
                    auto& high = record.original_vertex_bounds[axis + 3];
                    low = record.original_vertices_read ? std::min(low, xyz[axis]) : xyz[axis];
                    high = record.original_vertices_read ? std::max(high, xyz[axis]) : xyz[axis];
                }
                ++record.original_vertices_read;
            }
        }
    }
}

unsigned selected_model_lod(float x, float y, float view_x, float view_y,
                            std::uint8_t mode) {
    const float dx = view_x - x;
    const float dy = view_y - y;
    const float distance_squared = dx * dx + dy * dy;
    if (mode == 2) return distance_squared > 90000.0F ? 1U : 0U;
    if (mode == 3) return distance_squared > 2890000.0F ? 2U :
                          distance_squared > 1000000.0F ? 1U : 0U;
    return 0U;
}

unsigned bounded_environment_number(const char* name, unsigned fallback, unsigned limit, bool allow_zero = false) {
    const char* value = std::getenv(name);
    if (!value) return fallback;
    unsigned parsed = 0;
    const std::string_view text{value};
    const auto result = std::from_chars(text.data(), text.data() + text.size(), parsed);
    if (result.ec != std::errc{} || result.ptr != text.data() + text.size() || (!allow_zero && parsed == 0)) {
        return fallback;
    }
    return std::min(parsed, limit);
}
} // namespace

btga::ModelCaptureConfig btga::ModelCaptureConfig::from_environment() {
    ModelCaptureConfig config;
    if (const char* path = std::getenv("BTGA_MODEL_CAPTURE_PATH")) config.path = path;
    if (const char* mode = std::getenv("BTGA_HULL_COMPARISON")) {
        const std::string_view value{mode};
        if (value == "original" || value == "descriptor" || value == "relocated" ||
            value == "inherited" || value == "neutral" || value == "box" || value == "vehicle") config.mode = mode;
    }
    config.max_records = bounded_environment_number("BTGA_MODEL_CAPTURE_MAX_RECORDS", 128, 256);
    config.max_frames = bounded_environment_number("BTGA_MODEL_CAPTURE_FRAMES", 1200, 1800);
    config.interval = bounded_environment_number("BTGA_MODEL_CAPTURE_INTERVAL", 30, 1800);
    config.per_frame = bounded_environment_number("BTGA_MODEL_CAPTURE_PER_FRAME", 8, 32);
    config.delay = bounded_environment_number("BTGA_MODEL_CAPTURE_DELAY", 0, 7200, true);
    if (const char* value = std::getenv("BTGA_MODEL_CAPTURE_SLOTS")) {
        std::string_view remaining{value};
        while (!remaining.empty() && config.slot_count < config.slots.size()) {
            const auto comma = remaining.find(',');
            const auto token = remaining.substr(0, comma);
            unsigned slot = 0;
            const auto parsed = std::from_chars(token.data(), token.data() + token.size(), slot);
            if (parsed.ec == std::errc{} && parsed.ptr == token.data() + token.size() &&
                slot < 263) config.slots[config.slot_count++] = slot;
            if (comma == std::string_view::npos) break;
            remaining.remove_prefix(comma + 1);
        }
    }
    return config;
}

btga::ModelCapture::ModelCapture(ModelCaptureConfig config) : config_(std::move(config)) {
    config_.max_records = std::clamp(config_.max_records, 1U, 256U);
    config_.max_frames = std::clamp(config_.max_frames, 1U, 1800U);
    config_.interval = std::clamp(config_.interval, 1U, 1800U);
    config_.per_frame = std::clamp(config_.per_frame, 1U, 32U);
    if (config_.path.empty()) return;
    output_.open(config_.path, std::ios::out | std::ios::trunc);
    if (!output_) {
        std::cerr << "BTGA model capture could not open " << config_.path << '\n';
        return;
    }
    output_ << "{\"type\":\"header\",\"version\":1,\"max_records\":"
            << config_.max_records << ",\"max_frames\":" << config_.max_frames
            << ",\"frame_source\":\"graphics_pool_reset\",\"interval\":" << config_.interval
            << ",\"per_frame\":" << config_.per_frame << ",\"delay\":" << config_.delay
            << ",\"commands_scope\":\"prefix_only\"";
    if (!config_.mode.empty()) output_ << ",\"mode\":\"" << config_.mode << '"';
    output_ << "}\n";
    output_.flush();
}

unsigned btga::ModelCapture::count() const {
    const std::lock_guard lock(mutex_);
    return count_;
}

bool btga::ModelCapture::full() const {
    const std::lock_guard lock(mutex_);
    return count_ >= config_.max_records;
}

bool btga::ModelCapture::accepts_frame(std::uint32_t frame) {
    const std::lock_guard lock(mutex_);
    if (!started_) {
        first_frame_ = frame;
        started_ = true;
    }
    const auto elapsed = frame - first_frame_;
    return count_ < config_.max_records && elapsed >= config_.delay &&
           elapsed - config_.delay < config_.max_frames &&
           (elapsed - config_.delay) % config_.interval == 0 &&
           (last_sample_ != frame || sample_count_ < config_.per_frame);
}

bool btga::ModelCapture::accepts_slot(std::uint32_t slot) const {
    if (config_.slot_count == 0) return true;
    return std::find(config_.slots.begin(), config_.slots.begin() + config_.slot_count,
                     slot) != config_.slots.begin() + config_.slot_count;
}

bool btga::ModelCapture::record(const ModelCaptureRecord& record) {
    if (!enabled()) return false;
    if (!std::all_of(record.matrix.begin(), record.matrix.end(),
                     [](float value) { return std::isfinite(value); })) return false;
    const std::lock_guard lock(mutex_);
    if (!started_) {
        first_frame_ = record.frame;
        started_ = true;
    }
    const auto elapsed = record.frame - first_frame_;
    if (count_ >= config_.max_records || elapsed < config_.delay ||
        elapsed - config_.delay >= config_.max_frames ||
        (elapsed - config_.delay) % config_.interval != 0) return false;
    if (last_sample_ != record.frame) {
        last_sample_ = record.frame;
        sample_count_ = 0;
    }
    if (sample_count_ >= config_.per_frame) return false;
    ++sample_count_;
    output_ << "{\"type\":\"draw\",\"frame\":" << record.frame
            << ",\"model\":" << record.model << ",\"slot\":" << record.slot
            << ",\"replacement_model\":" << record.replacement_model
            << ",\"routed_arena\":" << record.routed_arena
            << ",\"transform\":" << record.transform
            << ",\"lod_mode\":" << static_cast<unsigned>(record.lod_mode)
            << ",\"selected_lod\":" << static_cast<unsigned>(record.selected_lod)
            << ",\"view\":" << static_cast<unsigned>(record.view)
            << ",\"part_count\":" << static_cast<unsigned>(record.part_count)
            << ",\"part_list\":" << record.part_list
            << ",\"first_part_a\":" << record.first_part_a
            << ",\"first_part_b\":" << record.first_part_b
            << ",\"first_part_c\":" << record.first_part_c
            << ",\"commands\":" << record.commands
            << ",\"first_command_w0\":" << record.first_command_w0
            << ",\"first_command_w1\":" << record.first_command_w1
            << ",\"command_count\":" << record.command_count
            << ",\"override_part\":" << record.override_part
            << ",\"render_flags\":" << record.render_flags
            << ",\"part_transform\":" << record.part_transform << ",\"model_xz_bounds\":["
            << record.model_xz_bounds[0] << ',' << record.model_xz_bounds[1] << ','
            << record.model_xz_bounds[2] << ',' << record.model_xz_bounds[3]
            << "],\"original_vertices_read\":" << record.original_vertices_read
            << ",\"original_lists_completed\":" << record.original_lists_completed
            << ",\"original_vertex_bounds\":[";
    for (std::size_t index = 0; index < record.original_vertex_bounds.size(); ++index) {
        if (index) output_ << ',';
        output_ << record.original_vertex_bounds[index];
    }
    output_ << "],\"matrix\":[";
    for (std::size_t index = 0; index < record.matrix.size(); ++index) {
        if (index) output_ << ',';
        output_ << record.matrix[index];
    }
    output_ << "]}\n";
    output_.flush();
    ++count_;
    return true;
}

void btga::observe_model_draw(const std::uint8_t* rdram, std::uint32_t model,
                              std::uint32_t object, std::uint32_t stack,
                              std::uint32_t render_flags, ModelCapture& capture, std::uint32_t frame,
                              std::uint32_t replacement_model, std::uint32_t routed_arena) {
    if (!capture.enabled() || !rdram) return;
    if (!guest_range(model, 16) || !guest_range(object, 64) || !guest_range(stack, 0x28)) return;
    const std::uint32_t lods = guest_word(rdram, model);
    if (!guest_range(lods, 8)) return;
    std::uint32_t slot = 0xFFFFFFFFU;
    for (unsigned candidate = 0; candidate < 263; ++candidate) {
        if (guest_word(rdram, 0x803A53A0U + candidate * 4U) == model) {
            slot = candidate;
            break;
        }
    }
    if (!capture.accepts_slot(slot) || !capture.accepts_frame(frame)) return;
    const std::uint8_t lod_mode = guest_byte(rdram, model + 12);
    const std::uint32_t mask = guest_word(rdram, stack + 0x14);
    const std::uint8_t player_count = std::min(guest_byte(rdram, 0x802194A5U),
                                                static_cast<std::uint8_t>(4));
    const float x = guest_float(rdram, object + 0x30);
    const float y = guest_float(rdram, object + 0x38);
    for (unsigned view = 0; view < player_count; ++view) {
        if ((mask & (1U << view)) == 0) continue;
        const std::uint32_t view_address = 0x802194B0U + view * 0x28U;
        const unsigned lod = selected_model_lod(
            x, y, guest_float(rdram, view_address),
            guest_float(rdram, view_address + 4), lod_mode);
        if (!guest_range(lods + lod * 8U, 8)) continue;
        const std::uint32_t part_list = guest_word(rdram, lods + lod * 8U);
        const std::uint8_t part_count = guest_byte(rdram, lods + lod * 8U + 4);
        ModelCaptureRecord record;
        record.frame = frame;
        record.model = model;
        record.replacement_model = replacement_model;
        record.routed_arena = routed_arena;
        const auto low = guest_word(rdram, model + 4);
        const auto high = guest_word(rdram, model + 8);
        record.model_xz_bounds = {signed_half(low >> 16), signed_half(low),
                                  signed_half(high >> 16), signed_half(high)};
        record.slot = slot;
        record.transform = object;
        record.part_list = part_list;
        record.lod_mode = lod_mode;
        record.selected_lod = static_cast<std::uint8_t>(lod);
        record.view = static_cast<std::uint8_t>(view);
        record.part_count = part_count;
        record.commands = guest_word(rdram, stack + 0x18);
        record.command_count = guest_word(rdram, stack + 0x1C);
        if (record.command_count && guest_range(record.commands, 8)) {
            record.first_command_w0 = guest_word(rdram, record.commands);
            record.first_command_w1 = guest_word(rdram, record.commands + 4);
        }
        record.override_part = guest_word(rdram, stack + 0x20);
        record.render_flags = render_flags;
        record.part_transform = guest_word(rdram, stack + 0x24);
        if (part_count && guest_range(part_list, 12)) {
            record.first_part_a = guest_word(rdram, part_list);
            record.first_part_b = guest_word(rdram, part_list + 4);
            record.first_part_c = guest_word(rdram, part_list + 8);
            if (slot < 4) sample_original_geometry(rdram, record);
        }
        for (unsigned index = 0; index < record.matrix.size(); ++index) {
            record.matrix[index] = guest_float(rdram, object + index * 4);
        }
        capture.record(record);
    }
}
