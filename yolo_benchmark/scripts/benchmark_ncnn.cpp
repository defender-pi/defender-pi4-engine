// /**
//  * benchmark_ncnn.cpp  -  YOLO NCNN inference server.
//  *
//  * Fix: auto-detects input/output blob names from the .param file
//  * so it works regardless of how the model was exported (in0/out0 or images/output0).
//  *
//  * Protocol: identical to defender live-cam.py
//  *   Client → server : 4-byte LE uint32 (JPEG size) + JPEG bytes
//  *   Server → client : 4-byte LE int32  (count) + N*24 bytes detections
//  *
//  * Usage:
//  *   ./benchmark_ncnn <v11nano|v26nano> [port] [log_path]
//  */

// #include <arpa/inet.h>
// #include <chrono>
// #include <cstring>
// #include <ctime>
// #include <fstream>
// #include <iomanip>
// #include <iostream>
// #include <netinet/in.h>
// #include <sstream>
// #include <string>
// #include <sys/socket.h>
// #include <unistd.h>
// #include <vector>

// #include <opencv2/opencv.hpp>
// #include "net.h"

// // ---------------------------------------------------------------------------
// // Logging
// // ---------------------------------------------------------------------------

// static std::string timestamp()
// {
//     auto now = std::chrono::system_clock::now();
//     std::time_t t = std::chrono::system_clock::to_time_t(now);
//     std::tm tm_buf{};
//     localtime_r(&t, &tm_buf);
//     std::ostringstream oss;
//     oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
//     return oss.str();
// }

// static void log_line(std::ofstream& log, const std::string& msg)
// {
//     std::string line = timestamp() + " | " + msg;
//     std::cout << line << "\n" << std::flush;
//     log       << line << "\n" << std::flush;
// }

// // ---------------------------------------------------------------------------
// // Network helpers
// // ---------------------------------------------------------------------------

// static bool recvall(int fd, void* buf, size_t n)
// {
//     size_t received = 0;
//     auto* ptr = reinterpret_cast<uint8_t*>(buf);
//     while (received < n) {
//         ssize_t r = recv(fd, ptr + received, n - received, 0);
//         if (r <= 0) return false;
//         received += r;
//     }
//     return true;
// }

// static void send_i32(int fd, int32_t val) { send(fd, &val, 4, 0); }
// static void send_f32(int fd, float   val) { send(fd, &val, 4, 0); }

// // ---------------------------------------------------------------------------
// // Detection
// // ---------------------------------------------------------------------------

// struct Detection { float x, y, w, h; int label; float prob; };

// static std::vector<Detection> parse_output(
//     const ncnn::Mat& out, int orig_w, int orig_h, int input_size, float conf)
// {
//     std::vector<Detection> dets;

//     // out layout: h=channels (4+nc), w=num_anchors
//     int num_anchors = out.w;
//     int num_ch      = out.h;
//     int num_cls     = num_ch - 4;

//     if (num_anchors <= 0 || num_cls <= 0) return dets;

//     float sx = static_cast<float>(orig_w) / input_size;
//     float sy = static_cast<float>(orig_h) / input_size;

//     for (int a = 0; a < num_anchors; ++a) {
//         int   best_cls  = 0;
//         float best_prob = 0.f;
//         for (int c = 0; c < num_cls; ++c) {
//             float p = out.row(4 + c)[a];
//             if (p > best_prob) { best_prob = p; best_cls = c; }
//         }
//         if (best_prob < conf) continue;

//         float cx = out.row(0)[a];
//         float cy = out.row(1)[a];
//         float w  = out.row(2)[a];
//         float h  = out.row(3)[a];

//         Detection d;
//         d.x = (cx - w * 0.5f) * sx;
//         d.y = (cy - h * 0.5f) * sy;
//         d.w = w * sx;
//         d.h = h * sy;
//         d.label = best_cls;
//         d.prob  = best_prob;
//         dets.push_back(d);
//     }
//     return dets;
// }

// // ---------------------------------------------------------------------------
// // Read blob names directly from .param file
// // Param format (line per layer): LayerType LayerName num_in num_out [blobs...]
// // ---------------------------------------------------------------------------

// static void detect_blob_names(const std::string& param_path,
//                                std::string& input_blob,
//                                std::string& output_blob)
// {
//     // Safe fallbacks (ncnn generic export names)
//     input_blob  = "in0";
//     output_blob = "out0";

//     std::ifstream f(param_path);
//     if (!f.is_open()) return;

//     std::string line;
//     int line_num = 0;
//     std::string last_output;

//     while (std::getline(f, line)) {
//         ++line_num;
//         if (line_num <= 2) continue;  // skip magic number + layer/blob count line

//         std::istringstream iss(line);
//         std::string layer_type, layer_name;
//         int num_in = 0, num_out = 0;
//         if (!(iss >> layer_type >> layer_name >> num_in >> num_out)) continue;

//         // Skip input blob names (there are num_in of them)
//         for (int i = 0; i < num_in; ++i) {
//             std::string blob; iss >> blob;
//         }
//         // Read output blob names
//         std::string first_out;
//         for (int i = 0; i < num_out; ++i) {
//             std::string blob; iss >> blob;
//             if (i == 0) first_out = blob;
//             last_output = blob;
//         }

//         if (layer_type == "Input" && !first_out.empty()) {
//             input_blob = first_out;
//         }
//     }

//     // Last layer's first output blob = model output
//     if (!last_output.empty()) {
//         output_blob = last_output;
//     }
// }

// // ---------------------------------------------------------------------------
// // main
// // ---------------------------------------------------------------------------

// int main(int argc, char** argv)
// {
//     if (argc < 2) {
//         std::cerr << "Usage: benchmark_ncnn <v11nano|v26nano> [port] [log_path]\n";
//         return EXIT_FAILURE;
//     }

//     const std::string model_version = argv[1];
//     const int         port          = (argc >= 3) ? std::stoi(argv[2]) : 8888;
//     const std::string log_path      = (argc >= 4) ? argv[3] : "logs/ncnn.log";
//     constexpr int     INPUT_SIZE    = 416;
//     constexpr float   CONF_THRESH   = 0.25f;

//     if (model_version != "v11nano" && model_version != "v26nano") {
//         std::cerr << "Error: model must be 'v11nano' or 'v26nano'.\n";
//         return EXIT_FAILURE;
//     }

//     const std::string param_path = "models/" + model_version + "/model.ncnn.param";
//     const std::string bin_path   = "models/" + model_version + "/model.ncnn.bin";

//     // -----------------------------------------------------------------------
//     // Logging
//     // -----------------------------------------------------------------------

//     std::ofstream log(log_path, std::ios::app);
//     if (!log.is_open()) {
//         std::cerr << "Error: cannot open log: " << log_path << "\n";
//         return EXIT_FAILURE;
//     }

//     const std::string sep(35, '=');
//     log_line(log, sep);
//     log_line(log, "MODEL  : " + model_version);
//     log_line(log, "FORMAT : NCNN");
//     log_line(log, "PORT   : " + std::to_string(port));
//     log_line(log, sep);

//     // -----------------------------------------------------------------------
//     // Detect blob names before loading
//     // -----------------------------------------------------------------------

//     std::string input_blob, output_blob;
//     detect_blob_names(param_path, input_blob, output_blob);
//     log_line(log, "Input  blob : " + input_blob);
//     log_line(log, "Output blob : " + output_blob);

//     // -----------------------------------------------------------------------
//     // Load model
//     // -----------------------------------------------------------------------

//     ncnn::Net net;
//     net.opt.use_packing_layout = true;

//     if (net.load_param(param_path.c_str()) != 0) {
//         std::cerr << "Error: failed to load param: " << param_path << "\n";
//         return EXIT_FAILURE;
//     }
//     if (net.load_model(bin_path.c_str()) != 0) {
//         std::cerr << "Error: failed to load bin: " << bin_path << "\n";
//         return EXIT_FAILURE;
//     }
//     log_line(log, "Model loaded OK");

//     // -----------------------------------------------------------------------
//     // TCP server
//     // -----------------------------------------------------------------------

//     int server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     int opt = 1;
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

//     sockaddr_in addr{};
//     addr.sin_family      = AF_INET;
//     addr.sin_addr.s_addr = INADDR_ANY;
//     addr.sin_port        = htons(static_cast<uint16_t>(port));

//     if (bind(server_fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
//         std::cerr << "Error: bind failed on port " << port << "\n";
//         return EXIT_FAILURE;
//     }
//     listen(server_fd, 1);

//     std::cout << "[*] NCNN benchmark server listening on port " << port << " ...\n";
//     log_line(log, "Listening on port " + std::to_string(port));

//     int frame_id = 0;

//     // -----------------------------------------------------------------------
//     // Accept loop
//     // -----------------------------------------------------------------------

//     while (true)
//     {
//         sockaddr_in client_addr{};
//         socklen_t   client_len = sizeof(client_addr);
//         int conn = accept(server_fd,
//                           reinterpret_cast<sockaddr*>(&client_addr),
//                           &client_len);
//         if (conn < 0) continue;

//         std::cout << "[+] Client connected: "
//                   << inet_ntoa(client_addr.sin_addr) << "\n";

//         while (true)
//         {
//             // 1. Frame size
//             uint32_t jpg_size = 0;
//             if (!recvall(conn, &jpg_size, 4)) break;
//             if (jpg_size == 0 || jpg_size > 10 * 1024 * 1024) break;

//             // 2. JPEG bytes
//             std::vector<uint8_t> jpg_buf(jpg_size);
//             if (!recvall(conn, jpg_buf.data(), jpg_size)) break;

//             // 3. Decode
//             cv::Mat frame = cv::imdecode(
//                 cv::Mat(1, jpg_size, CV_8UC1, jpg_buf.data()),
//                 cv::IMREAD_COLOR);
//             if (frame.empty()) continue;

//             int orig_h = frame.rows;
//             int orig_w = frame.cols;
//             ++frame_id;

//             // 4. Pre-process
//             cv::Mat resized;
//             cv::resize(frame, resized, cv::Size(INPUT_SIZE, INPUT_SIZE));

//             ncnn::Mat in = ncnn::Mat::from_pixels(
//                 resized.data, ncnn::Mat::PIXEL_BGR2RGB,
//                 INPUT_SIZE, INPUT_SIZE);

//             const float norm[3] = {1.f/255.f, 1.f/255.f, 1.f/255.f};
//             const float mean[3] = {0.f, 0.f, 0.f};
//             in.substract_mean_normalize(mean, norm);

//             // 5. Inference – use detected blob names
//             auto t0 = std::chrono::high_resolution_clock::now();

//             ncnn::Extractor ex = net.create_extractor();
//             ex.input(input_blob.c_str(), in);
//             ncnn::Mat out;
//             ex.extract(output_blob.c_str(), out);

//             auto t1      = std::chrono::high_resolution_clock::now();
//             double latency = std::chrono::duration<double>(t1 - t0).count();
//             double fps     = latency > 0 ? 1.0 / latency : 0.0;

//             // 6. Log
//             std::ostringstream oss;
//             oss << "Frame:" << std::setw(5) << std::setfill('0') << frame_id
//                 << " | Latency:" << std::fixed << std::setprecision(4) << latency << "s"
//                 << " | FPS:"     << std::setw(7) << std::setprecision(2)  << fps;
//             log_line(log, oss.str());

//             // 7. Parse + send detections
//             auto dets  = parse_output(out, orig_w, orig_h, INPUT_SIZE, CONF_THRESH);
//             int32_t cnt = static_cast<int32_t>(dets.size());
//             send_i32(conn, cnt);
//             for (const auto& d : dets) {
//                 send_f32(conn, d.x);  send_f32(conn, d.y);
//                 send_f32(conn, d.w);  send_f32(conn, d.h);
//                 send_i32(conn, d.label);
//                 send_f32(conn, d.prob);
//             }
//         }

//         close(conn);
//         std::cout << "[!] Client disconnected.\n";
//         log_line(log, "Session ended – total frames: " + std::to_string(frame_id));
//         frame_id = 0;
//     }

//     close(server_fd);
//     return EXIT_SUCCESS;
// }

/**
 * benchmark_ncnn.cpp  -  YOLO NCNN inference server.
 *
 * Fix: auto-detects input/output blob names from the .param file
 * so it works regardless of how the model was exported (in0/out0 or images/output0).
 *
 * Protocol: identical to defender live-cam.py
 *   Client → server : 4-byte LE uint32 (JPEG size) + JPEG bytes
 *   Server → client : 4-byte LE int32  (count) + N*24 bytes detections
 *
 * Usage:
 *   ./benchmark_ncnn <v11nano|v26nano> [port] [log_path]
 */



 /**
 * benchmark_ncnn.cpp  -  YOLO NCNN inference server.
 *
 * Auto-detects input/output blob names from the .param file.
 * Logs Latency, FPS, CPU%, RAM — matching Python benchmark format.
 *
 * Protocol: identical to defender live-cam.py
 *   Client -> server : 4-byte LE uint32 (JPEG size) + JPEG bytes
 *   Server -> client : 4-byte LE int32  (count) + N*24 bytes detections
 *
 * Usage:
 *   ./benchmark_ncnn <v11nano|v26nano> [port] [log_path]
 */

#include <arpa/inet.h>
#include <chrono>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <netinet/in.h>
#include <sstream>
#include <string>
#include <sys/socket.h>
#include <unistd.h>
#include <vector>

#include <opencv2/opencv.hpp>
#include "net.h"

// ---------------------------------------------------------------------------
// Timestamp
// ---------------------------------------------------------------------------

static std::string timestamp()
{
    auto now = std::chrono::system_clock::now();
    std::time_t t = std::chrono::system_clock::to_time_t(now);
    std::tm tm_buf{};
    localtime_r(&t, &tm_buf);
    std::ostringstream oss;
    oss << std::put_time(&tm_buf, "%Y-%m-%d %H:%M:%S");
    return oss.str();
}

static void log_line(std::ofstream& log, const std::string& msg)
{
    std::string line = timestamp() + " | " + msg;
    std::cout << line << "\n" << std::flush;
    log       << line << "\n" << std::flush;
}

// ---------------------------------------------------------------------------
// System stats  (Linux /proc — same metrics as psutil on Python side)
// ---------------------------------------------------------------------------

/** Process RSS memory in MB from /proc/self/status */
static float get_ram_mb()
{
    std::ifstream f("/proc/self/status");
    std::string line;
    while (std::getline(f, line)) {
        if (line.rfind("VmRSS:", 0) == 0) {
            long kb = 0;
            std::istringstream iss(line);
            std::string key, unit;
            iss >> key >> kb >> unit;
            return static_cast<float>(kb) / 1024.0f;
        }
    }
    return 0.f;
}

/** Read raw cpu ticks from /proc/stat — returns {total, idle} */
static std::pair<long long, long long> read_cpu_ticks()
{
    std::ifstream f("/proc/stat");
    std::string label;
    long long user = 0, nice = 0, system = 0, idle = 0,
              iowait = 0, irq = 0, softirq = 0, steal = 0;
    f >> label >> user >> nice >> system >> idle
      >> iowait >> irq >> softirq >> steal;
    long long total = user + nice + system + idle + iowait + irq + softirq + steal;
    return {total, idle};
}

/**
 * System-wide CPU% since last call.
 * Pass in prev_total / prev_idle by reference — updated each call.
 * Initialise both to 0 before the first call.
 */
static float get_cpu_percent(long long& prev_total, long long& prev_idle)
{
    auto [total, idle] = read_cpu_ticks();
    long long d_total  = total - prev_total;
    long long d_idle   = idle  - prev_idle;
    prev_total = total;
    prev_idle  = idle;
    if (d_total == 0) return 0.f;
    return 100.f * (1.f - static_cast<float>(d_idle) / static_cast<float>(d_total));
}

// ---------------------------------------------------------------------------
// Network helpers
// ---------------------------------------------------------------------------

static bool recvall(int fd, void* buf, size_t n)
{
    size_t received = 0;
    auto* ptr = reinterpret_cast<uint8_t*>(buf);
    while (received < n) {
        ssize_t r = recv(fd, ptr + received, n - received, 0);
        if (r <= 0) return false;
        received += r;
    }
    return true;
}

static void send_i32(int fd, int32_t val) { send(fd, &val, 4, 0); }
static void send_f32(int fd, float   val) { send(fd, &val, 4, 0); }

// ---------------------------------------------------------------------------
// Detection
// ---------------------------------------------------------------------------

struct Detection { float x, y, w, h; int label; float prob; };

static std::vector<Detection> parse_output(
    const ncnn::Mat& out, int orig_w, int orig_h, int input_size, float conf)
{
    std::vector<Detection> dets;

    // out layout: h = channels (4 + num_classes),  w = num_anchors
    int num_anchors = out.w;
    int num_ch      = out.h;
    int num_cls     = num_ch - 4;

    if (num_anchors <= 0 || num_cls <= 0) return dets;

    float sx = static_cast<float>(orig_w) / input_size;
    float sy = static_cast<float>(orig_h) / input_size;

    for (int a = 0; a < num_anchors; ++a) {
        int   best_cls  = 0;
        float best_prob = 0.f;
        for (int c = 0; c < num_cls; ++c) {
            float p = out.row(4 + c)[a];
            if (p > best_prob) { best_prob = p; best_cls = c; }
        }
        if (best_prob < conf) continue;

        float cx = out.row(0)[a];
        float cy = out.row(1)[a];
        float w  = out.row(2)[a];
        float h  = out.row(3)[a];

        Detection d;
        d.x = (cx - w * 0.5f) * sx;
        d.y = (cy - h * 0.5f) * sy;
        d.w = w * sx;
        d.h = h * sy;
        d.label = best_cls;
        d.prob  = best_prob;
        dets.push_back(d);
    }
    return dets;
}

// ---------------------------------------------------------------------------
// Auto-detect blob names from .param file
// ---------------------------------------------------------------------------

static void detect_blob_names(const std::string& param_path,
                               std::string& input_blob,
                               std::string& output_blob)
{
    input_blob  = "in0";   // safe fallbacks
    output_blob = "out0";

    std::ifstream f(param_path);
    if (!f.is_open()) return;

    std::string line;
    int line_num = 0;
    std::string last_output;

    while (std::getline(f, line)) {
        ++line_num;
        if (line_num <= 2) continue;  // skip magic + counts header

        std::istringstream iss(line);
        std::string layer_type, layer_name;
        int num_in = 0, num_out = 0;
        if (!(iss >> layer_type >> layer_name >> num_in >> num_out)) continue;

        // Skip input blob names
        for (int i = 0; i < num_in; ++i) { std::string b; iss >> b; }

        // Collect output blob names
        std::string first_out;
        for (int i = 0; i < num_out; ++i) {
            std::string b; iss >> b;
            if (i == 0) first_out = b;
            last_output = b;
        }

        if (layer_type == "Input" && !first_out.empty())
            input_blob = first_out;
    }

    if (!last_output.empty())
        output_blob = last_output;
}

// ---------------------------------------------------------------------------
// main
// ---------------------------------------------------------------------------

int main(int argc, char** argv)
{
    if (argc < 2) {
        std::cerr << "Usage: benchmark_ncnn <v11nano|v26nano> [port] [log_path]\n";
        return EXIT_FAILURE;
    }

    const std::string model_version = argv[1];
    const int         port          = (argc >= 3) ? std::stoi(argv[2]) : 8888;
    const std::string log_path      = (argc >= 4) ? argv[3] : "logs/ncnn.log";
    constexpr int     INPUT_SIZE    = 416;
    constexpr float   CONF_THRESH   = 0.25f;

    if (model_version != "v11nano" && model_version != "v26nano") {
        std::cerr << "Error: model must be 'v11nano' or 'v26nano'.\n";
        return EXIT_FAILURE;
    }

    const std::string param_path = "models/" + model_version + "/model.ncnn.param";
    const std::string bin_path   = "models/" + model_version + "/model.ncnn.bin";

    // -----------------------------------------------------------------------
    // Logging
    // -----------------------------------------------------------------------

    std::ofstream log(log_path, std::ios::app);
    if (!log.is_open()) {
        std::cerr << "Error: cannot open log: " << log_path << "\n";
        return EXIT_FAILURE;
    }

    const std::string sep(35, '=');
    log_line(log, sep);
    log_line(log, "MODEL  : " + model_version);
    log_line(log, "FORMAT : NCNN");
    log_line(log, "PORT   : " + std::to_string(port));
    log_line(log, sep);

    // -----------------------------------------------------------------------
    // Blob name detection
    // -----------------------------------------------------------------------

    std::string input_blob, output_blob;
    detect_blob_names(param_path, input_blob, output_blob);
    log_line(log, "Input  blob : " + input_blob);
    log_line(log, "Output blob : " + output_blob);

    // -----------------------------------------------------------------------
    // Load model
    // -----------------------------------------------------------------------

    ncnn::Net net;
    net.opt.use_packing_layout = true;

    if (net.load_param(param_path.c_str()) != 0) {
        std::cerr << "Error: failed to load param: " << param_path << "\n";
        return EXIT_FAILURE;
    }
    if (net.load_model(bin_path.c_str()) != 0) {
        std::cerr << "Error: failed to load bin: " << bin_path << "\n";
        return EXIT_FAILURE;
    }
    log_line(log, "Model loaded OK");

    // -----------------------------------------------------------------------
    // TCP server
    // -----------------------------------------------------------------------

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    sockaddr_in addr{};
    addr.sin_family      = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port        = htons(static_cast<uint16_t>(port));

    if (bind(server_fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) < 0) {
        std::cerr << "Error: bind failed on port " << port << "\n";
        return EXIT_FAILURE;
    }
    listen(server_fd, 1);

    std::cout << "[*] NCNN benchmark server listening on port " << port << " ...\n";
    log_line(log, "Listening on port " + std::to_string(port));

    // -----------------------------------------------------------------------
    // Stats trackers
    // -----------------------------------------------------------------------

    int       frame_id     = 0;
    long long cpu_prev_total = 0, cpu_prev_idle = 0;

    // Prime CPU counters with a first read
    { auto [t, i] = read_cpu_ticks(); cpu_prev_total = t; cpu_prev_idle = i; }

    // -----------------------------------------------------------------------
    // Accept loop
    // -----------------------------------------------------------------------

    while (true)
    {
        sockaddr_in client_addr{};
        socklen_t   client_len = sizeof(client_addr);
        int conn = accept(server_fd,
                          reinterpret_cast<sockaddr*>(&client_addr),
                          &client_len);
        if (conn < 0) continue;

        std::cout << "[+] Client connected: "
                  << inet_ntoa(client_addr.sin_addr) << "\n";

        while (true)
        {
            // 1. Frame size
            uint32_t jpg_size = 0;
            if (!recvall(conn, &jpg_size, 4)) break;
            if (jpg_size == 0 || jpg_size > 10 * 1024 * 1024) break;

            // 2. JPEG bytes
            std::vector<uint8_t> jpg_buf(jpg_size);
            if (!recvall(conn, jpg_buf.data(), jpg_size)) break;

            // 3. Decode
            cv::Mat frame = cv::imdecode(
                cv::Mat(1, jpg_size, CV_8UC1, jpg_buf.data()),
                cv::IMREAD_COLOR);
            if (frame.empty()) continue;

            int orig_h = frame.rows;
            int orig_w = frame.cols;
            ++frame_id;

            // 4. Pre-process
            cv::Mat resized;
            cv::resize(frame, resized, cv::Size(INPUT_SIZE, INPUT_SIZE));

            ncnn::Mat in = ncnn::Mat::from_pixels(
                resized.data, ncnn::Mat::PIXEL_BGR2RGB,
                INPUT_SIZE, INPUT_SIZE);

            const float norm[3] = {1.f/255.f, 1.f/255.f, 1.f/255.f};
            const float mean[3] = {0.f, 0.f, 0.f};
            in.substract_mean_normalize(mean, norm);

            // 5. Inference
            auto t0 = std::chrono::high_resolution_clock::now();

            ncnn::Extractor ex = net.create_extractor();
            ex.input(input_blob.c_str(), in);
            ncnn::Mat out;
            ex.extract(output_blob.c_str(), out);

            auto t1      = std::chrono::high_resolution_clock::now();
            double latency = std::chrono::duration<double>(t1 - t0).count();
            double fps     = latency > 0 ? 1.0 / latency : 0.0;

            // 6. Read system stats + log
            float cpu    = get_cpu_percent(cpu_prev_total, cpu_prev_idle);
            float ram_mb = get_ram_mb();

            std::ostringstream oss;
            oss << "Frame:" << std::setw(5) << std::setfill('0') << frame_id
                << " | Latency:" << std::fixed << std::setprecision(4) << latency << "s"
                << " | FPS:"     << std::setw(7) << std::setfill(' ') << std::setprecision(2) << fps
                << " | CPU:"     << std::setw(5) << std::setprecision(1) << cpu    << "%"
                << " | RAM:"     << std::setw(7) << std::setprecision(2) << ram_mb << "MB";
            log_line(log, oss.str());

            // 7. Parse + send detections
            auto    dets = parse_output(out, orig_w, orig_h, INPUT_SIZE, CONF_THRESH);
            int32_t cnt  = static_cast<int32_t>(dets.size());
            send_i32(conn, cnt);
            for (const auto& d : dets) {
                send_f32(conn, d.x);  send_f32(conn, d.y);
                send_f32(conn, d.w);  send_f32(conn, d.h);
                send_i32(conn, d.label);
                send_f32(conn, d.prob);
            }
        }

        close(conn);
        std::cout << "[!] Client disconnected.\n";
        log_line(log, "Session ended – total frames: " + std::to_string(frame_id));
        frame_id = 0;
    }

    close(server_fd);
    return EXIT_SUCCESS;
}