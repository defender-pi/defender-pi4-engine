// // Tencent is pleased to support the open source community by making ncnn available.
// //
// // Copyright (C) 2021 THL A29 Limited, a Tencent company. All rights reserved.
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
// #include <opencv2/imgproc/imgproc.hpp>



//     const char* class_names[] = {
//     "Buffalo",
//     "Elephant",
//     "Rhino",
//     "Zebra"
// };


// static float fast_exp(float x)
// {
//     union {
//         uint32_t i;
//         float f;
//     } v{};
//     v.i = (1 << 23) * (1.4426950409 * x + 126.93490512f);
//     return v.f;
// }

// static float sigmoid(float x)
// {
//     return 1.0f / (1.0f + fast_exp(-x));
// }
// static float intersection_area(const Object& a, const Object& b)
// {
//     cv::Rect_<float> inter = a.rect & b.rect;
//     return inter.area();
// }

// static void qsort_descent_inplace(std::vector<Object>& faceobjects, int left, int right)
// {
//     int i = left;
//     int j = right;
//     float p = faceobjects[(left + right) / 2].prob;

//     while (i <= j)
//     {
//         while (faceobjects[i].prob > p)
//             i++;

//         while (faceobjects[j].prob < p)
//             j--;

//         if (i <= j)
//         {
//             // swap
//             std::swap(faceobjects[i], faceobjects[j]);

//             i++;
//             j--;
//         }
//     }

//     //     #pragma omp parallel sections
//     {
//         //         #pragma omp section
//         {
//             if (left < j) qsort_descent_inplace(faceobjects, left, j);
//         }
//         //         #pragma omp section
//         {
//             if (i < right) qsort_descent_inplace(faceobjects, i, right);
//         }
//     }
// }

// static void qsort_descent_inplace(std::vector<Object>& faceobjects)
// {
//     if (faceobjects.empty())
//         return;

//     qsort_descent_inplace(faceobjects, 0, faceobjects.size() - 1);
// }

// static void nms_sorted_bboxes(const std::vector<Object>& faceobjects, std::vector<int>& picked, float nms_threshold)
// {
//     picked.clear();

//     const int n = faceobjects.size();

//     std::vector<float> areas(n);
//     for (int i = 0; i < n; i++)
//     {
//         areas[i] = faceobjects[i].rect.width * faceobjects[i].rect.height;
//     }

//     for (int i = 0; i < n; i++)
//     {
//         const Object& a = faceobjects[i];

//         int keep = 1;
//         for (int j = 0; j < (int)picked.size(); j++)
//         {
//             const Object& b = faceobjects[picked[j]];

//             // intersection over union
//             float inter_area = intersection_area(a, b);
//             float union_area = areas[i] + areas[picked[j]] - inter_area;
//             // float IoU = inter_area / union_area
//             if (inter_area / union_area > nms_threshold)
//                 keep = 0;
//         }

//         if (keep)
//             picked.push_back(i);
//     }
// }
// static void generate_grids_and_stride(const int target_w, const int target_h, std::vector<int>& strides, std::vector<GridAndStride>& grid_strides)
// {
//     for (int i = 0; i < (int)strides.size(); i++)
//     {
//         int stride = strides[i];
//         int num_grid_w = target_w / stride;
//         int num_grid_h = target_h / stride;
//         for (int g1 = 0; g1 < num_grid_h; g1++)
//         {
//             for (int g0 = 0; g0 < num_grid_w; g0++)
//             {
//                 GridAndStride gs;
//                 gs.grid0 = g0;
//                 gs.grid1 = g1;
//                 gs.stride = stride;
//                 grid_strides.push_back(gs);
//             }
//         }
//     }
// }


// static void generate_proposals(std::vector<GridAndStride> grid_strides, const ncnn::Mat& pred, float prob_threshold, std::vector<Object>& objects)
// {
//     const int num_points = grid_strides.size();

//     if (pred.empty()) {
//         printf("ERROR: NCNN prediction tensor is empty.\n");
//         return;
//     }

//     // --- THE ULTRALYTICS TRANSPOSE FIX ---
//     ncnn::Mat pred_working;
//     if (pred.w > pred.h) {
//         pred_working.create(pred.h, pred.w, pred.c); 
//         for (int i = 0; i < pred.w; i++) {
//             float* out_ptr = pred_working.row(i);
//             for (int j = 0; j < pred.h; j++) {
//                 out_ptr[j] = pred.row(j)[i];
//             }
//         }
//     } else {
//         pred_working = pred;
//     }

//     // YOLO26 Non-DFL output: 4 box coordinates (cx, cy, w, h) + N classes
//     // Width is 8. So 8 - 4 = 4 classes.
//     int num_class = pred_working.w - 4;

//     if (pred_working.h != num_points || num_class <= 0) {
//         printf("FATAL: Tensor shape mismatch. w: %d, h: %d\n", pred_working.w, pred_working.h);
//         return;
//     }

//     // Safely iterate through the 3549 anchors
//     for (int i = 0; i < num_points; i++)
//     {
//         const float* row_ptr = pred_working.row(i);
        
//         // Classes start at index 4 (after cx, cy, w, h)
//         const float* scores = row_ptr + 4; 

//         // Find the class with the highest probability
//         int label = -1;
//         float score = -FLT_MAX;
//         for (int k = 0; k < num_class; k++)
//         {
//             if (scores[k] > score)
//             {
//                 label = k;
//                 score = scores[k];
//             }
//         }

//         if (score >= prob_threshold)
//         {
//             // Extract the center X, center Y, width, and height
//             float cx = row_ptr[0];
//             float cy = row_ptr[1];
//             float w  = row_ptr[2];
//             float h  = row_ptr[3];

//             // Convert center coordinates to top-left and bottom-right
//             float x0 = cx - (w * 0.5f);
//             float y0 = cy - (h * 0.5f);
//             float x1 = cx + (w * 0.5f);
//             float y1 = cy + (h * 0.5f);

//             Object obj;
//             obj.rect.x = x0;
//             obj.rect.y = y0;
//             obj.rect.width = x1 - x0;
//             obj.rect.height = y1 - y0;
//             obj.label = label;
//             obj.prob = score;

//             objects.push_back(obj);
//         }
//     }
// }

// YoloV8::YoloV8()
// {
// }




// int YoloV8::load(const char* param_file, const char* bin_file, int _target_size)
// {
//     yolo.clear();

//     yolo.opt = ncnn::Option();
//     // Pi 4 has 4 cores, so 4 threads is optimal
//     yolo.opt.num_threads = 4; 

//     // Use the arguments passed from main instead of hardcoded strings
//     if (yolo.load_param(param_file) != 0) return -1;
//     if (yolo.load_model(bin_file) != 0) return -1;

//     target_size = _target_size;
    
//     // Standard YOLOv8 normalization constants
//     mean_vals[0] = 103.53f;
//     mean_vals[1] = 116.28f;
//     mean_vals[2] = 123.675f;
//     norm_vals[0] = 1.0 / 255.0f;
//     norm_vals[1] = 1.0 / 255.0f;
//     norm_vals[2] = 1.0 / 255.0f;

//     return 0;
// }
// int YoloV8::detect(const cv::Mat& rgb, std::vector<Object>& objects, float prob_threshold, float nms_threshold)
// {
//     int width = rgb.cols;
//     int height = rgb.rows;

//     // pad to multiple of 32
//     int w = width;
//     int h = height;
//     float scale = 1.f;
//     if (w > h)
//     {
//         scale = (float)target_size / w;
//         w = target_size;
//         h = h * scale;
//     }
//     else
//     {
//         scale = (float)target_size / h;
//         h = target_size;
//         w = w * scale;
//     }

//     ncnn::Mat in = ncnn::Mat::from_pixels_resize(rgb.data, ncnn::Mat::PIXEL_RGB2BGR, width, height, w, h);

//     // pad to target_size rectangle
//     int wpad = (w + 31) / 32 * 32 - w;
//     int hpad = (h + 31) / 32 * 32 - h;
//     ncnn::Mat in_pad;
//     ncnn::copy_make_border(in, in_pad, hpad / 2, hpad - hpad / 2, wpad / 2, wpad - wpad / 2, ncnn::BORDER_CONSTANT, 0.f);

//     in_pad.substract_mean_normalize(0, norm_vals);

//     ncnn::Extractor ex = yolo.create_extractor();

//     ex.input("in0", in_pad);

//     std::vector<Object> proposals;

//     ncnn::Mat out;
//     ex.extract("out0", out);

//     std::vector<int> strides = {8, 16, 32}; // might have stride=64
//     std::vector<GridAndStride> grid_strides;
//     generate_grids_and_stride(in_pad.w, in_pad.h, strides, grid_strides);
//     generate_proposals(grid_strides, out, prob_threshold, proposals);

    

//     // sort all proposals by score from highest to lowest
//     qsort_descent_inplace(proposals);

//     // apply nms with nms_threshold
//     std::vector<int> picked;
//     nms_sorted_bboxes(proposals, picked, nms_threshold);

//     int count = picked.size();

//     objects.resize(count);
//     for (int i = 0; i < count; i++)
//     {
//         objects[i] = proposals[picked[i]];

//         // adjust offset to original unpadded
//         float x0 = (objects[i].rect.x - (wpad / 2)) / scale;
//         float y0 = (objects[i].rect.y - (hpad / 2)) / scale;
//         float x1 = (objects[i].rect.x + objects[i].rect.width - (wpad / 2)) / scale;
//         float y1 = (objects[i].rect.y + objects[i].rect.height - (hpad / 2)) / scale;

//         // clip
//         x0 = std::max(std::min(x0, (float)(width - 1)), 0.f);
//         y0 = std::max(std::min(y0, (float)(height - 1)), 0.f);
//         x1 = std::max(std::min(x1, (float)(width - 1)), 0.f);
//         y1 = std::max(std::min(y1, (float)(height - 1)), 0.f);

//         objects[i].rect.x = x0;
//         objects[i].rect.y = y0;
//         objects[i].rect.width = x1 - x0;
//         objects[i].rect.height = y1 - y0;
//     }

//     // sort objects by area
//     struct
//     {
//         bool operator()(const Object& a, const Object& b) const
//         {
//             return a.rect.area() > b.rect.area();
//         }
//     } objects_area_greater;
//     std::sort(objects.begin(), objects.end(), objects_area_greater);

//     return 0;
// }

// int YoloV8::draw(cv::Mat& rgb, const std::vector<Object>& objects)
// {
//     for (size_t i = 0; i < objects.size(); i++)
//     {
//         const Object& obj = objects[i];

// //         fprintf(stderr, "%d = %.5f at %.2f %.2f %.2f x %.2f\n", obj.label, obj.prob,
// //                 obj.rect.x, obj.rect.y, obj.rect.width, obj.rect.height);

//         cv::rectangle(rgb, obj.rect, cv::Scalar(255, 0, 0));

//         char text[256];
//         sprintf(text, "%s %.1f%%", class_names[obj.label], obj.prob * 100);

//         int baseLine = 0;
//         cv::Size label_size = cv::getTextSize(text, cv::FONT_HERSHEY_SIMPLEX, 0.5, 1, &baseLine);

//         int x = obj.rect.x;
//         int y = obj.rect.y - label_size.height - baseLine;
//         if (y < 0)
//             y = 0;
//         if (x + label_size.width > rgb.cols)
//             x = rgb.cols - label_size.width;

//         cv::rectangle(rgb, cv::Rect(cv::Point(x, y), cv::Size(label_size.width, label_size.height + baseLine)),
//                       cv::Scalar(255, 255, 255), -1);

//         cv::putText(rgb, text, cv::Point(x, y + label_size.height),
//                     cv::FONT_HERSHEY_SIMPLEX, 0.5, cv::Scalar(0, 0, 0));
//     }

//     return 0;
// }



// NO VULKAN WSL MAX TEST BELOW ----------------------------------------------------------------

// Tencent is pleased to support the open source community by making ncnn available.
// Copyright (C) 2021 THL A29 Limited, a Tencent company. All rights reserved.
// Licensed under the BSD 3-Clause License (the "License"); you may not use this file except
// in compliance with the License. You may obtain a copy of the License at
// https://opensource.org/licenses/BSD-3-Clause

#include "yoloV8.h"
#include <opencv2/core/core.hpp>
#include <opencv2/imgproc/imgproc.hpp>
#include <cmath>   // Added for std::exp (full precision)
#include <thread>  // Added for hardware_concurrency

const char* class_names[] = {
    "Buffalo",
    "Elephant",
    "Rhino",
    "Zebra"
};

// Full precision 32-bit math for sigmoid, replacing the edge approximation
static float sigmoid(float x)
{
    return 1.0f / (1.0f + std::exp(-x));
}

static float intersection_area(const Object& a, const Object& b)
{
    cv::Rect_<float> inter = a.rect & b.rect;
    return inter.area();
}

static void nms_sorted_bboxes(const std::vector<Object>& faceobjects, std::vector<int>& picked, float nms_threshold)
{
    picked.clear();
    const int n = faceobjects.size();
    std::vector<float> areas(n);
    for (int i = 0; i < n; i++)
    {
        areas[i] = faceobjects[i].rect.width * faceobjects[i].rect.height;
    }

    for (int i = 0; i < n; i++)
    {
        const Object& a = faceobjects[i];
        int keep = 1;
        for (int j = 0; j < (int)picked.size(); j++)
        {
            const Object& b = faceobjects[picked[j]];

            // intersection over union
            float inter_area = intersection_area(a, b);
            float union_area = areas[i] + areas[picked[j]] - inter_area;
            
            if (inter_area / union_area > nms_threshold)
                keep = 0;
        }

        if (keep)
            picked.push_back(i);
    }
}

static void generate_grids_and_stride(const int target_w, const int target_h, std::vector<int>& strides, std::vector<GridAndStride>& grid_strides)
{
    for (int i = 0; i < (int)strides.size(); i++)
    {
        int stride = strides[i];
        int num_grid_w = target_w / stride;
        int num_grid_h = target_h / stride;
        for (int g1 = 0; g1 < num_grid_h; g1++)
        {
            for (int g0 = 0; g0 < num_grid_w; g0++)
            {
                GridAndStride gs;
                gs.grid0 = g0;
                gs.grid1 = g1;
                gs.stride = stride;
                grid_strides.push_back(gs);
            }
        }
    }
}

static void generate_proposals(std::vector<GridAndStride> grid_strides, const ncnn::Mat& pred, float prob_threshold, std::vector<Object>& objects)
{
    const int num_points = grid_strides.size();

    if (pred.empty()) {
        printf("ERROR: NCNN prediction tensor is empty.\n");
        return;
    }

    // --- THE ULTRALYTICS TRANSPOSE FIX ---
    ncnn::Mat pred_working;
    if (pred.w > pred.h) {
        pred_working.create(pred.h, pred.w, pred.c); 
        for (int i = 0; i < pred.w; i++) {
            float* out_ptr = pred_working.row(i);
            for (int j = 0; j < pred.h; j++) {
                out_ptr[j] = pred.row(j)[i];
            }
        }
    } else {
        pred_working = pred;
    }

    int num_class = pred_working.w - 4;

    if (pred_working.h != num_points || num_class <= 0) {
        printf("FATAL: Tensor shape mismatch. w: %d, h: %d\n", pred_working.w, pred_working.h);
        return;
    }

    for (int i = 0; i < num_points; i++)
    {
        const float* row_ptr = pred_working.row(i);
        const float* scores = row_ptr + 4; 

        int label = -1;
        float score = -FLT_MAX;
        for (int k = 0; k < num_class; k++)
        {
            if (scores[k] > score)
            {
                label = k;
                score = scores[k];
            }
        }

        if (score >= prob_threshold)
        {
            float cx = row_ptr[0];
            float cy = row_ptr[1];
            float w  = row_ptr[2];
            float h  = row_ptr[3];

            float x0 = cx - (w * 0.5f);
            float y0 = cy - (h * 0.5f);
            float x1 = cx + (w * 0.5f);
            float y1 = cy + (h * 0.5f);

            Object obj;
            obj.rect.x = x0;
            obj.rect.y = y0;
            obj.rect.width = x1 - x0;
            obj.rect.height = y1 - y0;
            obj.label = label;
            obj.prob = score;

            objects.push_back(obj);
        }
    }
}

YoloV8::YoloV8()
{
}

int YoloV8::load(const char* param_file, const char* bin_file, int _target_size)
{
    yolo.clear();
    yolo.opt = ncnn::Option();
    
    // Explicitly disable Vulkan to test raw CPU performance
    yolo.opt.use_vulkan_compute = false; 

    // Maximize WSL host hardware utilization by using all logical cores
    yolo.opt.num_threads = std::thread::hardware_concurrency(); 

    // Force strict FP32 precision to prevent intermediate downcasting
    yolo.opt.use_fp16_arithmetic = false;
    yolo.opt.use_fp16_storage = false;
    yolo.opt.use_fp16_packed = false;

    if (yolo.load_param(param_file) != 0) return -1;
    if (yolo.load_model(bin_file) != 0) return -1;

    target_size = _target_size;
    
    mean_vals[0] = 103.53f;
    mean_vals[1] = 116.28f;
    mean_vals[2] = 123.675f;
    norm_vals[0] = 1.0 / 255.0f;
    norm_vals[1] = 1.0 / 255.0f;
    norm_vals[2] = 1.0 / 255.0f;

    return 0;
}

int YoloV8::detect(const cv::Mat& rgb, std::vector<Object>& objects, float prob_threshold, float nms_threshold)
{
    int width = rgb.cols;
    int height = rgb.rows;

    int w = width;
    int h = height;
    float scale = 1.f;
    if (w > h)
    {
        scale = (float)target_size / w;
        w = target_size;
        h = h * scale;
    }
    else
    {
        scale = (float)target_size / h;
        h = target_size;
        w = w * scale;
    }

    ncnn::Mat in = ncnn::Mat::from_pixels_resize(rgb.data, ncnn::Mat::PIXEL_RGB2BGR, width, height, w, h);

    int wpad = (w + 31) / 32 * 32 - w;
    int hpad = (h + 31) / 32 * 32 - h;
    ncnn::Mat in_pad;
    ncnn::copy_make_border(in, in_pad, hpad / 2, hpad - hpad / 2, wpad / 2, wpad - wpad / 2, ncnn::BORDER_CONSTANT, 0.f);

    in_pad.substract_mean_normalize(0, norm_vals);

    ncnn::Extractor ex = yolo.create_extractor();
    ex.input("in0", in_pad);

    std::vector<Object> proposals;
    ncnn::Mat out;
    ex.extract("out0", out);

    std::vector<int> strides = {8, 16, 32};
    std::vector<GridAndStride> grid_strides;
    generate_grids_and_stride(in_pad.w, in_pad.h, strides, grid_strides);
    generate_proposals(grid_strides, out, prob_threshold, proposals);

    // Using highly optimized standard library sort instead of the edge-focused QuickSort
    std::sort(proposals.begin(), proposals.end(), [](const Object& a, const Object& b) {
        return a.prob > b.prob;
    });

    std::vector<int> picked;
    nms_sorted_bboxes(proposals, picked, nms_threshold);

    int count = picked.size();
    objects.resize(count);
    
    for (int i = 0; i < count; i++)
    {
        objects[i] = proposals[picked[i]];

        float x0 = (objects[i].rect.x - (wpad / 2)) / scale;
        float y0 = (objects[i].rect.y - (hpad / 2)) / scale;
        float x1 = (objects[i].rect.x + objects[i].rect.width - (wpad / 2)) / scale;
        float y1 = (objects[i].rect.y + objects[i].rect.height - (hpad / 2)) / scale;

        x0 = std::max(std::min(x0, (float)(width - 1)), 0.f);
        y0 = std::max(std::min(y0, (float)(height - 1)), 0.f);
        x1 = std::max(std::min(x1, (float)(width - 1)), 0.f);
        y1 = std::max(std::min(y1, (float)(height - 1)), 0.f);

        objects[i].rect.x = x0;
        objects[i].rect.y = y0;
        objects[i].rect.width = x1 - x0;
        objects[i].rect.height = y1 - y0;
    }

    std::sort(objects.begin(), objects.end(), [](const Object& a, const Object& b) {
        return a.rect.area() > b.rect.area();
    });

    return 0;
}

int YoloV8::draw(cv::Mat& rgb, const std::vector<Object>& objects)
{
    for (size_t i = 0; i < objects.size(); i++)
    {
        const Object& obj = objects[i];
        cv::rectangle(rgb, obj.rect, cv::Scalar(255, 0, 0));

        char text[256];
        sprintf(text, "%s %.1f%%", class_names[obj.label], obj.prob * 100);

        int baseLine = 0;
        cv::Size label_size = cv::getTextSize(text, cv::FONT_HERSHEY_SIMPLEX, 0.5, 1, &baseLine);

        int x = obj.rect.x;
        int y = obj.rect.y - label_size.height - baseLine;
        if (y < 0) y = 0;
        if (x + label_size.width > rgb.cols) x = rgb.cols - label_size.width;

        cv::rectangle(rgb, cv::Rect(cv::Point(x, y), cv::Size(label_size.width, label_size.height + baseLine)),
                      cv::Scalar(255, 255, 255), -1);
        cv::putText(rgb, text, cv::Point(x, y + label_size.height),
                    cv::FONT_HERSHEY_SIMPLEX, 0.5, cv::Scalar(0, 0, 0));
    }
    return 0;
}