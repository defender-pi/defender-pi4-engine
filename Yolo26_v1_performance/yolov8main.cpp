// =============================================================================
// main.cpp — DEFENDER Wildlife Engine | YOLO NCNN TCP Server
// =============================================================================

#include <cstdio>
#include <cstring>
#include <cfloat>
#include <chrono>
#include <string>
#include <fstream>
#include <iostream>
#include <vector>
#include <algorithm>

#include "yoloV8.h"
#include "metrics_logger.h"

#include <opencv2/opencv.hpp>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>

// =============================================================================
// DEBUG LEVEL
// =============================================================================
#define DEBUG_LEVEL 2

#define DLOG1(fmt, ...) do { if(DEBUG_LEVEL >= 1) printf("[D1] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DLOG2(fmt, ...) do { if(DEBUG_LEVEL >= 2) printf("[D2] " fmt "\n", ##__VA_ARGS__); } while(0)

// =============================================================================
// CONFIG
// =============================================================================
static const char*  PARAM_FILE     = "model.ncnn.param";
static const char*  BIN_FILE       = "model.ncnn.bin";
static const int    TARGET_SIZE    = 416;
static const float  CONF_THRESHOLD = 0.70f;
static const float  NMS_THRESHOLD  = 0.45f;
static const int    SERVER_PORT    = 8888;

static const char* CLASS_NAMES[] = {
    "Buffalo",
    "Elephant",
    "Rhino",
    "Zebra"
};

static const int NUM_CLASSES = 4;

// =============================================================================
// METRICS LOGGER
// =============================================================================
MetricsLogger metrics;

// =============================================================================
// TRANSFER STRUCT
// =============================================================================
#pragma pack(push,1)
struct TransferBox
{
    float x;
    float y;
    float w;
    float h;
    int32_t label;
    float prob;
};
#pragma pack(pop)

// =============================================================================
// UTIL
// =============================================================================
static void print_section(const char* title)
{
    printf("\n============================================================\n");
    printf("  %s\n", title);
    printf("============================================================\n");
}

// =============================================================================
// STRUCT CHECK
// =============================================================================
static void check_struct_packing()
{
    print_section("STRUCT PACKING CHECK");

    printf("sizeof(TransferBox) = %zu\n", sizeof(TransferBox));

    if (sizeof(TransferBox) != 24)
        printf("[WARN] TransferBox size mismatch\n");
    else
        printf("[PASS] TransferBox size correct\n");
}

// =============================================================================
// CONFIG PRINT
// =============================================================================
static void print_config()
{
    print_section("CONFIG");

    printf("param_file  : %s\n", PARAM_FILE);
    printf("bin_file    : %s\n", BIN_FILE);
    printf("target_size : %d\n", TARGET_SIZE);
    printf("conf_thres  : %.2f\n", CONF_THRESHOLD);
    printf("nms_thres   : %.2f\n", NMS_THRESHOLD);
    printf("server_port : %d\n", SERVER_PORT);
}

// =============================================================================
// TEST MODE
// =============================================================================
static int run_test_image(YoloV8& yolov8, const char* path)
{
    print_section("TEST MODE");

    cv::Mat img = cv::imread(path);

    if (img.empty())
    {
        printf("cannot load image\n");
        return -1;
    }

    std::vector<Object> objects;

    auto t0 = std::chrono::high_resolution_clock::now();

    yolov8.detect(img, objects, CONF_THRESHOLD, NMS_THRESHOLD);

    auto t1 = std::chrono::high_resolution_clock::now();

    double ms =
        std::chrono::duration<double,std::milli>(t1-t0).count();

    printf("time %.2f ms (%.1f FPS)\n", ms, 1000.0/ms);

    for (size_t i=0;i<objects.size();i++)
    {
        const Object& o = objects[i];

        printf("[%zu] %s %.1f%%  x=%.0f y=%.0f w=%.0f h=%.0f\n",
               i,
               CLASS_NAMES[o.label],
               o.prob*100,
               o.rect.x,
               o.rect.y,
               o.rect.width,
               o.rect.height);
    }

    yolov8.draw(img, objects);

    cv::imwrite("/dev/shm/test_result.jpg", img);

    return 0;
}

// =============================================================================
// MAIN
// =============================================================================
int main(int argc, char** argv)
{
    printf("\nDEFENDER Wildlife Engine\n");

    check_struct_packing();
    print_config();

    // -------------------------------------------------------------------------
    // LOAD MODEL
    // -------------------------------------------------------------------------
    print_section("MODEL LOAD");

    YoloV8 yolov8;

    auto t0 = std::chrono::high_resolution_clock::now();

    if (yolov8.load(PARAM_FILE, BIN_FILE, TARGET_SIZE) != 0)
    {
        printf("model load failed\n");
        return -1;
    }

    auto t1 = std::chrono::high_resolution_clock::now();

    double load_ms =
        std::chrono::duration<double,std::milli>(t1-t0).count();

    printf("model loaded in %.1f ms\n", load_ms);

    // -------------------------------------------------------------------------
    // ARCHITECTURE METRICS
    // -------------------------------------------------------------------------
    metrics.capture_model(
        yolov8.get_net().layers(),
        yolov8.get_net().blobs()
    );

    print_section("MODEL ARCHITECTURE");

    printf("layers    : %d\n", metrics.model.layers);
    printf("blobs     : %d\n", metrics.model.blobs);
    printf("conv      : %d\n", metrics.model.conv);
    printf("depthwise : %d\n", metrics.model.depthwise);
    printf("matmul    : %d\n", metrics.model.matmul);

    // -------------------------------------------------------------------------
    // TEST MODE
    // -------------------------------------------------------------------------
    if (argc >= 3 && strcmp(argv[1],"--test")==0)
        return run_test_image(yolov8, argv[2]);

    // -------------------------------------------------------------------------
    // SERVER SETUP
    // -------------------------------------------------------------------------
    print_section("TCP SERVER");

    int server_fd = socket(AF_INET, SOCK_STREAM, 0);

    sockaddr_in addr;

    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = INADDR_ANY;
    addr.sin_port = htons(SERVER_PORT);

    bind(server_fd,(sockaddr*)&addr,sizeof(addr));

    listen(server_fd,1);

    printf("listening on port %d\n",SERVER_PORT);

    std::vector<uchar> img_buffer;
    cv::Mat frame;
    std::vector<Object> objects;

    uint64_t global_frame_id = 0;

    while(true)
    {
        int client =
            accept(server_fd,nullptr,nullptr);

        printf("client connected\n");

        uint64_t session_frames=0;
        double session_total=0;
        double session_min=DBL_MAX;
        double session_max=0;

        while(true)
        {
            uint32_t size;

            int r =
                recv(client,&size,sizeof(size),MSG_WAITALL);

            if(r<=0) break;

            img_buffer.resize(size);

            recv(client,img_buffer.data(),size,MSG_WAITALL);

            frame =
                cv::imdecode(img_buffer,cv::IMREAD_COLOR);

            if(frame.empty()) continue;

            global_frame_id++;
            session_frames++;

            objects.clear();

            auto t0 = std::chrono::high_resolution_clock::now();

            yolov8.detect(frame,objects,CONF_THRESHOLD,NMS_THRESHOLD);

            auto t1 = std::chrono::high_resolution_clock::now();

            double inf_ms =
                std::chrono::duration<double,std::milli>(t1-t0).count();

            metrics.update(inf_ms, objects.size());

            session_total+=inf_ms;

            session_min=std::min(session_min,inf_ms);
            session_max=std::max(session_max,inf_ms);

            printf("[F%06lu] %.1f ms | %zu det\n",
                   global_frame_id,
                   inf_ms,
                   objects.size());

            // -----------------------------------------------------------------
            // SYSTEM STATS
            // -----------------------------------------------------------------
            if(session_frames%50==0)
            {
                double avg=session_total/session_frames;

                printf("[STATS] avg=%.1fms fps=%.1f\n",
                       avg,1000.0/avg);

                auto sys = metrics.read_system();

                printf("[SYS] temp=%.1fC ram=%.1fMB\n",
                       sys.temperature,
                       sys.ram_used_mb);
            }

            // -----------------------------------------------------------------
            // SEND BACK RESULTS
            // -----------------------------------------------------------------
            int32_t count = objects.size();

            send(client,&count,sizeof(count),0);

            if(count>0)
            {
                std::vector<TransferBox> sendList;

                for(auto& o:objects)
                {
                    sendList.push_back({
                        o.rect.x,
                        o.rect.y,
                        o.rect.width,
                        o.rect.height,
                        o.label,
                        o.prob
                    });
                }

                send(client,
                     sendList.data(),
                     sendList.size()*sizeof(TransferBox),
                     0);
            }

        }

        if(session_frames>0)
        {
            double avg=session_total/session_frames;

            print_section("SESSION SUMMARY");

            printf("frames : %lu\n",session_frames);
            printf("avg    : %.2f ms\n",avg);
            printf("min    : %.2f ms\n",session_min);
            printf("max    : %.2f ms\n",session_max);

            metrics.write_json("/dev/shm/run_metrics.json");

            printf("metrics saved: /dev/shm/run_metrics.json\n");
        }

        close(client);
    }

    close(server_fd);

    return 0;
}