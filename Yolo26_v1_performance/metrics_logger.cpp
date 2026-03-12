#include "metrics_logger.h"
#include <fstream>
#include <cstdio>

// ================================================================
// CAPTURE MODEL ARCHITECTURE
// ================================================================
void MetricsLogger::capture_model(
        const std::vector<ncnn::Layer*>& layers,
        const std::vector<ncnn::Blob>& blobs)
{
    model.layers = layers.size();
    model.blobs  = blobs.size();

    for (auto l : layers)
    {
        std::string t = l->type;

        if (t == "Convolution") model.conv++;
        else if (t == "ConvolutionDepthWise") model.depthwise++;
        else if (t == "MatMul") model.matmul++;
        else if (t == "Concat") model.concat++;
        else if (t == "Reshape") model.reshape++;
    }
}

// ================================================================
// UPDATE RUNTIME METRICS
// ================================================================
void MetricsLogger::update(double inf_ms, int det_count)
{
    runtime.frames++;

    runtime.inf_total += inf_ms;

    if (inf_ms < runtime.inf_min)
        runtime.inf_min = inf_ms;

    if (inf_ms > runtime.inf_max)
        runtime.inf_max = inf_ms;

    runtime.detections += det_count;
}

// ================================================================
// SYSTEM METRICS
// ================================================================
SystemMetrics MetricsLogger::read_system()
{
    SystemMetrics s;

    // CPU temperature
    std::ifstream temp("/sys/class/thermal/thermal_zone0/temp");

    if (temp)
    {
        int t;
        temp >> t;
        s.temperature = t / 1000.0f;
    }

    // RAM usage
    struct sysinfo info;
    sysinfo(&info);

    long ram = info.totalram - info.freeram;

    s.ram_used_mb = ram / (1024.0 * 1024.0);

    return s;
}

// ================================================================
// WRITE JSON BENCHMARK FILE
// ================================================================
void MetricsLogger::write_json(const std::string& path)
{
    std::ofstream f(path);

    if (!f.is_open())
        return;

    double avg = runtime.inf_total / runtime.frames;

    f << "{\n";

    f << "\"frames\":" << runtime.frames << ",\n";
    f << "\"avg_inf_ms\":" << avg << ",\n";
    f << "\"min_inf_ms\":" << runtime.inf_min << ",\n";
    f << "\"max_inf_ms\":" << runtime.inf_max << ",\n";

    f << "\"model\":{\n";
    f << "\"layers\":" << model.layers << ",\n";
    f << "\"blobs\":" << model.blobs << ",\n";
    f << "\"conv_layers\":" << model.conv << ",\n";
    f << "\"depthwise_layers\":" << model.depthwise << ",\n";
    f << "\"matmul_layers\":" << model.matmul << ",\n";
    f << "\"concat_layers\":" << model.concat << ",\n";
    f << "\"reshape_layers\":" << model.reshape << "\n";
    f << "}\n";

    f << "}\n";

    f.close();
}