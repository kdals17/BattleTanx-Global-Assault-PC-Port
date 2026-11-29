#include "btga/model_capture.hpp"

#include <cstdlib>
#include <bit>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <string>
#include <stdexcept>
#include <vector>

namespace {
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error{message};
}

void set_capture_environment(const char* name, const char* value) {
#if defined(_WIN32)
    _putenv_s(name, value);
#else
    setenv(name, value, 1);
#endif
}

void put_word(std::vector<std::uint8_t>& memory, std::uint32_t address,
              std::uint32_t value) {
    std::memcpy(memory.data() + (address & 0x007FFFFFU), &value, sizeof(value));
}

void put_byte(std::vector<std::uint8_t>& memory, std::uint32_t address,
              std::uint8_t value) {
    memory[(address & 0x007FFFFFU) ^ 3U] = value;
}
} // namespace

int main() {
    set_capture_environment("BTGA_MODEL_CAPTURE_PATH", "model-capture-test.jsonl");
    set_capture_environment("BTGA_MODEL_CAPTURE_MAX_RECORDS", "9999");
    set_capture_environment("BTGA_MODEL_CAPTURE_FRAMES", "2");
    set_capture_environment("BTGA_MODEL_CAPTURE_SLOTS", "1,15,999,bad");
    const auto environment = btga::ModelCaptureConfig::from_environment();
    require(environment.max_records == 256, "record limit was not clamped");
    require(environment.max_frames == 2, "frame limit was not parsed");
    require(environment.path == "model-capture-test.jsonl", "capture path was not parsed");
    require(environment.slot_count == 2, "slot filter was not parsed");

    const auto path = std::filesystem::temp_directory_path() / "btga-model-capture-test.jsonl";
    {
        auto config = environment;
        config.path = path;
        config.max_records = 2;
        config.interval = 1;
        btga::ModelCapture capture{config};
        require(capture.enabled(), "capture file was not opened");
        require(capture.accepts_slot(1) && !capture.accepts_slot(2), "slot filter failed");
        btga::ModelCaptureRecord record;
        record.frame = 100;
        record.model = 0x80300000U;
        record.slot = 1;
        record.matrix[0] = 1.0F;
        require(capture.record(record), "first record rejected");
        record.frame = 101;
        require(capture.record(record), "second record rejected");
        require(capture.full(), "record limit was not reached");
        record.frame = 102;
        require(!capture.accepts_frame(record.frame), "expired frame was accepted");
        require(!capture.record(record), "record limit was ignored");
        require(capture.count() == 2, "record count is incorrect");
    }
    std::ifstream input{path};
    std::string line;
    unsigned lines = 0;
    while (std::getline(input, line)) {
        if (lines == 0) require(line.find("\"type\":\"header\"") != std::string::npos,
                                "header is missing");
        else require(line.find("\"slot\":1") != std::string::npos, "slot is missing");
        ++lines;
    }
    require(lines == 3, "output record count is incorrect");
    std::filesystem::remove(path);

    const auto other_path = std::filesystem::temp_directory_path() / "btga-model-capture-invalid.jsonl";
    {
        btga::ModelCapture capture{{other_path, 1, 1}};
        btga::ModelCaptureRecord bad;
        bad.matrix[0] = std::numeric_limits<float>::quiet_NaN();
        require(!capture.record(bad), "nonfinite matrix was accepted");
        require(capture.count() == 0, "invalid record was counted");
    }
    std::filesystem::remove(other_path);

    const auto sampled_path = std::filesystem::temp_directory_path() / "btga-model-capture-sampled.jsonl";
    {
        btga::ModelCaptureConfig config{sampled_path, 10, 8};
        config.interval = 3;
        config.per_frame = 1;
        config.delay = 2;
        btga::ModelCapture capture{config};
        btga::ModelCaptureRecord draw;
        draw.frame = 20;
        require(!capture.record(draw), "capture ignored initial delay");
        draw.frame = 22;
        require(capture.record(draw), "first sampled frame missing");
        require(!capture.record(draw), "per-frame cap ignored");
        draw.frame = 23;
        require(!capture.record(draw), "unsampled frame was recorded");
        draw.frame = 25;
        require(capture.record(draw), "second sampled frame missing");
        draw.frame = 31;
        require(!capture.record(draw), "capture exceeded time window");
        require(capture.count() == 2, "wrong sampled draw count");
    }
    std::filesystem::remove(sampled_path);

    const auto decoded_path = std::filesystem::temp_directory_path() / "btga-model-capture-decode.jsonl";
    {
        std::vector<std::uint8_t> memory(8U * 1024U * 1024U);
        constexpr std::uint32_t model = 0x80300000U;
        constexpr std::uint32_t lods = 0x80300100U;
        constexpr std::uint32_t object = 0x80300200U;
        constexpr std::uint32_t stack = 0x80300300U;
        constexpr std::uint32_t parts = 0x80300400U;
        put_word(memory, 0x8021945CU, 200);
        put_byte(memory, 0x802194A5U, 1);
        put_word(memory, model, lods);
        put_byte(memory, model + 12, 2);
        put_word(memory, 0x803A53A4U, model);
        put_word(memory, lods + 8, parts);
        put_byte(memory, lods + 12, 1);
        put_word(memory, parts, 0x80301000U);
        put_word(memory, parts + 4, 0x80302000U);
        put_word(memory, parts + 8, 0x80303000U);
        put_word(memory, 0x80303000U, 0x01002004U);
        put_word(memory, 0x80303004U, 0x80303100U);
        put_word(memory, 0x80303008U, 0xDF000000U);
        put_word(memory, 0x80303100U, 0xFFDF0000U);
        put_word(memory, 0x80303104U, 0xFFB70000U);
        put_word(memory, 0x80303110U, 0x0021001EU);
        put_word(memory, 0x80303114U, 0x00470000U);
        put_word(memory, object + 0x30, std::bit_cast<std::uint32_t>(100.0F));
        put_word(memory, 0x802194B0U, std::bit_cast<std::uint32_t>(500.0F));
        put_word(memory, stack + 0x14, 1);
        btga::ModelCapture capture{{decoded_path, 2, 2}};
        btga::observe_model_draw(memory.data(), model, object, stack, 7, capture, 200);
        require(capture.count() == 1, "synthetic draw was not decoded");
        btga::observe_model_draw(memory.data(), 0x807FFFFFU, object, stack, 7, capture, 200);
        require(capture.count() == 1, "invalid model pointer was accepted");
    }
    std::ifstream decoded{decoded_path};
    std::getline(decoded, line);
    std::getline(decoded, line);
    require(line.find("\"slot\":1") != std::string::npos, "decoded slot is incorrect");
    require(line.find("\"selected_lod\":1") != std::string::npos, "decoded LOD is incorrect");
    require(line.find("\"part_count\":1") != std::string::npos, "decoded part count is incorrect");
    require(line.find("\"original_lists_completed\":1") != std::string::npos,
            "original geometry list failed to terminate");
    require(line.find("\"original_vertex_bounds\":[-33,0,-73,33,30,71]") != std::string::npos,
            "original geometry bounds are incorrect");
    std::filesystem::remove(decoded_path);
}
