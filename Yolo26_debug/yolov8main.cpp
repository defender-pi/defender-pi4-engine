// =============================================================================
// main.cpp — DEFENDER Wildlife Engine | YOLO26n NCNN TCP Server
// =============================================================================
// MODES:
//   Normal server      : ./defender
//   Single image test  : ./defender --test path/to/image.jpg
//   Print blobs only   : ./defender --blobs
//
// DEBUG LEVELS (change DEBUG_LEVEL below):
//   0 = silent production
//   1 = per-frame results only
//   2 = tensor shapes, score domain, proposal counts, timing
//   3 = full per-anchor raw dump (very slow)
// =============================================================================

#include <cstdio>
#include <cstring>
#include <cstdarg>
#include <cfloat>
#include <chrono>
#include <string>
#include <fstream>
#include <iostream>
#include <vector>
#include <algorithm>

#include "yoloV8.h"
#include <opencv2/opencv.hpp>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>

// =============================================================================
// DEBUG LEVEL — change this number to control verbosity
// =============================================================================
#define DEBUG_LEVEL 2

#define DLOG1(fmt, ...) do { if(DEBUG_LEVEL >= 1) printf("[D1] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DLOG2(fmt, ...) do { if(DEBUG_LEVEL >= 2) printf("[D2] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DLOG3(fmt, ...) do { if(DEBUG_LEVEL >= 3) printf("[D3] " fmt "\n", ##__VA_ARGS__); } while(0)

static void print_section(const char* title)
{
    printf("\n==============================================================\n");
    printf("  %s\n", title);
    printf("==============================================================\n");
}

// =============================================================================
// CONFIG
// =============================================================================
static const char*  PARAM_FILE     = "model.ncnn.param";
static const char*  BIN_FILE       = "model.ncnn.bin";
static const int    TARGET_SIZE    = 416;
static const float  CONF_THRESHOLD = 0.70f;   // raised from 0.40 to suppress false positives
static const float  NMS_THRESHOLD  = 0.45f;
static const int    SERVER_PORT    = 8888;
static const char*  CLASS_NAMES[]  = { "Buffalo", "Elephant", "Rhino", "Zebra" };
static const int    NUM_CLASSES    = 4;

// =============================================================================
// TRANSFER STRUCT — must be exactly 24 bytes to match Python '<ffffif'
// =============================================================================
#pragma pack(push, 1)
struct TransferBox {
    float   x, y, w, h;
    int32_t label;
    float   prob;
};
#pragma pack(pop)

// =============================================================================
// STARTUP CHECKS
// =============================================================================
static void check_struct_packing()
{
    print_section("STRUCT PACKING CHECK");
    printf("  sizeof(TransferBox) = %zu  (must be exactly 24)\n", sizeof(TransferBox));
    printf("  Layout: x(4)+y(4)+w(4)+h(4)+label(4)+prob(4) = 24 bytes\n");
    if (sizeof(TransferBox) == 24)
        printf("  [PASS] Packing correct — matches Python '<ffffif'\n");
    else
        printf("  [FAIL] PACKING MISMATCH — Python client will read garbage data!\n");
}

static void print_config()
{
    print_section("DEPLOYMENT CONFIG");
    printf("  param file     : %s\n", PARAM_FILE);
    printf("  bin file       : %s\n", BIN_FILE);
    printf("  target_size    : %d x %d\n", TARGET_SIZE, TARGET_SIZE);
    printf("  conf_threshold : %.2f  (%.0f%% confidence)\n", CONF_THRESHOLD, CONF_THRESHOLD * 100);
    printf("  nms_threshold  : %.2f\n", NMS_THRESHOLD);
    printf("  server_port    : %d\n", SERVER_PORT);
    printf("  debug_level    : %d\n", DEBUG_LEVEL);
    printf("  classes        : ");
    for (int i = 0; i < NUM_CLASSES; i++)
        printf("%s%s", CLASS_NAMES[i], i < NUM_CLASSES-1 ? ", " : "\n");
}

// =============================================================================
// SINGLE IMAGE TEST MODE
// ./defender --test image.jpg
// =============================================================================
static int run_test_image(YoloV8& yolov8, const char* image_path)
{
    print_section("SINGLE IMAGE TEST MODE");
    printf("  Image path : %s\n", image_path);

    cv::Mat frame = cv::imread(image_path, cv::IMREAD_COLOR);
    if (frame.empty()) {
        printf("  [ERROR] Cannot load image: %s\n", image_path);
        printf("  [HINT]  Check file path and format (must be readable by OpenCV)\n");
        return -1;
    }

    printf("  Image loaded : %d x %d  channels=%d\n", frame.cols, frame.rows, frame.channels());

    std::vector<Object> objects;

    auto t0 = std::chrono::high_resolution_clock::now();
    yolov8.detect(frame, objects, CONF_THRESHOLD, NMS_THRESHOLD);
    auto t1 = std::chrono::high_resolution_clock::now();
    double ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

    print_section("TEST RESULTS");
    printf("  Inference time : %.2f ms  (%.1f FPS)\n", ms, 1000.0 / ms);
    printf("  Detections     : %zu\n\n", objects.size());

    if (objects.empty()) {
        printf("  [INFO] No detections above conf_threshold=%.2f\n", CONF_THRESHOLD);
        printf("  [HINT] Try lowering conf_threshold to 0.30 to see what the model finds\n");
    }

    for (size_t i = 0; i < objects.size(); i++) {
        const Object& o = objects[i];
        const char* cname = (o.label >= 0 && o.label < NUM_CLASSES) ? CLASS_NAMES[o.label] : "UNKNOWN";
        printf("  [%zu] %-10s  conf=%.2f%%  box=(x=%.0f y=%.0f w=%.0f h=%.0f)  area=%.0f px2\n",
               i, cname, o.prob * 100,
               o.rect.x, o.rect.y, o.rect.width, o.rect.height,
               o.rect.width * o.rect.height);
    }

    // Save annotated image
    yolov8.draw(frame, objects);
    const char* out_img  = "/dev/shm/test_result.jpg";
    const char* out_json = "/dev/shm/test_result.json";
    cv::imwrite(out_img, frame);
    printf("\n  Annotated image saved : %s\n", out_img);

    // Save detection JSON
    std::ofstream json(out_json);
    json << "{\n";
    json << "  \"image\": \""         << image_path      << "\",\n";
    json << "  \"inf_ms\": "          << ms              << ",\n";
    json << "  \"conf_threshold\": "  << CONF_THRESHOLD  << ",\n";
    json << "  \"detections\": [\n";
    for (size_t i = 0; i < objects.size(); i++) {
        const Object& o = objects[i];
        const char* cname = (o.label >= 0 && o.label < NUM_CLASSES) ? CLASS_NAMES[o.label] : "UNKNOWN";
        json << "    {"
             << "\"class\":\""  << cname        << "\","
             << "\"label\":"    << o.label       << ","
             << "\"prob\":"     << o.prob         << ","
             << "\"x\":"        << o.rect.x       << ","
             << "\"y\":"        << o.rect.y       << ","
             << "\"w\":"        << o.rect.width    << ","
             << "\"h\":"        << o.rect.height
             << "}";
        if (i < objects.size() - 1) json << ",";
        json << "\n";
    }
    json << "  ]\n}\n";
    json.close();
    printf("  Detection JSON saved  : %s\n", out_json);

    return 0;
}

// =============================================================================
// MAIN
// =============================================================================
int main(int argc, char** argv)
{
    printf("\n");
    printf("##############################################################\n");
    printf("##   DEFENDER Wildlife Engine  YOLO26n + NCNN               ##\n");
    printf("##   Raspberry Pi 4  |  FP32  |  TCP Mode                   ##\n");
    printf("##############################################################\n");

    // -------------------------------------------------------------------------
    // STARTUP DIAGNOSTICS
    // -------------------------------------------------------------------------
    check_struct_packing();
    print_config();

    // -------------------------------------------------------------------------
    // MODEL LOAD
    // -------------------------------------------------------------------------
    print_section("MODEL LOAD");

    YoloV8 yolov8;
    printf("  Loading: %s\n          %s\n", PARAM_FILE, BIN_FILE);

    auto t_load0 = std::chrono::high_resolution_clock::now();
    if (yolov8.load(PARAM_FILE, BIN_FILE, TARGET_SIZE) != 0) {
        printf("  [FATAL] Model load FAILED\n");
        printf("  [HINT]  Check that model.ncnn.param and model.ncnn.bin exist here\n");
        printf("  [HINT]  Run: ls -lh model.ncnn.param model.ncnn.bin\n");
        return -1;
    }
    auto t_load1 = std::chrono::high_resolution_clock::now();
    double load_ms = std::chrono::duration<double, std::milli>(t_load1 - t_load0).count();
    printf("  [PASS] Model loaded in %.0f ms\n", load_ms);

    // -------------------------------------------------------------------------
    // WARMUP INFERENCE
    // Allocates NCNN memory so the first real frame is not penalised
    // -------------------------------------------------------------------------
    print_section("WARMUP INFERENCE  (grey 416x416 dummy frame)");
    {
        cv::Mat dummy(TARGET_SIZE, TARGET_SIZE, CV_8UC3, cv::Scalar(114, 114, 114));
        std::vector<Object> dummy_objects;

        auto tw0 = std::chrono::high_resolution_clock::now();
        yolov8.detect(dummy, dummy_objects, CONF_THRESHOLD, NMS_THRESHOLD);
        auto tw1 = std::chrono::high_resolution_clock::now();
        double wms = std::chrono::duration<double, std::milli>(tw1 - tw0).count();

        printf("  Warmup time    : %.2f ms\n", wms);
        printf("  Warmup detects : %zu  (expected 0 on grey frame)\n", dummy_objects.size());
        if (!dummy_objects.empty())
            printf("  [WARN] Got detections on blank grey frame — check conf_threshold\n");
        else
            printf("  [PASS] No false detections on blank frame — threshold looks OK\n");
    }

    // -------------------------------------------------------------------------
    // MODE: --blobs
    // -------------------------------------------------------------------------
    if (argc >= 2 && strcmp(argv[1], "--blobs") == 0) {
        printf("\n[INFO] Blob and layer info was printed during model load above.\n");
        printf("[INFO] Look for MODEL BLOB NAMES and MODEL LAYER NAMES sections.\n");
        return 0;
    }

    // -------------------------------------------------------------------------
    // MODE: --test <image>
    // -------------------------------------------------------------------------
    if (argc >= 3 && strcmp(argv[1], "--test") == 0) {
        return run_test_image(yolov8, argv[2]);
    }

    // -------------------------------------------------------------------------
    // MODE: TCP server
    // -------------------------------------------------------------------------
    print_section("TCP SERVER STARTUP");

    int server_fd, new_socket;
    struct sockaddr_in address;
    int opt = 1;
    int addrlen = sizeof(address);

    server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd < 0) {
        perror("  [ERROR] socket() failed");
        return -1;
    }

    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    address.sin_family      = AF_INET;
    address.sin_addr.s_addr = INADDR_ANY;
    address.sin_port        = htons(SERVER_PORT);

    if (bind(server_fd, (struct sockaddr*)&address, sizeof(address)) < 0) {
        perror("  [ERROR] bind() failed");
        printf("  [HINT]  Port %d may already be in use\n", SERVER_PORT);
        printf("  [HINT]  Kill it with: sudo fuser -k %d/tcp\n", SERVER_PORT);
        return -1;
    }

    listen(server_fd, 1);
    printf("  [READY] Listening on port %d\n", SERVER_PORT);
    printf("  [INFO]  conf=%.2f  nms=%.2f  target=%dx%d\n",
           CONF_THRESHOLD, NMS_THRESHOLD, TARGET_SIZE, TARGET_SIZE);
    printf("  [INFO]  Use --test <image> to test without a client\n\n");

    // -------------------------------------------------------------------------
    // Session tracking variables
    // -------------------------------------------------------------------------
    std::vector<uchar> img_buffer;
    cv::Mat            frame;
    std::vector<Object> objects;

    uint64_t global_frame_id   = 0;
    uint64_t session_frames    = 0;
    double   session_inf_total = 0.0;
    double   session_inf_min   = DBL_MAX;
    double   session_inf_max   = 0.0;
    uint64_t session_class_counts[4] = {0, 0, 0, 0};

    // =========================================================================
    // OUTER LOOP — wait for client, reconnect after disconnect
    // =========================================================================
    while (true)
    {
        new_socket = accept(server_fd, (struct sockaddr*)&address, (socklen_t*)&addrlen);
        if (new_socket < 0) {
            perror("[ERROR] accept() failed");
            continue;
        }

        char client_ip[INET_ADDRSTRLEN] = "unknown";
        inet_ntop(AF_INET, &address.sin_addr, client_ip, sizeof(client_ip));
        printf("\n[CONNECT] Client: %s  global_frame=%lu\n", client_ip, global_frame_id);

        // Reset session stats
        session_frames    = 0;
        session_inf_total = 0.0;
        session_inf_min   = DBL_MAX;
        session_inf_max   = 0.0;
        memset(session_class_counts, 0, sizeof(session_class_counts));

        // =====================================================================
        // INNER LOOP — process frames until client disconnects
        // =====================================================================
        while (true)
        {
            // ------------------------------------------------------------------
            // RECEIVE: 4-byte little-endian frame size header
            // ------------------------------------------------------------------
            uint32_t netSize = 0;
            int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);

            if (valread <= 0) {
                printf("[DISCONNECT] Client dropped  (valread=%d)\n", valread);
                break;
            }

            if (netSize == 0 || netSize > 5000000) {
                printf("[ERROR] Bad frame size: %u bytes — dropping connection\n", netSize);
                printf("[HINT]  Max allowed: 5000000. This usually means corrupted packet.\n");
                break;
            }

            // ------------------------------------------------------------------
            // RECEIVE: JPEG payload
            // ------------------------------------------------------------------
            img_buffer.resize(netSize);
            uint32_t received = 0;
            while (received < netSize) {
                int r = recv(new_socket, img_buffer.data() + received, netSize - received, 0);
                if (r <= 0) break;
                received += r;
            }

            if (received != netSize) {
                printf("[WARN] Incomplete frame: got=%u  expected=%u — skip\n", received, netSize);
                continue;
            }

            // ------------------------------------------------------------------
            // DECODE JPEG
            // ------------------------------------------------------------------
            frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
            if (frame.empty()) {
                printf("[WARN] imdecode failed (size=%u) — skip\n", netSize);
                continue;
            }

            global_frame_id++;
            session_frames++;

            DLOG2("Frame %lu: jpeg=%u bytes  decoded=%dx%d", global_frame_id, netSize, frame.cols, frame.rows);

            // ------------------------------------------------------------------
            // INFERENCE
            // ------------------------------------------------------------------
            objects.clear();

            auto t0 = std::chrono::high_resolution_clock::now();
            yolov8.detect(frame, objects, CONF_THRESHOLD, NMS_THRESHOLD);
            auto t1 = std::chrono::high_resolution_clock::now();

            double inf_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
            session_inf_total += inf_ms;
            if (inf_ms < session_inf_min) session_inf_min = inf_ms;
            if (inf_ms > session_inf_max) session_inf_max = inf_ms;

            for (const auto& obj : objects)
                if (obj.label >= 0 && obj.label < NUM_CLASSES)
                    session_class_counts[obj.label]++;

            // Compact per-frame log
            printf("[F%06lu] %5.1fms | %zu det | %uB",
                   global_frame_id, inf_ms, objects.size(), netSize);

            if (!objects.empty()) {
                printf(" |");
                for (const auto& obj : objects) {
                    const char* cn = (obj.label >= 0 && obj.label < NUM_CLASSES)
                                     ? CLASS_NAMES[obj.label] : "?";
                    printf(" %s(%.0f%%)", cn, obj.prob * 100);
                }
            }
            printf("\n");

            // Verbose box details at debug level 2
            if (DEBUG_LEVEL >= 2) {
                for (size_t i = 0; i < objects.size(); i++) {
                    const Object& o = objects[i];
                    const char* cn = (o.label >= 0 && o.label < NUM_CLASSES) ? CLASS_NAMES[o.label] : "?";
                    DLOG2("  [%zu] %-10s conf=%.4f  x=%.1f y=%.1f w=%.1f h=%.1f  area=%.0f",
                          i, cn, o.prob,
                          o.rect.x, o.rect.y, o.rect.width, o.rect.height,
                          o.rect.width * o.rect.height);
                }
            }

            // Session stats every 50 frames
            if (session_frames % 50 == 0) {
                double avg_ms = session_inf_total / session_frames;
                printf("\n[STATS] frames=%lu  avg=%.1fms  min=%.1fms  max=%.1fms  %.1ffps\n",
                       session_frames, avg_ms, session_inf_min, session_inf_max, 1000.0 / avg_ms);
                printf("[STATS] detections:");
                for (int c = 0; c < NUM_CLASSES; c++)
                    printf("  %s=%lu", CLASS_NAMES[c], session_class_counts[c]);
                printf("\n\n");
            }

            // ------------------------------------------------------------------
            // SEND: count + boxes back to laptop
            // ------------------------------------------------------------------
            int32_t count = (int32_t)objects.size();
            if (send(new_socket, &count, sizeof(int32_t), 0) < 0) {
                printf("[ERROR] send(count) failed\n");
                break;
            }

            if (count > 0) {
                std::vector<TransferBox> sendList;
                sendList.reserve(count);
                for (const auto& obj : objects) {
                    sendList.push_back({
                        obj.rect.x, obj.rect.y,
                        obj.rect.width, obj.rect.height,
                        obj.label, obj.prob
                    });
                }
                ssize_t sent = send(new_socket,
                                    sendList.data(),
                                    sendList.size() * sizeof(TransferBox), 0);
                if (sent < 0) {
                    printf("[ERROR] send(boxes) failed\n");
                    break;
                }
                DLOG2("Sent %d boxes (%zu bytes) to client", count, sendList.size() * sizeof(TransferBox));
            }

            // ------------------------------------------------------------------
            // RAM DISK: atomic write frame + telemetry for web server
            // ------------------------------------------------------------------

            // JPEG
            {
                std::ofstream jpg("/dev/shm/frame_tmp.jpg", std::ios::binary);
                if (jpg.is_open()) {
                    jpg.write((char*)img_buffer.data(), img_buffer.size());
                    jpg.close();
                    std::rename("/dev/shm/frame_tmp.jpg", "/dev/shm/frame.jpg");
                }
            }

            // JSON telemetry
            {
                auto now  = std::chrono::system_clock::now();
                double ts = std::chrono::duration<double>(now.time_since_epoch()).count();

                std::ofstream json("/dev/shm/data_tmp.json");
                if (json.is_open()) {
                    json << "{";
                    json << "\"frame_id\":"  << global_frame_id << ",";
                    json << "\"timestamp\":" << ts              << ",";
                    json << "\"inf_ms\":"    << inf_ms          << ",";
                    json << "\"boxes\":[";
                    for (size_t i = 0; i < objects.size(); i++) {
                        const Object& o = objects[i];
                        const char* cn = (o.label >= 0 && o.label < NUM_CLASSES)
                                         ? CLASS_NAMES[o.label] : "unknown";
                        json << "{"
                             << "\"x\":"       << o.rect.x      << ","
                             << "\"y\":"       << o.rect.y      << ","
                             << "\"w\":"       << o.rect.width   << ","
                             << "\"h\":"       << o.rect.height  << ","
                             << "\"label\":"   << o.label        << ","
                             << "\"class\":\"" << cn             << "\","
                             << "\"prob\":"    << o.prob
                             << "}";
                        if (i < objects.size() - 1) json << ",";
                    }
                    json << "]}";
                    json.close();
                    std::rename("/dev/shm/data_tmp.json", "/dev/shm/data.json");
                }
            }

        } // end inner frame loop

        // -----------------------------------------------------------------------
        // SESSION SUMMARY
        // -----------------------------------------------------------------------
        if (session_frames > 0) {
            double avg_ms = session_inf_total / session_frames;
            printf("\n[SESSION END] ============================================\n");
            printf("  Client   : %s\n",                client_ip);
            printf("  Frames   : %lu\n",               session_frames);
            printf("  Avg inf  : %.2f ms  (%.1f FPS)\n", avg_ms, 1000.0 / avg_ms);
            printf("  Min inf  : %.2f ms\n",            session_inf_min);
            printf("  Max inf  : %.2f ms\n",            session_inf_max);
            printf("  By class :\n");
            for (int c = 0; c < NUM_CLASSES; c++)
                printf("    %-10s : %lu\n", CLASS_NAMES[c], session_class_counts[c]);
            printf("[SESSION END] ============================================\n\n");
        }

        close(new_socket);
        printf("[SERVER] Waiting for next client on port %d...\n", SERVER_PORT);

    } // end outer connection loop

    close(server_fd);
    return 0;
}