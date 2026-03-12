#pragma once

#include <vector>
#include <string>
#include <sys/sysinfo.h>
#include <net.h>

// ================================================================
// MODEL ARCHITECTURE METRICS
// ================================================================
struct ModelMetrics
{
    int layers = 0;
    int blobs = 0;

    int conv = 0;
    int depthwise = 0;
    int matmul = 0;
    int concat = 0;
    int reshape = 0;
};

// ================================================================
// RUNTIME METRICS
// ================================================================
struct RuntimeMetrics
{
    uint64_t frames = 0;

    double inf_total = 0;
    double inf_min = 1e9;
    double inf_max = 0;

    uint64_t detections = 0;
};

// ================================================================
// SYSTEM METRICS
// ================================================================
struct SystemMetrics
{
    float temperature = 0;
    float ram_used_mb = 0;
};

// ================================================================
// METRICS LOGGER
// ================================================================
class MetricsLogger
{
public:

    ModelMetrics model;
    RuntimeMetrics runtime;

    void capture_model(
        const std::vector<ncnn::Layer*>& layers,
        const std::vector<ncnn::Blob>& blobs
    );

    void update(double inf_ms, int det_count);

    SystemMetrics read_system();

    void write_json(const std::string& path);
};