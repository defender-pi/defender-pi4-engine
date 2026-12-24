#include "bounded_queue.hpp"
#include "profiler.hpp"

#include <cassert>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <thread>

using defender_profiler::BoundedQueue;
using defender_profiler::Profiler;
using defender_profiler::ProfilerConfig;

static const char* OUTPUT_PATH = "/tmp/defender_profiler_test.jsonl";
static const char* FAILURE_PATH = "/tmp/defender_profiler_failure_test.jsonl";

static void remove_test_files()
{
    std::remove(OUTPUT_PATH);
    std::remove(FAILURE_PATH);
}

static void test_bounded_queue()
{
    BoundedQueue<int> queue(2);
    assert(queue.capacity() == 2);
    assert(queue.try_push(1));
    assert(queue.try_push(2));
    assert(!queue.try_push(3));

    int value = 0;
    assert(queue.try_pop(value));
    assert(value == 1);
    assert(queue.try_push(3));
    assert(queue.try_pop(value));
    assert(value == 2);
    assert(queue.try_pop(value));
    assert(value == 3);
}

static ProfilerConfig make_config(bool enabled)
{
    ProfilerConfig config;
    config.enabled = enabled;
    config.sample_every = 1;
    config.queue_capacity = 4096;
    config.aggregation_window = 16;
    config.output_path = OUTPUT_PATH;
    config.failure_path = FAILURE_PATH;
    config.experiment_id = "test-experiment";
    config.session_id = "test-session";
    return config;
}

static void test_disabled_mode()
{
    remove_test_files();
    Profiler& profiler = Profiler::instance();
    profiler.start(make_config(false));
    profiler.record(Profiler::Stage::TOTAL_ENGINE_PROCESSING, 1.0);
    profiler.stop();

    assert(profiler.stats().accepted_count == 0);
    std::ifstream output(OUTPUT_PATH);
    assert(!output.good());
}

static void test_background_writer_and_metrics()
{
    remove_test_files();
    Profiler& profiler = Profiler::instance();
    profiler.start(make_config(true));
    for (int i = 0; i < 100; ++i)
        profiler.record(
            Profiler::Stage::TOTAL_ENGINE_PROCESSING,
            10.0 + (i % 10),
            static_cast<uint64_t>(i + 1));
    profiler.stop();

    const defender_profiler::ProfilerStats stats = profiler.stats();
    assert(stats.accepted_count == 100);
    assert(stats.persisted_count > 0);
    assert(stats.dropped_count == 0);

    std::ifstream output(OUTPUT_PATH);
    std::ostringstream contents;
    contents << output.rdbuf();
    const std::string text = contents.str();
    assert(text.find("\"experiment_id\":\"test-experiment\"") !=
           std::string::npos);
    assert(text.find("\"session_id\":\"test-session\"") !=
           std::string::npos);
    assert(text.find(
               "\"metric_name\":\"total_engine_processing_mean_latency_ms\"")
           != std::string::npos);
    assert(text.find(
               "\"metric_name\":\"total_engine_processing_p99_latency_ms\"")
           != std::string::npos);
    assert(text.find("\"metric_name\":\"inference_throughput\"") !=
           std::string::npos);
}

static void test_sampling()
{
    remove_test_files();
    ProfilerConfig config = make_config(true);
    config.sample_every = 10;
    Profiler& profiler = Profiler::instance();
    profiler.start(config);
    for (int i = 0; i < 100; ++i)
        profiler.record(Profiler::Stage::NMS, 1.0);
    profiler.stop();
    assert(profiler.stats().accepted_count == 10);
}

static void test_overhead()
{
    remove_test_files();
    Profiler& profiler = Profiler::instance();

    profiler.start(make_config(false));
    const std::chrono::steady_clock::time_point disabled_start =
        std::chrono::steady_clock::now();
    for (int i = 0; i < 100000; ++i)
        profiler.record(Profiler::Stage::NMS, 1.0);
    const double disabled_ms =
        std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - disabled_start)
            .count();
    profiler.stop();

    ProfilerConfig config = make_config(true);
    config.queue_capacity = 100000;
    config.aggregation_window = 4096;
    profiler.start(config);
    const std::chrono::steady_clock::time_point enabled_start =
        std::chrono::steady_clock::now();
    for (int i = 0; i < 100000; ++i)
        profiler.record(Profiler::Stage::NMS, 1.0);
    const double enabled_ms =
        std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - enabled_start)
            .count();
    profiler.stop();

    assert(disabled_ms >= 0);
    assert(enabled_ms >= 0);
    assert(enabled_ms < disabled_ms * 20 + 1000);
}

int main()
{
    test_bounded_queue();
    test_disabled_mode();
    test_background_writer_and_metrics();
    test_sampling();
    test_overhead();
    remove_test_files();
    std::cout << "C++ profiler tests passed\n";
    return 0;
}
