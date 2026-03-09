// =============================================================================
// main.cpp — OPTIMIZED DEFENDER Wildlife Engine
// =============================================================================

#include <cstdio>
#include <cstring>
#include <chrono>
#include <vector>
#include <opencv2/opencv.hpp>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>

#include "yoloV8.h"
#include "metrics_logger.h"

// Set to 0 for maximum performance (Production)
#define DEBUG_LEVEL 0

// =============================================================================
// CONFIG
// =============================================================================
static const char* PARAM_FILE     = "model.ncnn.param";
static const char* BIN_FILE       = "model.ncnn.bin";
static const int    TARGET_SIZE    = 416;
static const float  CONF_THRESHOLD = 0.70f;
static const float  NMS_THRESHOLD  = 0.45f;
static const int    SERVER_PORT    = 8888;

static const char* CLASS_NAMES[] = {"Buffalo", "Elephant", "Rhino", "Zebra"};
static const int NUM_CLASSES = 4;

MetricsLogger metrics;

#pragma pack(push,1)
struct TransferBox {
    float x, y, w, h;
    int32_t label;
    float prob;
};
#pragma pack(pop)

// =============================================================================
// OPTIMIZED MAIN LOOP
// =============================================================================
int main(int argc, char** argv)
{
    printf("DEFENDER Engine: Starting (Production Mode)\n");

    YoloV8 yolov8;
    if (yolov8.load(PARAM_FILE, BIN_FILE, TARGET_SIZE) != 0) {
        fprintf(stderr, "FATAL: Model load failed\n");
        return -1;
    }

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);
    int opt = 1;
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    sockaddr_in addr;
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons(SERVER_PORT);

    if (bind(server_fd, (sockaddr*)&addr, sizeof(addr)) < 0) {
        perror("Bind failed");
        return -1;
    }

    listen(server_fd, 1);
    
    // Pre-allocate buffers to prevent heap fragmentation
    std::vector<uchar> img_buffer;
    img_buffer.reserve(500 * 1024); // Reserve 500KB for incoming JPEG
    cv::Mat frame;
    std::vector<Object> objects;
    std::vector<TransferBox> sendList;
    sendList.reserve(20); 

    while(true)
    {
        int client = accept(server_fd, nullptr, nullptr);
        if (client < 0) continue;

        uint64_t session_frames = 0;
        printf("[NET] Client connected\n");

        while(true)
        {
            uint32_t size;
            // Receive size first
            if(recv(client, &size, sizeof(size), MSG_WAITALL) <= 0) break;

            // Receive image data
            img_buffer.resize(size);
            if(recv(client, img_buffer.data(), size, MSG_WAITALL) <= 0) break;

            frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
            if(frame.empty()) continue;

            session_frames++;
            objects.clear();

            // INFERENCE
            auto t0 = std::chrono::high_resolution_clock::now();
            yolov8.detect(frame, objects, CONF_THRESHOLD, NMS_THRESHOLD);
            auto t1 = std::chrono::high_resolution_clock::now();

            // 1. Reduced logging overhead: Print only every 100 frames
            if (session_frames % 100 == 0) {
                double inf_ms = std::chrono::duration<double,std::milli>(t1-t0).count();
                printf("[F%lu] Inference: %.1fms\n", session_frames, inf_ms);
                
                // 2. Poll system metrics only when logging to save I/O cycles
                auto sys = metrics.read_system();
                printf("[SYS] CPU Temp: %.1fC | RAM Used: %.1fMB\n", sys.temperature, sys.ram_used_mb);
            }

            // 3. Optimized Network Transmission
            int32_t count = (int32_t)objects.size();
            send(client, &count, sizeof(count), 0);

            if(count > 0)
            {
                sendList.clear();
                for(const auto& o : objects) {
                    sendList.push_back({o.rect.x, o.rect.y, o.rect.width, o.rect.height, o.label, o.prob});
                }
                send(client, sendList.data(), sendList.size() * sizeof(TransferBox), 0);
            }
        }
        
        printf("[NET] Session ended. Total frames: %lu\n", session_frames);
        close(client);
    }

    close(server_fd);
    return 0;
}