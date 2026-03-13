// // Tencent is pleased to support the open source community by making ncnn available.
// //
// // Copyright (C) 2020 THL A29 Limited, a Tencent company. All rights reserved.
// //
// // Licensed under the BSD 3-Clause License (the "License"); you may not use this file except
// // in compliance with the License. You may obtain a copy of the License at
// //
// // https://opensource.org/licenses/BSD-3-Clause
// //
// // Unless required by applicable law or agreed to in writing, software distributed
// // under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR
// // CONDITIONS OF ANY KIND, either express or implied. See the License for the
// // specific language governing permissions and limitations under the License.

// //modified 1-14-2023 Q-engineering

// #include "yoloV8.h"

// #include <opencv2/core/core.hpp>
// #include <opencv2/highgui/highgui.hpp>
// #include <opencv2/imgproc/imgproc.hpp>
// #include <iostream>
// #include <stdio.h>
// #include <vector>

// YoloV8 yolov8;
// int target_size = 640; //416; //320;  must be divisible by 32.

// int main(int argc, char** argv)
// {
//     const char* imagepath = argv[1];

//     if (argc != 2)
//     {
//         fprintf(stderr, "Usage: %s [imagepath]\n", argv[0]);
//         return -1;
//     }

//     cv::Mat m = cv::imread(imagepath, 1);
//     if (m.empty())
//     {
//         fprintf(stderr, "cv::imread %s failed\n", imagepath);
//         return -1;
//     }

//     yolov8.load(target_size);       //load model (once) see yoloyV8.cpp line 246

//     std::vector<Object> objects;
//     yolov8.detect(m, objects);      //recognize the objects
//     yolov8.draw(m, objects);        //show the outcome

//   //  cv::imshow("RPi4 - 1.95 GHz - 2 GB ram",m);

// 	cv::imwrite("result.jpg",m);
// 	fprintf(stderr, "Success! Image saved to result.jpg\n");
//     // cv::waitKey(0);

//     return 0;
// }


// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>

// // Data structure for the response
// struct TransferBox {
//     float x, y, w, h;
//     int label;
//     float prob;
// };

// YoloV8 yolov8;
// // 320 is the sweet spot for Wi-Fi/Tailscale speed vs accuracy
// int target_size = 320; 

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // Create Socket
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
    
//     // Force reuse of port 8888 (prevents "Address already in use" errors)
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY; // Listen on TAILSCALE and LOCAL IP
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }
    
//     listen(server_fd, 1);

//     printf("Pi (100.122.74.118) is listening on Port 8888...\n");
    
//     // Accept connection
//     new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//     printf("Laptop connected!\n");

//     yolov8.load(target_size);

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     while(true) 
//     {
//         // 1. Receive Image Size
//         uint32_t netSize = 0;
//         int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
//         if (valread <= 0) break; 

//         // 2. Receive Image Data
//         img_buffer.resize(netSize);
//         uint32_t bytesReceived = 0;
//         while(bytesReceived < netSize) {
//             int r = recv(new_socket, img_buffer.data() + bytesReceived, netSize - bytesReceived, 0);
//             if(r <= 0) break;
//             bytesReceived += r;
//         }

//         // 3. Decode & Detect
//         frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//         if (frame.empty()) continue;

//         yolov8.detect(frame, objects);

//         // 4. Send Results
//         int objCount = objects.size();
//         send(new_socket, &objCount, sizeof(int), 0);

//         if (objCount > 0) {
//             std::vector<TransferBox> transferList;
//             for (const auto& obj : objects) {
//                 TransferBox tb;
//                 tb.x = obj.rect.x;
//                 tb.y = obj.rect.y;
//                 tb.w = obj.rect.width;
//                 tb.h = obj.rect.height;
//                 tb.label = obj.label;
//                 tb.prob = obj.prob;
//                 transferList.push_back(tb);
//             }
//             send(new_socket, transferList.data(), transferList.size() * sizeof(TransferBox), 0);
//         }
//     }

//     close(new_socket);
//     close(server_fd);
//     return 0;
// }


// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream> // <--- NEW: NEEDED FOR FILE SAVING

// // Data structure for the response
// struct TransferBox {
//     float x, y, w, h;
//     int label;
//     float prob;
// };

// YoloV8 yolov8;
// int target_size = 320; 

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // Create Socket
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY; 
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }
    
//     listen(server_fd, 1);
//     printf("Pi Engine Listening on Port 8888...\n");
    
//     new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//     printf("Client Connected!\n");

//     yolov8.load(target_size);

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     while(true) 
//     {
//         // 1. Receive Image Size
//         uint32_t netSize = 0;
//         int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
//         if (valread <= 0) break; 

//         // 2. Receive Image Data
//         img_buffer.resize(netSize);
//         uint32_t bytesReceived = 0;
//         while(bytesReceived < netSize) {
//             int r = recv(new_socket, img_buffer.data() + bytesReceived, netSize - bytesReceived, 0);
//             if(r <= 0) break;
//             bytesReceived += r;
//         }

//         // --- NEW PART 1: SAVE RAW IMAGE FOR WEB ---
//         // This lets the Python Web Server see the image
//         std::ofstream jpgFile("/dev/shm/stream.jpg", std::ios::binary);
//         jpgFile.write((char*)img_buffer.data(), img_buffer.size());
//         jpgFile.close();
//         // ------------------------------------------

//         // 3. Decode & Detect
//         frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//         if (frame.empty()) continue;

//         yolov8.detect(frame, objects);

//         // --- NEW PART 2: SAVE DATA FOR WEB ---
//         // This lets the Javascript know where to draw the boxes
//         std::ofstream jsonFile("/dev/shm/data.json");
//         jsonFile << "[";
//         for (size_t i = 0; i < objects.size(); ++i) {
//             jsonFile << "{\"x\":" << objects[i].rect.x 
//                      << ",\"y\":" << objects[i].rect.y 
//                      << ",\"w\":" << objects[i].rect.width 
//                      << ",\"h\":" << objects[i].rect.height 
//                      << ",\"label\":" << objects[i].label 
//                      << ",\"prob\":" << objects[i].prob << "}";
//             if (i < objects.size() - 1) jsonFile << ",";
//         }
//         jsonFile << "]";
//         jsonFile.close();
//         // -------------------------------------

//         // 4. Send Results Back to ESP32 (Original Logic)
//         int objCount = objects.size();
//         send(new_socket, &objCount, sizeof(int), 0);

//         if (objCount > 0) {
//             std::vector<TransferBox> transferList;
//             for (const auto& obj : objects) {
//                 TransferBox tb;
//                 tb.x = obj.rect.x;
//                 tb.y = obj.rect.y;
//                 tb.w = obj.rect.width;
//                 tb.h = obj.rect.height;
//                 tb.label = obj.label;
//                 tb.prob = obj.prob;
//                 transferList.push_back(tb);
//             }
//             send(new_socket, transferList.data(), transferList.size() * sizeof(TransferBox), 0);
//         }
//     }

//     close(new_socket);
//     close(server_fd);
//     return 0;
// }



// testing --------------------

// #include "yoloV8.h"
// #include <opencv2/opencv.hpp>
// #include <vector>
// #include <sys/socket.h>
// #include <arpa/inet.h>
// #include <unistd.h>
// #include <fstream> 

// // Data structure for the response
// struct TransferBox {
//     float x, y, w, h;
//     int label;
//     float prob;
// };

// YoloV8 yolov8;
// int target_size = 640; 

// int main()
// {
//     int server_fd, new_socket;
//     struct sockaddr_in address;
//     int opt = 1;
//     int addrlen = sizeof(address);

//     // Create Socket
//     server_fd = socket(AF_INET, SOCK_STREAM, 0);
//     setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));
    
//     address.sin_family = AF_INET;
//     address.sin_addr.s_addr = INADDR_ANY; 
//     address.sin_port = htons(8888);

//     if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
//         perror("Bind failed");
//         return -1;
//     }
    
//     listen(server_fd, 1);
//     printf("DEFENDER Pi Engine Listening on Port 8888...\n");
    
//     new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//     printf("Client Connected!\n");

//     // --- UPDATED FOR YOUR CUSTOM MODEL ---
//     // Using the filenames currently in your YoloV8_testing folder
//     const char* param_file = "yolov8.param";
//     const char* bin_file = "yolov8.bin";

//     printf("Loading Custom Model: %s\n", param_file);
    
//     // Most YoloV8-ncnn wrappers use this signature:
//     if (yolov8.load(param_file, bin_file, target_size) != 0) {
//         fprintf(stderr, "Failed to load model %s or %s\n", param_file, bin_file);
//         return -1;
//     }
//     // --------------------------------------

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     while(true) 
//     {
//         // 1. Receive Image Size
//         uint32_t netSize = 0;
//         int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
//         if (valread <= 0) break; 

//         // 2. Receive Image Data
//         img_buffer.resize(netSize);
//         uint32_t bytesReceived = 0;
//         while(bytesReceived < netSize) {
//             int r = recv(new_socket, img_buffer.data() + bytesReceived, netSize - bytesReceived, 0);
//             if(r <= 0) break;
//             bytesReceived += r;
//         }

//         // --- SAVE RAW IMAGE FOR WEB ---
//         std::ofstream jpgFile("/dev/shm/stream.jpg", std::ios::binary);
//         jpgFile.write((char*)img_buffer.data(), img_buffer.size());
//         jpgFile.close();

//         // 3. Decode & Detect
//         frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//         if (frame.empty()) continue;

//         yolov8.detect(frame, objects);

//         // --- SAVE DATA FOR WEB INTERFACE ---
//         std::ofstream jsonFile("/dev/shm/data.json");
//         jsonFile << "[";
//         for (size_t i = 0; i < objects.size(); ++i) {
//             jsonFile << "{\"x\":" << objects[i].rect.x 
//                      << ",\"y\":" << objects[i].rect.y 
//                      << ",\"w\":" << objects[i].rect.width 
//                      << ",\"h\":" << objects[i].rect.height 
//                      << ",\"label\":" << (int)objects[i].label 
//                      << ",\"prob\":" << objects[i].prob << "}";
//             if (i < objects.size() - 1) jsonFile << ",";
//         }
//         jsonFile << "]";
//         jsonFile.close();

//         // 4. Send Results Back to ESP32
//         int objCount = objects.size();
//         send(new_socket, &objCount, sizeof(int), 0);

//         if (objCount > 0) {
//             std::vector<TransferBox> transferList;
//             for (const auto& obj : objects) {
//                 TransferBox tb;
//                 tb.x = obj.rect.x;
//                 tb.y = obj.rect.y;
//                 tb.w = obj.rect.width;
//                 tb.h = obj.rect.height;
//                 tb.label = (int)obj.label;
//                 tb.prob = obj.prob;
//                 transferList.push_back(tb);
//             }
//             send(new_socket, transferList.data(), transferList.size() * sizeof(TransferBox), 0);
//         }
//     }

//     close(new_socket);
//     close(server_fd);
//     return 0;
// }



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

// // IMPORTANT: match training resolution
// int target_size = 320;

// // confidence + NMS tuning for your dataset
// float conf_threshold = 0.35f;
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

//     listen(server_fd, 1);
//     printf("Wildlife Detection Engine Running on Port 8888...\n");

//     new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
//     printf("Client Connected\n");

//     // YOUR MODEL FILES
//     const char* param_file = "/home/defender/YoloV8_testing/custom_yolov8.param";
//     const char* bin_file   = "/home/defender/YoloV8_testing/custom_yolov8.bin";

//     printf("Loading Model...\n");

//     if (yolov8.load(param_file, bin_file, target_size) != 0) {
//         fprintf(stderr, "Model load failed\n");
//         return -1;
//     }

//     printf("Model Loaded Successfully\n");

//     std::vector<uchar> img_buffer;
//     cv::Mat frame;
//     std::vector<Object> objects;

//     while(true)
//     {
//         uint32_t netSize = 0;
//         int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
//         if (valread <= 0) break;

//         img_buffer.resize(netSize);

//         uint32_t received = 0;
//         while(received < netSize) {
//             int r = recv(new_socket, img_buffer.data()+received, netSize-received, 0);
//             if(r <= 0) break;
//             received += r;
//         }

//         frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
//         if (frame.empty()) continue;

//         objects.clear();

//         // DETECT
//         yolov8.detect(frame, objects, conf_threshold, nms_threshold);

//         // Save frame for web viewer (fast RAM disk)
//         std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
//         jpg.write((char*)img_buffer.data(), img_buffer.size());
//         jpg.close();

//         // Save detection JSON
//         std::ofstream json("/dev/shm/data.json");
//         json << "[";
//         for(size_t i=0;i<objects.size();i++)
//         {
//             json << "{"
//                  << "\"x\":"<<objects[i].rect.x<<","
//                  << "\"y\":"<<objects[i].rect.y<<","
//                  << "\"w\":"<<objects[i].rect.width<<","
//                  << "\"h\":"<<objects[i].rect.height<<","
//                  << "\"label\":"<<(int)objects[i].label<<","
//                  << "\"prob\":"<<objects[i].prob
//                  << "}";

//             if(i<objects.size()-1) json<<",";
//         }
//         json<<"]";
//         json.close();

//         // send result count
//         int count = objects.size();
//         send(new_socket, &count, sizeof(int), 0);

//         if(count>0)
//         {
//             std::vector<TransferBox> sendList;
//             for(const auto& obj:objects)
//             {
//                 sendList.push_back({
//                     obj.rect.x,
//                     obj.rect.y,
//                     obj.rect.width,
//                     obj.rect.height,
//                     (int)obj.label,
//                     obj.prob
//                 });
//             }

//             send(new_socket, sendList.data(), sendList.size()*sizeof(TransferBox),0);
//         }
//     }

//     close(new_socket);
//     close(server_fd);
//     return 0;
// }


#include "yoloV8.h"
#include <opencv2/opencv.hpp>
#include <vector>
#include <sys/socket.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <fstream>

struct TransferBox {
    float x, y, w, h;
    int label;
    float prob;
};

YoloV8 yolov8;

// IMPORTANT: match training resolution to the Custom Model
int target_size = 640;

// confidence + NMS tuning for your dataset
float conf_threshold = 0.35f;
float nms_threshold  = 0.45f;

int main()
{
    int server_fd, new_socket;
    struct sockaddr_in address;
    int opt = 1;
    int addrlen = sizeof(address);

    // Create socket
    server_fd = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    address.sin_family = AF_INET;
    address.sin_addr.s_addr = INADDR_ANY;
    address.sin_port = htons(8888);

    if (bind(server_fd, (struct sockaddr *)&address, sizeof(address)) < 0) {
        perror("Bind failed");
        return -1;
    }

    // --- 1. LOAD MODEL FIRST (Before accepting connections) ---
    // YOUR MODEL FILES
    const char* param_file = "/home/defender/YoloV8_testing/custom_yolov8.param";
    const char* bin_file   = "/home/defender/YoloV8_testing/custom_yolov8.bin";

    printf("Loading Model...\n");

    if (yolov8.load(param_file, bin_file, target_size) != 0) {
        fprintf(stderr, "Model load failed\n");
        return -1;
    }

    printf("Model Loaded Successfully\n");
    // ----------------------------------------------------------

    listen(server_fd, 1);
    printf("DEFENDER Wildlife Engine Running on Port 8888...\n");

    std::vector<uchar> img_buffer;
    cv::Mat frame;
    std::vector<Object> objects;

    // --- 2. OUTER LOOP: Keeps the server alive forever ---
    while(true) 
    {
        new_socket = accept(server_fd, (struct sockaddr *)&address, (socklen_t*)&addrlen);
        printf("\n--- Client Connected ---\n");

        // --- 3. INNER LOOP: Processes video frames ---
        while(true)
        {
            uint32_t netSize = 0;
            int valread = recv(new_socket, &netSize, sizeof(netSize), MSG_WAITALL);
            
            // Disconnect gracefully if client drops
            if (valread <= 0) {
                printf("Client disconnected gracefully.\n");
                break;
            }

            // --- CRITICAL SAFETY CHECK ---
            // Prevent malloc crash if garbage data is sent over port 8888
            if (netSize == 0 || netSize > 5000000) { 
                printf("FATAL ERROR: Invalid netSize received: %u bytes.\n", netSize);
                printf("Dropping connection to protect memory.\n");
                break; 
            }

            img_buffer.resize(netSize);

            uint32_t received = 0;
            while(received < netSize) {
                int r = recv(new_socket, img_buffer.data()+received, netSize-received, 0);
                if(r <= 0) break;
                received += r;
            }

            frame = cv::imdecode(img_buffer, cv::IMREAD_COLOR);
            if (frame.empty()) continue;

            objects.clear();

            // DETECT
            yolov8.detect(frame, objects, conf_threshold, nms_threshold);

            // Save frame for web viewer (fast RAM disk)
            std::ofstream jpg("/dev/shm/frame.jpg", std::ios::binary);
            jpg.write((char*)img_buffer.data(), img_buffer.size());
            jpg.close();

            // Save detection JSON
            std::ofstream json("/dev/shm/data.json");
            json << "[";
            for(size_t i=0;i<objects.size();i++)
            {
                json << "{"
                     << "\"x\":"<<objects[i].rect.x<<","
                     << "\"y\":"<<objects[i].rect.y<<","
                     << "\"w\":"<<objects[i].rect.width<<","
                     << "\"h\":"<<objects[i].rect.height<<","
                     << "\"label\":"<<(int)objects[i].label<<","
                     << "\"prob\":"<<objects[i].prob
                     << "}";

                if(i<objects.size()-1) json<<",";
            }
            json<<"]";
            json.close();

            // send result count
            int count = objects.size();
            send(new_socket, &count, sizeof(int), 0);

            if(count>0)
            {
                std::vector<TransferBox> sendList;
                for(const auto& obj:objects)
                {
                    sendList.push_back({
                        obj.rect.x,
                        obj.rect.y,
                        obj.rect.width,
                        obj.rect.height,
                        (int)obj.label,
                        obj.prob
                    });
                }

                send(new_socket, sendList.data(), sendList.size()*sizeof(TransferBox),0);
            }
        }
        
        // Clean up socket before waiting for a new connection
        close(new_socket);
        printf("Waiting for next connection...\n");
    }

    close(server_fd);
    return 0;
}