// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream>

// struct TransferBox {
//     float x, y, w, h;
//     int label;
//     float prob;
// };

// YoloV8 yolov8;

// // IMPORTANT: match training resolution to the Custom Model
// int target_size = 416;

// // confidence + NMS tuning for your dataset
// float conf_threshold = 0.50f;
// float nms_threshold  = 0.45f;

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // Create socket
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY;
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }

//     // --- 1. LOAD MODEL FIRST (Before accepting connections) ---
//     // YOUR MODEL FILES
//     const char* param_file = "model.ncnn.param";
//     const char* bin_file   = "model.ncnn.bin";

//     printf("Loading Model...\n");

//     if (yolov8.load(param_file, bin_file, target_size) != 0) {
//         fprintf(stderr, "Model load failed\n");
//         return -1;
//     }

//     printf("Model Loaded Successfully\n");
//     // ----------------------------------------------------------

//     listen(server_fd, 1);
//     printf("DEFENDER Wildlife Engine Running on Port 8888...\n");

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     // --- 2. OUTER LOOP: Keeps the server alive forever ---
//     while(true) 
//     {
//         new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//         printf("\n--- Client Connected ---\n");

//         // --- 3. INNER LOOP: Processes video frames ---
//         while(true)
//         {
//             uint32_t netSize = 0;
//             int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
//             // Disconnect gracefully if client drops
//             if (valread <= 0) {
//                 printf("Client disconnected gracefully.\n");
//                 break;
//             }

//             // --- CRITICAL SAFETY CHECK ---
//             if (netSize == 0 || netSize > 5000000) { 
//                 printf("FATAL ERROR: Invalid netSize received: %u bytes.\n", netSize);
//                 printf("Dropping connection to protect memory.\n");
//                 break; 
//             }

//             // --- INJECTED DEBUG 1 ---
//             printf("DEBUG: Receiving image of size %u bytes...\n", netSize);
            
//             img_buffer.resize(netSize);

//             uint32_t received = 0;
//             while(received < netSize) {
//                 int r = recv(new_socket, img_buffer.data()+received, netSize-received, 0);
//                 if(r <= 0) break;
//                 received += r;
//             }

//             // --- INJECTED DEBUG 2 ---
//             printf("DEBUG: Decoding image...\n");
//             frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//             if (frame.empty()) continue;

//             objects.clear();

//             // --- INJECTED DEBUG 3 ---
//             printf("DEBUG: Running NCNN detect...\n");
            
//             // DETECT
//             yolov8.detect(frame, objects, conf_threshold, nms_threshold);

//             // --- INJECTED DEBUG 4 ---
//             printf("DEBUG: Detection finished, saving frames and sending data...\n");

//             // Save frame for web viewer (fast RAM disk)
//             std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
//             jpg.write((char*)img_buffer.data(), img_buffer.size());
//             jpg.close();

//             // Save detection JSON
//             std::ofstream json("/dev/shm/data.json");
//             json << "[";
//             for(size_t i=0;i<objects.size();i++)
//             {
//                 json << "{"
//                      << "\"x\":"<<objects[i].rect.x<<","
//                      << "\"y\":"<<objects[i].rect.y<<","
//                      << "\"w\":"<<objects[i].rect.width<<","
//                      << "\"h\":"<<objects[i].rect.height<<","
//                      << "\"label\":"<<(int)objects[i].label<<","
//                      << "\"prob\":"<<objects[i].prob
//                      << "}";

//                 if(i<objects.size()-1) json<<",";
//             }
//             json<<"]";
//             json.close();

//             // send result count
//             int count = objects.size();
//             send(new_socket, &count, sizeof(int), 0);

//             if(count>0)
//             {
//                 std::vector<TransferBox> sendList;
//                 for(const auto& obj:objects)
//                 {
//                     sendList.push_back({
//                         obj.rect.x,
//                         obj.rect.y,
//                         obj.rect.width,
//                         obj.rect.height,
//                         (int)obj.label,
//                         obj.prob
//                     });
//                 }

//                 send(new_socket, sendList.data(), sendList.size()*sizeof(TransferBox),0);
//             }
//         }
        
//         // Clean up socket before waiting for a new connection
//         close(new_socket);
//         printf("Waiting for next connection...\n");
//     }

//     close(server_fd);
//     return 0;
// }

// ------------------------------------------------------------------------

// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream>
// #include <iostream>

// // Force the struct to be exactly 24 bytes to match Python's '<ffffif'
// #pragma pack(push, 1)
// struct TransferBox {
//     float x, y, w, h;
//     int32_t label;
//     float prob;
// };
// #pragma pack(pop)

// // Match the Python TARGET_SIZE
// int target_size = 224; 
// float conf_threshold = 0.50f;
// float nms_threshold  = 0.45f;

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // --- 1. SETUP TCP SERVER ---
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY;
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }

//     // --- 2. LOAD YOLO MODEL ---
//     YoloV8 yolov8;
//     std::cout << "Loading Model...\n";
//     if (yolov8.load("model.ncnn.param", "model.ncnn.bin", target_size) != 0) {
//         std::cerr << "Model load failed\n";
//         return -1;
//     }
//     std::cout << "Model Loaded Successfully\n";

//     listen(server_fd, 1);
//     std::cout << "DEFENDER Pi Engine Running on Port 8888...\n";

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     // --- 3. SERVER LOOP ---
//     while(true) 
//     {
//         new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//         std::cout << "\n--- Laptop Connected! ---\n";

//         while(true)
//         {
//             // Read incoming frame size from Laptop
//             uint32_t netSize = 0;
//             int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
//             if (valread <= 0 || netSize == 0 || netSize > 5000000) {
//                 std::cout << "Connection dropped or invalid frame size.\n";
//                 break; 
//             }

//             // Receive the JPEG bytes
//             img_buffer.resize(netSize);
//             uint32_t received = 0;
//             while(received < netSize) {
//                 int r = recv(new_socket, img_buffer.data() + received, netSize - received, 0);
//                 if(r <= 0) break;
//                 received += r;
//             }

//             // Decode and run Inference
//             frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//             if (frame.empty()) continue;

//             objects.clear();
//             yolov8.detect(frame, objects, conf_threshold, nms_threshold);

//             // --- 4. SEND DATA BACK TO LAPTOP ---
//             int32_t count = objects.size();
//             send(new_socket, &count, sizeof(int32_t), 0);

//             if(count > 0) {
//                 std::vector<TransferBox> sendList;
//                 for(const auto& obj : objects) {
//                     sendList.push_back({obj.rect.x, obj.rect.y, obj.rect.width, obj.rect.height, obj.label, obj.prob});
//                 }
//                 send(new_socket, sendList.data(), sendList.size() * sizeof(TransferBox), 0);
//             }

//             // --- 5. SAVE DATA FOR WEB SERVER ---
//             // Because the laptop already compressed the frame, we can just dump the raw bytes 
//             // straight to the RAM disk! This saves the Pi from having to re-encode it.
//             std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
//             jpg.write((char*)img_buffer.data(), img_buffer.size());
//             jpg.close();

//             // Save JSON for web canvas overlay
//             std::ofstream json("/dev/shm/data.json");
//             json << "[";
//             for(size_t i = 0; i < objects.size(); i++) {
//                 json << "{"
//                      << "\"x\":" << objects[i].rect.x << ","
//                      << "\"y\":" << objects[i].rect.y << ","
//                      << "\"w\":" << objects[i].rect.width << ","
//                      << "\"h\":" << objects[i].rect.height << ","
//                      << "\"label\":" << objects[i].label << ","
//                      << "\"prob\":" << objects[i].prob
//                      << "}";
//                 if(i < objects.size() - 1) json << ",";
//             }
//             json << "]";
//             json.close();
//         }
        
//         close(new_socket);
//         std::cout << "Waiting for Laptop to reconnect...\n";
//     }

//     close(server_fd);
//     return 0;
// }

// ------------------------------------------------------------------------------

// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream>
// #include <iostream>

// // Force the struct to be exactly 24 bytes to match Python's '<ffffif'
// #pragma pack(push, 1)
// struct TransferBox {
//     float x, y, w, h;
//     int32_t label;
//     float prob;
// };
// #pragma pack(pop)

// // FIXED: Restored to 416 to match your model's actual exported tensor shape (h: 3549)
// int target_size = 416; 
// float conf_threshold = 0.50f;
// float nms_threshold  = 0.45f;

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // --- 1. SETUP TCP SERVER ---
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY;
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }

//     // --- 2. LOAD YOLO MODEL ---
//     YoloV8 yolov8;
//     std::cout << "Loading Model...\n";
//     if (yolov8.load("model.ncnn.param", "model.ncnn.bin", target_size) != 0) {
//         std::cerr << "Model load failed\n";
//         return -1;
//     }
//     std::cout << "Model Loaded Successfully\n";

//     listen(server_fd, 1);
//     std::cout << "DEFENDER Pi Engine Running on Port 8888...\n";

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     // --- 3. SERVER LOOP ---
//     while(true) 
//     {
//         new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//         std::cout << "\n--- Laptop Connected! ---\n";

//         while(true)
//         {
//             // Read incoming frame size from Laptop
//             uint32_t netSize = 0;
//             int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
//             if (valread <= 0 || netSize == 0 || netSize > 5000000) {
//                 std::cout << "Connection dropped or invalid frame size.\n";
//                 break; 
//             }

//             // Receive the JPEG bytes
//             img_buffer.resize(netSize);
//             uint32_t received = 0;
//             while(received < netSize) {
//                 int r = recv(new_socket, img_buffer.data() + received, netSize - received, 0);
//                 if(r <= 0) break;
//                 received += r;
//             }

//             // Decode and run Inference
//             frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//             if (frame.empty()) continue;

//             objects.clear();
//             yolov8.detect(frame, objects, conf_threshold, nms_threshold);

//             // --- 4. SEND DATA BACK TO LAPTOP ---
//             int32_t count = objects.size();
//             send(new_socket, &count, sizeof(int32_t), 0);

//             if(count > 0) {
//                 std::vector<TransferBox> sendList;
//                 for(const auto& obj : objects) {
//                     sendList.push_back({obj.rect.x, obj.rect.y, obj.rect.width, obj.rect.height, obj.label, obj.prob});
//                 }
//                 send(new_socket, sendList.data(), sendList.size() * sizeof(TransferBox), 0);
//             }

//             // --- 5. SAVE DATA FOR WEB SERVER ---
//             std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
//             jpg.write((char*)img_buffer.data(), img_buffer.size());
//             jpg.close();

//             // Save JSON for web canvas overlay
//             std::ofstream json("/dev/shm/data.json");
//             json << "[";
//             for(size_t i = 0; i < objects.size(); i++) {
//                 json << "{"
//                      << "\"x\":" << objects[i].rect.x << ","
//                      << "\"y\":" << objects[i].rect.y << ","
//                      << "\"w\":" << objects[i].rect.width << ","
//                      << "\"h\":" << objects[i].rect.height << ","
//                      << "\"label\":" << objects[i].label << ","
//                      << "\"prob\":" << objects[i].prob
//                      << "}";
//                 if(i < objects.size() - 1) json << ",";
//             }
//             json << "]";
//             json.close();
//         }
        
//         close(new_socket);
//         std::cout << "Waiting for Laptop to reconnect...\n";
//     }

//     close(server_fd);
//     return 0;
// }


// ---------------------------------------- PI 4 WORKING CODE BELOW NO VULKAN , OPTIMISED MAX 5 FPS 

// #include <cstdio>
// #include <chrono>
// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream>
// #include <iostream>

// // Force the struct to be exactly 24 bytes to match Python's '<ffffif'
// #pragma pack(push, 1)
// struct TransferBox {
//     float x, y, w, h;
//     int32_t label;
//     float prob;
// };
// #pragma pack(pop)

// // FIXED: Restored to 416 to match your model's actual exported tensor shape (h: 3549)
// int target_size = 416; 
// float conf_threshold = 0.50f;
// float nms_threshold  = 0.45f;

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // --- 1. SETUP TCP SERVER ---
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY;
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }

//     // --- 2. LOAD YOLO MODEL ---
//     YoloV8 yolov8;
//     std::cout << "Loading Model...\n";
//     if (yolov8.load("model.ncnn.param", "model.ncnn.bin", target_size) != 0) {
//         std::cerr << "Model load failed\n";
//         return -1;
//     }
//     std::cout << "Model Loaded Successfully\n";

//     listen(server_fd, 1);
//     std::cout << "DEFENDER Pi Engine Running on Port 8888...\n";

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;
//     uint64_t frame_id = 0; 

//     // --- 3. SERVER LOOP ---
//     while(true) 
//     {
//         new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//         std::cout << "\n--- Laptop Connected! ---\n";

//         while(true)
//         {
//             // Read incoming frame size from Laptop
//             uint32_t netSize = 0;
//             int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
//             if (valread <= 0 || netSize == 0 || netSize > 5000000) {
//                 std::cout << "Connection dropped or invalid frame size.\n";
//                 break; 
//             }

//             // Receive the JPEG bytes
//             img_buffer.resize(netSize);
//             uint32_t received = 0;
//             while(received < netSize) {
//                 int r = recv(new_socket, img_buffer.data() + received, netSize - received, 0);
//                 if(r <= 0) break;
//                 received += r;
//             }

//             // Decode and run Inference
//             frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//             if (frame.empty()) continue;

//             objects.clear();
//             yolov8.detect(frame, objects, conf_threshold, nms_threshold);

//             // --- 4. SEND DATA BACK TO LAPTOP ---
//             int32_t count = objects.size();
//             send(new_socket, &count, sizeof(int32_t), 0);

//             if(count > 0) {
//                 std::vector<TransferBox> sendList;
//                 for(const auto& obj : objects) {
//                     sendList.push_back({obj.rect.x, obj.rect.y, obj.rect.width, obj.rect.height, obj.label, obj.prob});
//                 }
//                 send(new_socket, sendList.data(), sendList.size() * sizeof(TransferBox), 0);
//             }

// //             // --- 5. SAVE DATA FOR WEB SERVER ---
// //             std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
// //             jpg.write((char*)img_buffer.data(), img_buffer.size());
// //             jpg.close();

// //             // Save JSON for web canvas overlay
// //             frame_id++;

// // auto now = std::chrono::high_resolution_clock::now();
// // double timestamp = std::chrono::duration<double>(
// //     now.time_since_epoch()).count();

// // std::ofstream json("/dev/shm/data.json");
// // json << "{";
// // json << "\"frame_id\":" << frame_id << ",";
// // json << "\"timestamp\":" << timestamp << ",";
// // json << "\"boxes\":[";
// // for(size_t i = 0; i < objects.size(); i++) {
// //     json << "{"
// //          << "\"x\":" << objects[i].rect.x << ","
// //          << "\"y\":" << objects[i].rect.y << ","
// //          << "\"w\":" << objects[i].rect.width << ","
// //          << "\"h\":" << objects[i].rect.height << ","
// //          << "\"label\":" << objects[i].label << ","
// //          << "\"prob\":" << objects[i].prob
// //          << "}";
// //     if(i < objects.size() - 1) json << ",";
// // }
// // json << "]";
// // json << "}";
// // json.close();
// //         }
        
// //         close(new_socket);
// //         std::cout << "Waiting for Laptop to reconnect...\n";
// //     }

// //     close(server_fd);
// //     return 0;
// // }



//             // --- 5. SAVE DATA FOR WEB SERVER (ATOMIC WRITES) ---
            
//             // 1. Write the JPEG to a temporary file
//             std::ofstream jpg("/dev/shm/frame_tmp.jpg", std::ios::binary);
//             jpg.write((char*)img_buffer.data(), img_buffer.size());
//             jpg.close();
            
//             // Atomically swap it to the live file
//             std::rename("/dev/shm/frame_tmp.jpg", "/dev/shm/frame.jpg");

//             // Save JSON for web canvas overlay
//             frame_id++;

//             // auto now = std::chrono::high_resolution_clock::now(); 
//             auto now = std::chrono::system_clock::now();
//             double timestamp = std::chrono::duration<double>(
//                 now.time_since_epoch()).count();

//             // 2. Write the telemetry to a temporary file
//             std::ofstream json("/dev/shm/data_tmp.json");
//             json << "{";
//             json << "\"frame_id\":" << frame_id << ",";
//             json << "\"timestamp\":" << timestamp << ",";
//             json << "\"boxes\":[";
//             for(size_t i = 0; i < objects.size(); i++) {
//                 json << "{"
//                      << "\"x\":" << objects[i].rect.x << ","
//                      << "\"y\":" << objects[i].rect.y << ","
//                      << "\"w\":" << objects[i].rect.width << ","
//                      << "\"h\":" << objects[i].rect.height << ","
//                      << "\"label\":" << objects[i].label << ","
//                      << "\"prob\":" << objects[i].prob
//                      << "}";
//                 if(i < objects.size() - 1) json << ",";
//             }
//             json << "]";
//             json << "}";
//             json.close();
            
//             // Atomically swap the telemetry to the live file
//             std::rename("/dev/shm/data_tmp.json", "/dev/shm/data.json");
//         }
        
//         close(new_socket);
//         std::cout << "Waiting for Laptop to reconnect...\n";
//     }

//     close(server_fd);
//     return 0;
// }

// ---------------------------------------- PI 4 WORKING CODE ABOVE NO VULKAN , OPTIMISED MAX 5 FPS 



// NO VULKAN WSL MAX CONFIG 

#include <cstdio>
#include <chrono>
#include "yoloV8.h"
#include <opencv2/opencv.hpp>
#include <vector>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <fstream>
#include <iostream>

#pragma pack(push, 1)
struct TransferBox {
    float x, y, w, h;
    int32_t label;
    float prob;
};
#pragma pack(pop)

int target_size = 416; // Using your native training resolution
float conf_threshold = 0.50f;
float nms_threshold  = 0.45f;

int main()
{
    int server_fd, new_socket;
    struct sockaddr_in address;
    int opt = 1;
    int addrlen = sizeof(address);

    // --- 1. SETUP TCP SERVER ---
    server_fd = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    address.sin_family = AF_INET;
    address.sin_addr.s_addr = INADDR_ANY;
    address.sin_port = htons(8888);

    if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        perror("Bind failed");
        return -1;
    }

    // --- 2. LOAD YOLO MODEL ---
    YoloV8 yolov8;
    std::cout << "Loading Model...\n";
    if (yolov8.load("model.ncnn.param", "model.ncnn.bin", target_size) != 0) {
        std::cerr << "Model load failed\n";
        return -1;
    }
    std::cout << "Model Loaded Successfully\n";

    listen(server_fd, 1);
    std::cout << "DEFENDER WSL Inference Engine Running on Port 8888...\n";

    std::vector<uchar> img_buffer;
    cv::Mat frame;
    std::vector<Object> objects;
    uint64_t frame_id = 0; 

    // --- 3. SERVER LOOP ---
    while(true) 
    {
        new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
        std::cout << "\n--- Source Connected! ---\n";

        while(true)
        {
            uint32_t netSize = 0;
            int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
            if (valread <= 0 || netSize == 0 || netSize > 5000000) {
                std::cout << "Connection dropped or invalid frame size.\n";
                break; 
            }

            img_buffer.resize(netSize);
            uint32_t received = 0;
            while(received < netSize) {
                int r = recv(new_socket, img_buffer.data() + received, netSize - received, 0);
                if(r <= 0) break;
                received += r;
            }

            frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
            if (frame.empty()) continue;

            objects.clear();
            yolov8.detect(frame, objects, conf_threshold, nms_threshold);

            // --- 4. SEND DATA BACK ---
            int32_t count = objects.size();
            send(new_socket, &count, sizeof(int32_t), 0);

            if(count > 0) {
                std::vector<TransferBox> sendList;
                for(const auto& obj : objects) {
                    sendList.push_back({obj.rect.x, obj.rect.y, obj.rect.width, obj.rect.height, obj.label, obj.prob});
                }
                send(new_socket, sendList.data(), sendList.size() * sizeof(TransferBox), 0);
            }

            // --- 5. SAVE DATA FOR WEB SERVER (ATOMIC WRITES) ---
            std::ofstream jpg("/dev/shm/frame_tmp.jpg", std::ios::binary);
            jpg.write((char*)img_buffer.data(), img_buffer.size());
            jpg.close();
            
            std::rename("/dev/shm/frame_tmp.jpg", "/dev/shm/frame.jpg");

            frame_id++;
            auto now = std::chrono::system_clock::now();
            double timestamp = std::chrono::duration<double>(now.time_since_epoch()).count();

            std::ofstream json("/dev/shm/data_tmp.json");
            json << "{";
            json << "\"frame_id\":" << frame_id << ",";
            json << "\"timestamp\":" << timestamp << ",";
            json << "\"boxes\":[";
            for(size_t i = 0; i < objects.size(); i++) {
                json << "{"
                     << "\"x\":" << objects[i].rect.x << ","
                     << "\"y\":" << objects[i].rect.y << ","
                     << "\"w\":" << objects[i].rect.width << ","
                     << "\"h\":" << objects[i].rect.height << ","
                     << "\"label\":" << objects[i].label << ","
                     << "\"prob\":" << objects[i].prob
                     << "}";
                if(i < objects.size() - 1) json << ",";
            }
            json << "]";
            json << "}";
            json.close();
            
            std::rename("/dev/shm/data_tmp.json", "/dev/shm/data.json");
        }
        
        close(new_socket);
        std::cout << "Waiting for source to reconnect...\n";
    }

    close(server_fd);
    return 0;
}