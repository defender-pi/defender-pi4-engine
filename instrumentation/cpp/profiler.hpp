#ifndef DEFENDER_CPP_PROFILER_HPP
#define DEFENDER_CPP_PROFILER_HPP

#include "bounded_queue.hpp"

#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <thread>

namespace defender_profiler {

struct ProfilerConfig {
    bool enabled;
    std::size_t sample_every;
    std::size_t queue_capacity;
    std::size_t aggregation_window;
    std::string output_path;
    std::string failure_path;
    std::string experiment_id;
    std::string session_id;

    ProfilerConfig()
        : enabled(false),
          sample_every(1),
          queue_capacity(4096),
          aggregation_window(256),
          output_path("instrumentation_output/cpp_telemetry.jsonl"),
          failure_path("instrumentation_output/cpp_profiler_failures.jsonl"),
          experiment_id("defender"),
          session_id()
    {
    }

    static ProfilerConfig from_env();
};

struct ProfilerStats {
    bool enabled;
    std::size_t queue_capacity;
    std::size_t queue_size;
    uint64_t accepted_count;
    uint64_t dropped_count;
    uint64_t persisted_count;
    uint64_t writer_failure_count;
};

class Profiler {
public:
    enum class Stage {
        INPUT_IMAGE_PREPARATION,
        IMAGE_RESIZE_AND_COLOR_CONVERSION,
        NCNN_INPUT_TENSOR_PREPARATION,
        NCNN_INFERENCE_AND_OUTPUT_EXTRACTION,
        BBOX_DECODING_AND_CONFIDENCE_FILTERING,
        NMS,
        DETECTION_SERIALIZATION,
        TOTAL_ENGINE_PROCESSING,
        STAGE_COUNT
    };

    class TimingScope {
    public:
        TimingScope(Profiler& profiler, Stage stage, uint64_t frame_id = 0);
        ~TimingScope();
        void stop();

    private:
        TimingScope(const TimingScope&);
        TimingScope& operator=(const TimingScope&);

        std::chrono::steady_clock::time_point start_;
        Profiler* profiler_;
        Stage stage_;
        uint64_t frame_id_;
        bool active_;
    };

    static Profiler& instance();

    void start(const ProfilerConfig& config);
    void stop();
    bool enabled() const;
    void set_frame_id(uint64_t frame_id);
    void record(Stage stage, double duration_ms, uint64_t frame_id = 0);
    ProfilerStats stats() const;

private:
    struct StageSample {
        Stage stage;
        double duration_ms;
        uint64_t frame_id;
    };

    Profiler();
    ~Profiler();
    Profiler(const Profiler&);
    Profiler& operator=(const Profiler&);

    void worker_loop();

    std::atomic<bool> enabled_;
    std::atomic<bool> stop_requested_;
    std::atomic<uint64_t> sample_counter_;
    std::atomic<uint64_t> current_frame_id_;
    std::atomic<uint64_t> accepted_count_;
    std::atomic<uint64_t> dropped_count_;
    std::atomic<uint64_t> persisted_count_;
    std::atomic<uint64_t> writer_failure_count_;

    std::size_t sample_every_;
    std::size_t queue_capacity_;
    std::size_t aggregation_window_;
    std::string output_path_;
    std::string failure_path_;
    std::string experiment_id_;
    std::string session_id_;

    std::unique_ptr<BoundedQueue<StageSample> > queue_;
    std::unique_ptr<std::thread> worker_thread_;
};

} // namespace defender_profiler

#endif // DEFENDER_CPP_PROFILER_HPP
