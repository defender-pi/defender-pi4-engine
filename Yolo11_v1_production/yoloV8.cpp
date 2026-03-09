// =============================================================================
// yoloV8.cpp — OPTIMIZED PRODUCTION VERSION
// =============================================================================

#include "yoloV8.h"
#include <opencv2/imgproc/imgproc.hpp>
#include <algorithm>

// Production is silent
#define DEBUG_LEVEL 0

// Pre-calculate class count to avoid repeated subtractions
static const int NUM_CLASSES = 4;
static const char* class_names[] = {"Buffalo", "Elephant", "Rhino", "Zebra"};

// 1. Permanent Grid Cache (Moved to Class Member would be better, 
// but here is a static version for immediate use)
static std::vector<GridAndStride> cached_grid_strides;
static int cached_target_size = 0;

static void ensure_grids(int target_size) {
    if (cached_target_size == target_size) return;
    
    cached_grid_strides.clear();
    std::vector<int> strides = {8, 16, 32};
    for (int stride : strides) {
        int num_grid_w = target_size / stride;
        int num_grid_h = target_size / stride;
        for (int g1 = 0; g1 < num_grid_h; g1++) {
            for (int g0 = 0; g0 < num_grid_w; g0++) {
                GridAndStride gs;
                gs.grid0 = g0; gs.grid1 = g1; gs.stride = stride;
                cached_grid_strides.push_back(gs);
            }
        }
    }
    cached_target_size = target_size;
}

// 2. Faster Proposal Generation (No manual transpose copy)
static void generate_proposals(const ncnn::Mat& pred,
                                float prob_threshold,
                                std::vector<Object>& objects)
{
    if (pred.empty()) return;

    // Logic: If transposed (Ultralytics format), we handle indexing 
    // instead of deep-copying the matrix.
    bool is_transposed = (pred.w > pred.h);
    int num_points = is_transposed ? pred.w : pred.h;
    int feat_len   = is_transposed ? pred.h : pred.w; 
    int num_class  = feat_len - 4;

    for (int i = 0; i < num_points; i++) {
        float raw_score = -FLT_MAX;
        int label = -1;

        // Efficient Indexing
        if (is_transposed) {
            // In transposed mode, classes are across channels/rows
            for (int k = 0; k < num_class; k++) {
                float score = pred.channel(k + 4)[i]; 
                if (score > raw_score) {
                    raw_score = score;
                    label = k;
                }
            }
        } else {
            const float* row_ptr = pred.row(i);
            const float* scores = row_ptr + 4;
            for (int k = 0; k < num_class; k++) {
                if (scores[k] > raw_score) {
                    raw_score = scores[k];
                    label = k;
                }
            }
        }

        if (label < 0 || label >= NUM_CLASSES || raw_score < prob_threshold) continue;

        // Extract geometry only for valid candidates
        float cx, cy, w, h;
        if (is_transposed) {
            cx = pred.channel(0)[i];
            cy = pred.channel(1)[i];
            w  = pred.channel(2)[i];
            h  = pred.channel(3)[i];
        } else {
            const float* row_ptr = pred.row(i);
            cx = row_ptr[0]; cy = row_ptr[1]; w = row_ptr[2]; h = row_ptr[3];
        }

        Object obj;
        obj.rect.x = cx - (w * 0.5f);
        obj.rect.y = cy - (h * 0.5f);
        obj.rect.width = w;
        obj.rect.height = h;
        obj.label = label;
        obj.prob = raw_score;
        objects.push_back(obj);
    }
}

int YoloV8::detect(const cv::Mat& rgb, std::vector<Object>& objects,
                    float prob_threshold, float nms_threshold)
{
    int width = rgb.cols;
    int height = rgb.rows;

    float scale = (width > height) ? (float)target_size / width : (float)target_size / height;
    int w = (int)(width * scale);
    int h = (int)(height * scale);

    // Optimized resize
    ncnn::Mat in = ncnn::Mat::from_pixels_resize(rgb.data, ncnn::Mat::PIXEL_BGR2RGB, width, height, w, h);
    
    int wpad = target_size - w;
    int hpad = target_size - h;
    ncnn::Mat in_pad;
    ncnn::copy_make_border(in, in_pad, hpad/2, hpad-hpad/2, wpad/2, wpad-wpad/2, ncnn::BORDER_CONSTANT, 114.f);
    in_pad.substract_mean_normalize(0, norm_vals);

    ncnn::Extractor ex = yolo.create_extractor();
    ex.input("in0", in_pad);
    ncnn::Mat out;
    ex.extract("out0", out);

    // 1. Use cached grids (Zero CPU overhead after first frame)
    ensure_grids(target_size);

    // 2. Generate proposals without the expensive diagnostic loops
    std::vector<Object> proposals;
    generate_proposals(out, prob_threshold, proposals);
    
    if (proposals.empty()) return 0;
    qsort_descent_inplace(proposals);

    // 3. Optimized NMS loop
    std::vector<Object> final_objects;
    for (int c = 0; c < NUM_CLASSES; c++) {
        std::vector<Object> class_proposals;
        for (const auto& p : proposals) {
            if (p.label == c) class_proposals.push_back(p);
        }

        if (class_proposals.empty()) continue;
        std::vector<int> picked;
        nms_sorted_bboxes(class_proposals, picked, nms_threshold);
        for (int idx : picked) final_objects.push_back(class_proposals[idx]);
    }

    // Coordinate rescaling
    float off_x = wpad / 2.0f;
    float off_y = hpad / 2.0f;
    for (auto& obj : final_objects) {
        float x0 = (obj.rect.x - off_x) / scale;
        float y0 = (obj.rect.y - off_y) / scale;
        float x1 = (obj.rect.x + obj.rect.width - off_x) / scale;
        float y1 = (obj.rect.y + obj.rect.height - off_y) / scale;

        obj.rect.x = std::max(std::min(x0, (float)(width - 1)), 0.f);
        obj.rect.y = std::max(std::min(y0, (float)(height - 1)), 0.f);
        obj.rect.width = std::max(std::min(x1 - x0, (float)(width - obj.rect.x)), 0.f);
        obj.rect.height = std::max(std::min(y1 - y0, (float)(height - obj.rect.y)), 0.f);
    }

    objects = final_objects;
    return 0;
}