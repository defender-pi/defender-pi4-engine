#include "profiler.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <sys/stat.h>
#include <thread>
#include <vector>

namespace defender_profiler {

namespace {

std::size_t parse_size(const char* value, std::size_t fallback)
{
    if (value == NULL || value[0] == '\0')
        return fallback;
    char* end = NULL;
    const unsigned long parsed = std::strtoul(value, &end, 10);
    if (end == value || parsed == 0)
        return fallback;
    return static_cast<std::size_t>(parsed);
}

std::string env_or(const char* name, const std::string& fallback)
{
    const char* value = std::getenv(name);
    return value == NULL || value[0] == '\0' ? fallback : value;
}

std::string json_escape(const std::string& value)
{
    std::ostringstream escaped;
    for (std::size_t i = 0; i < value.size(); ++i)
    {
        const unsigned char c = static_cast<unsigned char>(value[i]);
        switch (c)
        {
        case '"': escaped << "\\\""; break;
        case '\\': escaped << "\\\\"; break;
        case '\b': escaped << "\\b"; break;
        case '\f': escaped << "\\f"; break;
        case '\n': escaped << "\\n"; break;
        case '\r': escaped << "\\r"; break;
        case '\t': escaped << "\\t"; break;
        default:
            if (c < 0x20)
                escaped << "\\u" << std::hex << std::setw(4)
                        << std::setfill('0') << static_cast<int>(c)
                        << std::dec << std::setfill(' ');
            else
                escaped << static_cast<char>(c);
        }
    }
    return escaped.str();
}

double wall_timestamp()
{
    return std::chrono::duration<double>(
               std::chrono::system_clock::now().time_since_epoch())
        .count();
}

std::string stage_name(Profiler::Stage stage)
{
    switch (stage)
    {
    case Profiler::Stage::INPUT_IMAGE_PREPARATION:
        return "input_image_preparation";
    case Profiler::Stage::IMAGE_RESIZE_AND_COLOR_CONVERSION:
        return "image_resize_and_color_conversion";
    case Profiler::Stage::NCNN_INPUT_TENSOR_PREPARATION:
        return "ncnn_input_tensor_preparation";
    case Profiler::Stage::NCNN_INFERENCE_AND_OUTPUT_EXTRACTION:
        return "ncnn_inference_and_output_extraction";
    case Profiler::Stage::BBOX_DECODING_AND_CONFIDENCE_FILTERING:
        return "bbox_decoding_and_confidence_filtering";
    case Profiler::Stage::NMS:
        return "nms";
    case Profiler::Stage::DETECTION_SERIALIZATION:
        return "detection_serialization";
    case Profiler::Stage::TOTAL_ENGINE_PROCESSING:
        return "total_engine_processing";
    default:
        return "unknown";
    }
}

void ensure_parent_directory(const std::string& path)
{
    const std::string::size_type slash = path.find_last_of("/\\");
    if (slash == std::string::npos)
        return;

    std::string directory = path.substr(0, slash);
    if (directory.empty())
        return;

    std::string current;
    for (std::size_t i = 0; i < directory.size(); ++i)
    {
        if (directory[i] == '/' || directory[i] == '\\')
        {
            if (!current.empty())
                mkdir(current.c_str(), 0755);
            current.push_back(directory[i]);
        }
        else
        {
            current.push_back(directory[i]);
        }
    }
    if (!current.empty())
        mkdir(current.c_str(), 0755);
}

struct AggregateStats {
    double mean;
    double median;
    double minimum;
    double maximum;
    double p90;
    double p95;
    double p99;
    double stddev;
};

double quantile(const std::vector<double>& values, double q)
{
    if (values.size() == 1)
        return values[0];
    const double position = (values.size() - 1) * q;
    const std::size_t lower = static_cast<std::size_t>(std::floor(position));
    const std::size_t upper = static_cast<std::size_t>(std::ceil(position));
    if (lower == upper)
        return values[lower];
    const double fraction = position - lower;
    return values[lower] + (values[upper] - values[lower]) * fraction;
}

AggregateStats aggregate(std::vector<double> values)
{
    std::sort(values.begin(), values.end());
    double sum = 0.0;
    double sum_squares = 0.0;
    for (std::size_t i = 0; i < values.size(); ++i)
    {
        sum += values[i];
        sum_squares += values[i] * values[i];
    }

    const double mean = sum / values.size();
    const double variance =
        std::max(0.0, sum_squares / values.size() - mean * mean);
    AggregateStats stats;
    stats.mean = mean;
    stats.median = quantile(values, 0.50);
    stats.minimum = values.front();
    stats.maximum = values.back();
    stats.p90 = quantile(values, 0.90);
    stats.p95 = quantile(values, 0.95);
    stats.p99 = quantile(values, 0.99);
    stats.stddev = std::sqrt(variance);
    return stats;
}

class StageAccumulator {
public:
    explicit StageAccumulator(std::size_t window)
        : window_(window), latest_frame_id_(0)
    {
        pending_.reserve(window_);
    }

    void add(double duration_ms, uint64_t frame_id)
    {
        pending_.push_back(duration_ms);
        if (frame_id != 0)
            latest_frame_id_ = frame_id;
    }

    bool ready() const
    {
        return pending_.size() >= window_;
    }

    bool flush(AggregateStats& stats, uint64_t& frame_id)
    {
        if (pending_.empty())
            return false;
        stats = aggregate(pending_);
        frame_id = latest_frame_id_;
        pending_.clear();
        latest_frame_id_ = 0;
        return true;
    }

private:
    std::size_t window_;
    std::vector<double> pending_;
    uint64_t latest_frame_id_;
};

std::string metric_json(
    const std::string& experiment_id,
    const std::string& session_id,
    uint64_t frame_id,
    const std::string& metric_name,
    double metric_value,
    const std::string& metric_unit,
    const std::string& metric_type)
{
    std::ostringstream json;
    json << "{\"experiment_id\":\"" << json_escape(experiment_id)
         << "\",\"session_id\":\"" << json_escape(session_id)
         << "\",\"frame_id\":";
    if (frame_id == 0)
        json << "null";
    else
        json << frame_id;
    json << ",\"timestamp\":" << std::setprecision(17) << wall_timestamp()
         << ",\"component\":\"cpp-engine\",\"metric_name\":\""
         << json_escape(metric_name)
         << "\",\"metric_value\":" << std::setprecision(17) << metric_value
         << ",\"metric_unit\":\"" << json_escape(metric_unit)
         << "\",\"measurement_source\":\"steady_clock\",\"metric_type\":\""
         << metric_type << "\"}";
    return json.str();
}

bool write_metric(
    std::ofstream& output,
    const std::string& experiment_id,
    const std::string& session_id,
    uint64_t frame_id,
    const std::string& metric_name,
    double metric_value,
    const std::string& metric_unit,
    const std::string& metric_type)
{
    if (!output.is_open())
        return false;
    output << metric_json(
                 experiment_id,
                 session_id,
                 frame_id,
                 metric_name,
                 metric_value,
                 metric_unit,
                 metric_type)
           << "\n";
    return output.good();
}

bool write_aggregate(
    std::ofstream& output,
    const std::string& experiment_id,
    const std::string& session_id,
    Profiler::Stage stage,
    const AggregateStats& stats,
    uint64_t frame_id)
{
    const std::string prefix = stage_name(stage);
    bool success = true;
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_mean_latency_ms", stats.mean,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_median_latency_ms", stats.median,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_minimum_latency_ms", stats.minimum,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_maximum_latency_ms", stats.maximum,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_p90_latency_ms", stats.p90,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_p95_latency_ms", stats.p95,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_p99_latency_ms", stats.p99,
                            "milliseconds", "timing");
    success &= write_metric(output, experiment_id, session_id, frame_id,
                            prefix + "_stddev_latency_ms", stats.stddev,
                            "milliseconds", "timing");

    if (stage == Profiler::Stage::TOTAL_ENGINE_PROCESSING && stats.mean > 0)
        success &= write_metric(output, experiment_id, session_id, frame_id,
                                "inference_throughput", 1000.0 / stats.mean,
                                "frames_per_second", "gauge");
    return success;
}

} // namespace

ProfilerConfig ProfilerConfig::from_env()
{
    ProfilerConfig config;
    config.sample_every =
        parse_size(std::getenv("DEFENDER_PROFILER_SAMPLE_EVERY"), 1);
    config.queue_capacity =
        parse_size(std::getenv("DEFENDER_PROFILER_QUEUE_CAPACITY"), 4096);
    config.aggregation_window =
        parse_size(std::getenv("DEFENDER_PROFILER_AGGREGATION_WINDOW"), 256);
    config.output_path =
        env_or("DEFENDER_PROFILER_OUTPUT_PATH", config.output_path);
    config.failure_path =
        env_or("DEFENDER_PROFILER_FAILURE_PATH", config.failure_path);
    config.experiment_id =
        env_or("DEFENDER_PROFILER_EXPERIMENT_ID", config.experiment_id);
    config.session_id =
        env_or("DEFENDER_PROFILER_SESSION_ID", config.session_id);
    if (config.session_id.empty())
    {
        std::ostringstream session;
        session << "cpp-" << static_cast<uint64_t>(
            std::chrono::system_clock::now().time_since_epoch().count());
        config.session_id = session.str();
    }
    return config;
}

Profiler::Profiler()
    : enabled_(false),
      stop_requested_(false),
      sample_counter_(0),
      current_frame_id_(0),
      accepted_count_(0),
      dropped_count_(0),
      persisted_count_(0),
      writer_failure_count_(0),
      sample_every_(1),
      queue_capacity_(0),
      aggregation_window_(1)
{
}

Profiler::~Profiler()
{
    stop();
}

Profiler& Profiler::instance()
{
    static Profiler profiler;
    return profiler;
}

void Profiler::start(const ProfilerConfig& config)
{
    if (!config.enabled || worker_thread_)
        return;

    sample_every_ = config.sample_every > 0 ? config.sample_every : 1;
    queue_capacity_ = config.queue_capacity > 0 ? config.queue_capacity : 1;
    aggregation_window_ =
        config.aggregation_window > 0 ? config.aggregation_window : 1;
    output_path_ = config.output_path;
    failure_path_ = config.failure_path;
    experiment_id_ = config.experiment_id;
    session_id_ = config.session_id;
    if (session_id_.empty())
        session_id_ = "cpp-session";

    sample_counter_.store(0);
    current_frame_id_.store(0);
    accepted_count_.store(0);
    dropped_count_.store(0);
    persisted_count_.store(0);
    writer_failure_count_.store(0);
    stop_requested_.store(false);
    queue_.reset(new BoundedQueue<StageSample>(queue_capacity_));
    enabled_.store(true);
    worker_thread_.reset(new std::thread(&Profiler::worker_loop, this));
}

void Profiler::stop()
{
    if (!enabled_.load())
        return;
    stop_requested_.store(true);
    if (worker_thread_)
    {
        worker_thread_->join();
        worker_thread_.reset();
    }
    enabled_.store(false);
    queue_.reset();
}

bool Profiler::enabled() const
{
    return enabled_.load();
}

void Profiler::set_frame_id(uint64_t frame_id)
{
    current_frame_id_.store(frame_id);
}

void Profiler::record(Stage stage, double duration_ms, uint64_t frame_id)
{
    if (!enabled_.load())
        return;
    if (sample_every_ > 1
        && sample_counter_.fetch_add(1) % sample_every_ != 0)
        return;

    StageSample sample;
    sample.stage = stage;
    sample.duration_ms = duration_ms;
    sample.frame_id =
        frame_id == 0 ? current_frame_id_.load() : frame_id;

    if (!queue_->try_push(sample))
    {
        dropped_count_.fetch_add(1);
        return;
    }
    accepted_count_.fetch_add(1);
}

ProfilerStats Profiler::stats() const
{
    ProfilerStats result;
    result.enabled = enabled_.load();
    result.queue_capacity = queue_capacity_;
    result.queue_size = queue_ ? queue_->size() : 0;
    result.accepted_count = accepted_count_.load();
    result.dropped_count = dropped_count_.load();
    result.persisted_count = persisted_count_.load();
    result.writer_failure_count = writer_failure_count_.load();
    return result;
}

void Profiler::worker_loop()
{
    ensure_parent_directory(output_path_);
    ensure_parent_directory(failure_path_);

    std::ofstream output(output_path_.c_str(), std::ios::app);
    std::ofstream failure(failure_path_.c_str(), std::ios::app);
    if (!output.is_open())
    {
        writer_failure_count_.fetch_add(1);
        std::cerr << "DEFENDER C++ profiler output open failed\n";
    }
    if (!failure.is_open())
    {
        writer_failure_count_.fetch_add(1);
        std::cerr << "DEFENDER C++ profiler failure log open failed\n";
    }

    std::vector<StageAccumulator> accumulators;
    for (std::size_t i = 0;
         i < static_cast<std::size_t>(Stage::STAGE_COUNT);
         ++i)
        accumulators.push_back(StageAccumulator(aggregation_window_));

    while (!stop_requested_.load() || !queue_->empty())
    {
        bool consumed = false;
        StageSample sample;
        while (queue_->try_pop(sample))
        {
            consumed = true;
            const std::size_t index =
                static_cast<std::size_t>(sample.stage);
            accumulators[index].add(sample.duration_ms, sample.frame_id);
            if (accumulators[index].ready())
            {
                AggregateStats aggregate_stats;
                uint64_t frame_id = 0;
                if (accumulators[index].flush(aggregate_stats, frame_id))
                {
                    if (!write_aggregate(
                        output,
                        experiment_id_,
                        session_id_,
                        sample.stage,
                        aggregate_stats,
                        frame_id))
                    {
                        writer_failure_count_.fetch_add(1);
                    }
                    else
                    {
                        persisted_count_.fetch_add(
                            sample.stage
                                == Profiler::Stage::TOTAL_ENGINE_PROCESSING
                                ? 10
                                : 8);
                    }
                }
            }
        }
        if (!consumed)
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }

    for (std::size_t i = 0;
         i < static_cast<std::size_t>(Stage::STAGE_COUNT);
         ++i)
    {
        AggregateStats aggregate_stats;
        uint64_t frame_id = 0;
        if (accumulators[i].flush(aggregate_stats, frame_id))
        {
            if (!write_aggregate(
                output,
                experiment_id_,
                session_id_,
                static_cast<Stage>(i),
                aggregate_stats,
                frame_id))
            {
                writer_failure_count_.fetch_add(1);
            }
            else
            {
                persisted_count_.fetch_add(
                    static_cast<Stage>(i)
                            == Profiler::Stage::TOTAL_ENGINE_PROCESSING
                        ? 10
                        : 8);
            }
        }
    }

    output.flush();
    output.close();

    const uint64_t dropped = dropped_count_.load();
    const uint64_t failures = writer_failure_count_.load();
    if ((dropped > 0 || failures > 0) && failure.is_open())
    {
        failure << "{\"timestamp\":" << std::setprecision(17)
                << wall_timestamp()
                << ",\"failure_type\":\"cpp_profiler_failure\","
                << "\"dropped_count\":" << dropped
                << ",\"writer_failure_count\":" << failures << "}\n";
        failure.flush();
    }
    failure.close();
}

Profiler::TimingScope::TimingScope(
    Profiler& profiler,
    Stage stage,
    uint64_t frame_id)
    : start_(std::chrono::steady_clock::now()),
      profiler_(&profiler),
      stage_(stage),
      frame_id_(frame_id),
      active_(true)
{
}

Profiler::TimingScope::~TimingScope()
{
    stop();
}

void Profiler::TimingScope::stop()
{
    if (!active_)
        return;
    const std::chrono::steady_clock::time_point end =
        std::chrono::steady_clock::now();
    const double duration_ms =
        std::chrono::duration<double, std::milli>(end - start_).count();
    profiler_->record(stage_, duration_ms, frame_id_);
    active_ = false;
}

} // namespace defender_profiler
