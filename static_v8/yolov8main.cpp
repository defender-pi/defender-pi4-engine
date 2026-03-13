#include "yoloV8.h"

#include <opencv2/core/core.hpp>
#include <opencv2/highgui/highgui.hpp>
#include <opencv2/imgproc/imgproc.hpp>
#include <iostream>
#include <stdio.h>
#include <vector>

// IMPORTANT: Match training resolution to the Custom Wildlife Model
int target_size = 640; 

// Tuning for your dataset (Bumped to 0.50 to stop the 294 false positives!)
float conf_threshold = 0.50f;
float nms_threshold  = 0.45f;

int main(int argc, char** argv)
{
    // --- CRITICAL FIX ---
    // Declared INSIDE main() so NCNN can safely destroy its memory pool on exit
    YoloV8 yolov8;

    if (argc != 2)
    {
        fprintf(stderr, "Usage: %s [imagepath]\n", argv[0]);
        return -1;
    }

    const char* imagepath = argv[1];

    cv::Mat m = cv::imread(imagepath, 1);
    if (m.empty())
    {
        fprintf(stderr, "cv::imread %s failed\n", imagepath);
        return -1;
    }

    // --- YOUR CUSTOM MODEL FILES ---
    // Assumes these files are in your ~/static_v8 folder
    const char* param_file = "custom_yolov8.param";
    const char* bin_file   = "custom_yolov8.bin";

    fprintf(stderr, "Loading Custom Wildlife Model...\n");
    
    // Load model using the specific paths and 640 target size
    if (yolov8.load(param_file, bin_file, target_size) != 0) {
        fprintf(stderr, "Model load failed! Check if custom_yolov8.param/.bin exist.\n");
        return -1;
    }

    std::vector<Object> objects;
    fprintf(stderr, "Detecting...\n");

    // recognize the objects with your custom thresholds
    yolov8.detect(m, objects, conf_threshold, nms_threshold);      
    
    // draw the bounding boxes
    yolov8.draw(m, objects);        

    // save the outcome
    cv::imwrite("result.jpg", m);
    fprintf(stderr, "Success! Found %lu objects. Image saved to result.jpg\n", objects.size());

    return 0;
}