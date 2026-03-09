// =============================================================================
// yoloV8.cpp — YOLO26n NCNN INFERENCE + FULL DIAGNOSTIC LOGGING
// =============================================================================
// DEBUG LEVELS (set in yoloV8.h or pass as compile flag):
//   DEBUG_LEVEL 0 = silent (production)
//   DEBUG_LEVEL 1 = basic detection log
//   DEBUG_LEVEL 2 = tensor shapes + score domain
//   DEBUG_LEVEL 3 = full per-anchor dump (very verbose)
// =============================================================================

#include "yoloV8.h"

#include <opencv2/core/core.hpp>
#include <opencv2/imgproc/imgproc.hpp>
#include <opencv2/highgui/highgui.hpp>

#include <cstdio>
#include <cfloat>
#include <cmath>
#include <algorithm>
#include <chrono>

// =============================================================================
// DEBUG LEVEL — change this to control verbosity
// 0 = production silent
// 1 = basic results only
// 2 = tensor shapes, score domain, proposal counts
// 3 = full per-anchor raw dump (slow, very verbose)
// =============================================================================
#ifndef DEBUG_LEVEL
#define DEBUG_LEVEL 2
#endif

// Convenience macros
#define DLOG1(fmt, ...) do { if(DEBUG_LEVEL >= 1) printf("[DBG1] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DLOG2(fmt, ...) do { if(DEBUG_LEVEL >= 2) printf("[DBG2] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DLOG3(fmt, ...) do { if(DEBUG_LEVEL >= 3) printf("[DBG3] " fmt "\n", ##__VA_ARGS__); } while(0)
#define DSEC(title)     do { if(DEBUG_LEVEL >= 2) { \
    printf("\n--- %s ---\n", title); } } while(0)

// =============================================================================
// CLASS NAMES
// =============================================================================
const char* class_names[] = {
    "Buffalo",
    "Elephant",
    "Rhino",
    "Zebra"
};
static const int NUM_CLASSES = 4;

// =============================================================================
// MATH HELPERS
// =============================================================================
static float fast_exp(float x)
{
    union { uint32_t i; float f; } v{};
    v.i = (1 << 23) * (1.4426950409f * x + 126.93490512f);
    return v.f;
}

static float sigmoid(float x)
{
    return 1.0f / (1.0f + fast_exp(-x));
}

// =============================================================================
// GEOMETRY HELPERS
// =============================================================================
static float intersection_area(const Object& a, const Object& b)
{
    cv::Rect_<float> inter = a.rect & b.rect;
    return inter.area();
}

// =============================================================================
// SORT
// =============================================================================
static void qsort_descent_inplace(std::vector<Object>& faceobjects, int left, int right)
{
    int i = left;
    int j = right;
    float p = faceobjects[(left + right) / 2].prob;
    while (i <= j) {
        while (faceobjects[i].prob > p) i++;
        while (faceobjects[j].prob < p) j--;
        if (i <= j) { std::swap(faceobjects[i], faceobjects[j]); i++; j--; }
    }
    if (left < j)  qsort_descent_inplace(faceobjects, left, j);
    if (i < right) qsort_descent_inplace(faceobjects, i, right);
}

static void qsort_descent_inplace(std::vector<Object>& faceobjects)
{
    if (faceobjects.empty()) return;
    qsort_descent_inplace(faceobjects, 0, faceobjects.size() - 1);
}

// =============================================================================
// NMS
// =============================================================================
static void nms_sorted_bboxes(const std::vector<Object>& faceobjects,
                               std::vector<int>& picked,
                               float nms_threshold)
{
    picked.clear();
    const int n = faceobjects.size();
    std::vector<float> areas(n);
    for (int i = 0; i < n; i++)
        areas[i] = faceobjects[i].rect.width * faceobjects[i].rect.height;

    for (int i = 0; i < n; i++) {
        const Object& a = faceobjects[i];
        int keep = 1;
        for (int j = 0; j < (int)picked.size(); j++) {
            const Object& b = faceobjects[picked[j]];
            float inter_area = intersection_area(a, b);
            float union_area = areas[i] + areas[picked[j]] - inter_area;
            if (inter_area / union_area > nms_threshold) keep = 0;
        }
        if (keep) picked.push_back(i);
    }
}

// =============================================================================
// GRID GENERATION
// =============================================================================
static void generate_grids_and_stride(const int target_w, const int target_h,
                                       std::vector<int>& strides,
                                       std::vector<GridAndStride>& grid_strides)
{
    for (int i = 0; i < (int)strides.size(); i++) {
        int stride    = strides[i];
        int num_grid_w = target_w / stride;
        int num_grid_h = target_h / stride;
        DLOG3("Stride %d → grid %dx%d = %d anchors", stride, num_grid_w, num_grid_h, num_grid_w*num_grid_h);
        for (int g1 = 0; g1 < num_grid_h; g1++)
            for (int g0 = 0; g0 < num_grid_w; g0++) {
                GridAndStride gs;
                gs.grid0 = g0; gs.grid1 = g1; gs.stride = stride;
                grid_strides.push_back(gs);
            }
    }
}

// =============================================================================
// DIAGNOSTIC: SCORE DOMAIN ANALYSIS
// Called once per frame at DEBUG_LEVEL >= 2
// Tells you definitively: are scores raw logits or already sigmoid-activated?
// =============================================================================
static void diagnose_score_domain(const ncnn::Mat& pred_working)
{
    if (DEBUG_LEVEL < 2) return;

    int num_class = pred_working.w - 4;
    int num_rows  = pred_working.h;

    float global_min =  FLT_MAX;
    float global_max = -FLT_MAX;
    double sum = 0.0;
    int count_below_zero = 0;
    int count_above_one  = 0;
    int count_in_01      = 0;
    int total            = 0;

    // Collect top scores only for performance
    std::vector<std::pair<float,int>> top_scores;

    for (int i = 0; i < num_rows; i++) {
        const float* scores = pred_working.row(i) + 4;
        for (int k = 0; k < num_class; k++) {
            float v = scores[k];
            if (v < global_min) global_min = v;
            if (v > global_max) global_max = v;
            sum += v;
            total++;
            if      (v < 0.0f)  count_below_zero++;
            else if (v > 1.0f)  count_above_one++;
            else                count_in_01++;

            if (v > 0.20f) // only keep candidates worth printing
                top_scores.push_back({v, k});
        }
    }

    float mean = (float)(sum / total);

    DSEC("SCORE DOMAIN DIAGNOSIS");
    DLOG2("Anchors=%d  Classes=%d  Total scores=%d", num_rows, num_class, total);
    DLOG2("min=%.6f  max=%.6f  mean=%.6f", global_min, global_max, mean);
    DLOG2("below 0.0 : %d (%.1f%%)  |  in [0,1] : %d (%.1f%%)  |  above 1.0 : %d (%.1f%%)",
          count_below_zero, 100.f*count_below_zero/total,
          count_in_01,      100.f*count_in_01/total,
          count_above_one,  100.f*count_above_one/total);

    if (count_below_zero > 0 || global_min < -0.01f) {
        printf("[DIAG] VERDICT: Scores are RAW LOGITS — sigmoid NOT yet applied in model\n");
        printf("[DIAG] ACTION : Apply sigmoid() before threshold comparison\n");
    } else if (global_max <= 1.001f && global_min >= -0.001f) {
        printf("[DIAG] VERDICT: Scores already in [0,1] — sigmoid IS applied inside model\n");
        printf("[DIAG] ACTION : Do NOT apply sigmoid again — use raw score directly\n");
    } else {
        printf("[DIAG] VERDICT: AMBIGUOUS — manual inspection required\n");
    }

    // Sort and print top 10 scores
    std::sort(top_scores.begin(), top_scores.end(),
              [](const std::pair<float,int>& a, const std::pair<float,int>& b){ return a.first > b.first; });

    DLOG2("Top 10 raw class scores:");
    for (int i = 0; i < std::min(10, (int)top_scores.size()); i++) {
        float raw = top_scores[i].first;
        printf("       [%02d] class=%-10s raw=%.6f  sigmoid(raw)=%.6f\n",
               i, class_names[top_scores[i].second], raw, sigmoid(raw));
    }
}

// =============================================================================
// DIAGNOSTIC: TENSOR SHAPE CHECK
// =============================================================================
static void diagnose_tensor(const ncnn::Mat& pred, const ncnn::Mat& pred_working, int num_points)
{
    if (DEBUG_LEVEL < 2) return;

    DSEC("TENSOR SHAPE DIAGNOSIS");
    DLOG2("Raw output tensor  : w=%d  h=%d  c=%d", pred.w, pred.h, pred.c);
    DLOG2("Working tensor     : w=%d  h=%d  c=%d", pred_working.w, pred_working.h, pred_working.c);
    DLOG2("Anchor grid count  : %d", num_points);
    DLOG2("Tensor rows (h)    : %d", pred_working.h);

    if (pred_working.h == num_points) {
        printf("[DIAG] PASS: tensor rows match anchor grid count (%d)\n", num_points);
    } else {
        printf("[DIAG] FAIL: MISMATCH — tensor rows=%d  grid count=%d\n", pred_working.h, num_points);
        printf("[DIAG]       Try adding stride=64: strides={8,16,32,64}\n");
        // Show what counts different stride configs would give
        int w = pred_working.w > pred_working.h ? pred_working.h : pred_working.w; // just informational
        printf("[DIAG]       For 416x416: {8,16,32}=%d  {8,16,32,64}=%d\n",
               (416/8)*(416/8) + (416/16)*(416/16) + (416/32)*(416/32),
               (416/8)*(416/8) + (416/16)*(416/16) + (416/32)*(416/32) + (416/64)*(416/64));
    }

    int num_class = pred_working.w - 4;
    DLOG2("num_class = w-4 = %d-4 = %d", pred_working.w, num_class);
    if (num_class == NUM_CLASSES)
        printf("[DIAG] PASS: num_class=%d matches expected %d\n", num_class, NUM_CLASSES);
    else
        printf("[DIAG] FAIL: num_class=%d does NOT match expected %d\n", num_class, NUM_CLASSES);

    if (pred.w > pred.h)
        printf("[DIAG] NOTE: Transpose WAS applied (Ultralytics format detected)\n");
    else
        printf("[DIAG] NOTE: No transpose needed\n");
}

// =============================================================================
// GENERATE PROPOSALS — with full diagnostic logging
// =============================================================================
static void generate_proposals(std::vector<GridAndStride> grid_strides,
                                const ncnn::Mat& pred,
                                float prob_threshold,
                                std::vector<Object>& objects)
{
    const int num_points = grid_strides.size();

    if (pred.empty()) {
        printf("[ERROR] NCNN prediction tensor is EMPTY — check blob name \"out0\"\n");
        return;
    }

    // -------------------------------------------------------------------------
    // STEP 1: Transpose if needed (Ultralytics exports transposed)
    // -------------------------------------------------------------------------
    ncnn::Mat pred_working;
    if (pred.w > pred.h) {
        DLOG2("Applying transpose: raw w=%d h=%d → working w=%d h=%d", pred.w, pred.h, pred.h, pred.w);
        pred_working.create(pred.h, pred.w, pred.c);
        for (int i = 0; i < pred.w; i++) {
            float* out_ptr = pred_working.row(i);
            for (int j = 0; j < pred.h; j++)
                out_ptr[j] = pred.row(j)[i];
        }
    } else {
        DLOG2("No transpose needed: w=%d h=%d", pred.w, pred.h);
        pred_working = pred;
    }

    // -------------------------------------------------------------------------
    // STEP 2: Shape validation + diagnostics
    // -------------------------------------------------------------------------
    diagnose_tensor(pred, pred_working, num_points);

    int num_class = pred_working.w - 4;
    if (pred_working.h != num_points || num_class <= 0) {
        printf("[FATAL] Tensor shape mismatch. pred_working: w=%d h=%d | num_points=%d\n",
               pred_working.w, pred_working.h, num_points);
        return;
    }

    // -------------------------------------------------------------------------
    // STEP 3: Score domain diagnosis (run once per frame)
    // -------------------------------------------------------------------------
    diagnose_score_domain(pred_working);

    // -------------------------------------------------------------------------
    // STEP 4: Proposal generation
    // -------------------------------------------------------------------------
    DSEC("PROPOSAL GENERATION");

    int total_anchors    = 0;
    int passed_threshold = 0;

    // Per-class raw proposal counters for diagnosis
    int per_class_raw[4] = {0, 0, 0, 0};

    for (int i = 0; i < num_points; i++)
    {
        const float* row_ptr = pred_working.row(i);
        const float* scores  = row_ptr + 4;

        // Find highest scoring class
        int   label     = -1;
        float raw_score = -FLT_MAX;
        for (int k = 0; k < num_class; k++) {
            if (scores[k] > raw_score) {
                label     = k;
                raw_score = scores[k];
            }
        }

        total_anchors++;

        // -----------------------------------------------------------------------
        // SCORE DECISION:
        // YOLO26n applies sigmoid internally during NCNN export.
        // Scores are already in [0.0 - 1.0].
        // If your diagnose_score_domain() above shows scores going below 0,
        // switch to: float final_score = sigmoid(raw_score);
        // -----------------------------------------------------------------------
        float final_score = raw_score;  // direct use — no sigmoid

        // Per-anchor verbose dump (DEBUG_LEVEL 3 only — very slow)
        DLOG3("anchor[%04d] label=%-10s raw=%.4f final=%.4f cx=%.1f cy=%.1f w=%.1f h=%.1f",
              i, class_names[label], raw_score, final_score,
              row_ptr[0], row_ptr[1], row_ptr[2], row_ptr[3]);

        if (final_score >= prob_threshold)
        {
            passed_threshold++;
            if (label >= 0 && label < NUM_CLASSES)
                per_class_raw[label]++;

            float cx = row_ptr[0];
            float cy = row_ptr[1];
            float w  = row_ptr[2];
            float h  = row_ptr[3];

            float x0 = cx - (w * 0.5f);
            float y0 = cy - (h * 0.5f);
            float x1 = cx + (w * 0.5f);
            float y1 = cy + (h * 0.5f);

            Object obj;
            obj.rect.x      = x0;
            obj.rect.y      = y0;
            obj.rect.width  = x1 - x0;
            obj.rect.height = y1 - y0;
            obj.label       = label;
            obj.prob        = final_score;

            objects.push_back(obj);
        }
    }

    DLOG2("Total anchors scanned : %d", total_anchors);
    DLOG2("Passed threshold %.2f  : %d", prob_threshold, passed_threshold);
    DLOG2("Per-class raw proposals:");
    for (int c = 0; c < NUM_CLASSES; c++)
        DLOG2("   %-10s : %d", class_names[c], per_class_raw[c]);

    // -------------------------------------------------------------------------
    // STEP 5: Print top 10 proposals before NMS
    // -------------------------------------------------------------------------
    if (DEBUG_LEVEL >= 2 && !objects.empty()) {
        std::vector<Object> sorted_proposals = objects;
        std::sort(sorted_proposals.begin(), sorted_proposals.end(),
                  [](const Object& a, const Object& b){ return a.prob > b.prob; });

        DLOG2("Top 10 proposals BEFORE NMS:");
        for (int i = 0; i < std::min(10, (int)sorted_proposals.size()); i++) {
            const Object& o = sorted_proposals[i];
            printf("       [%02d] class=%-10s score=%.4f  box=(x=%.1f y=%.1f w=%.1f h=%.1f)\n",
                   i, class_names[o.label], o.prob,
                   o.rect.x, o.rect.y, o.rect.width, o.rect.height);
        }
    }
}

// =============================================================================
// YoloV8 Constructor
// =============================================================================
YoloV8::YoloV8() {}

// =============================================================================
// LOAD
// =============================================================================
int YoloV8::load(const char* param_file, const char* bin_file, int _target_size)
{
    yolo.clear();
    yolo.opt = ncnn::Option();

    // Pi 4: 4 cores
    yolo.opt.num_threads = 4;

    // -------------------------------------------------------------------------
    // FORCE STRICT FP32 — critical for YOLO26n on ARM
    // FP16 accumulation causes silent numerical errors that produce
    // false high-confidence detections
    // -------------------------------------------------------------------------
    yolo.opt.use_fp16_packed          = false;
    yolo.opt.use_fp16_storage         = false;
    yolo.opt.use_fp16_arithmetic      = false;
    yolo.opt.use_int8_inference       = false;
    yolo.opt.use_vulkan_compute       = false;
    yolo.opt.use_winograd_convolution = false;  // force naive conv for correctness
    yolo.opt.use_sgemm_convolution    = false;

    DLOG1("Loading model: param=%s  bin=%s  target_size=%d", param_file, bin_file, _target_size);

    if (yolo.load_param(param_file) != 0) {
        printf("[ERROR] load_param() failed: %s\n", param_file);
        return -1;
    }
    DLOG1("load_param() OK");

    if (yolo.load_model(bin_file) != 0) {
        printf("[ERROR] load_model() failed: %s\n", bin_file);
        return -1;
    }
    DLOG1("load_model() OK");

    // -------------------------------------------------------------------------
    // DIAGNOSTIC: Print all blob names so you can verify in0/out0 are correct
    // -------------------------------------------------------------------------
    if (DEBUG_LEVEL >= 2) {
        DSEC("MODEL BLOB NAMES (verify in0 and out0 exist)");
        const std::vector<ncnn::Blob>& blobs = yolo.blobs();
        for (int i = 0; i < (int)blobs.size(); i++)
            printf("       blob[%03d] = \"%s\"\n", i, blobs[i].name.c_str());

        DSEC("MODEL LAYER NAMES");
        const std::vector<ncnn::Layer*>& layers = yolo.layers();
        for (int i = 0; i < (int)layers.size(); i++)
            printf("       layer[%03d] type=%-24s name=\"%s\"\n",
                   i, layers[i]->type.c_str(), layers[i]->name.c_str());
    }

    target_size = _target_size;

    // Ultralytics YOLO normalization: /255, no mean subtraction
    mean_vals[0] = 0.0f;
    mean_vals[1] = 0.0f;
    mean_vals[2] = 0.0f;
    norm_vals[0] = 1.0f / 255.0f;
    norm_vals[1] = 1.0f / 255.0f;
    norm_vals[2] = 1.0f / 255.0f;

    DLOG1("Normalization: mean=[0,0,0]  scale=[1/255, 1/255, 1/255]");
    return 0;
}

// =============================================================================
// DETECT
// =============================================================================
int YoloV8::detect(const cv::Mat& rgb, std::vector<Object>& objects,
                   float prob_threshold, float nms_threshold)
{
    auto t_start = std::chrono::high_resolution_clock::now();

    int width  = rgb.cols;
    int height = rgb.rows;

    DSEC("DETECT CALLED");
    DLOG2("Input frame: %d x %d  threshold=%.2f  nms=%.2f", width, height, prob_threshold, nms_threshold);

    // -------------------------------------------------------------------------
    // STEP 1: Letterbox resize
    // -------------------------------------------------------------------------
    int w = width, h = height;
    float scale = 1.f;

    if (w > h) {
        scale = (float)target_size / w;
        w = target_size;
        h = (int)(h * scale);
    } else {
        scale = (float)target_size / h;
        h = target_size;
        w = (int)(w * scale);
    }
    DLOG2("After scale: w=%d h=%d  scale=%.6f", w, h, scale);

    // -------------------------------------------------------------------------
    // STEP 2: BGR→RGB + resize
    // -------------------------------------------------------------------------
    ncnn::Mat in = ncnn::Mat::from_pixels_resize(
        rgb.data, ncnn::Mat::PIXEL_BGR2RGB, width, height, w, h);
    DLOG2("ncnn::Mat after BGR2RGB resize: w=%d h=%d c=%d", in.w, in.h, in.c);

    // -------------------------------------------------------------------------
    // STEP 3: Letterbox padding to exact TARGET_SIZE x TARGET_SIZE
    // Using 114 (YOLO grey) to avoid black-edge hallucinations
    // -------------------------------------------------------------------------
    int wpad = target_size - w;
    int hpad = target_size - h;
    DLOG2("Padding: wpad=%d (left=%d right=%d)  hpad=%d (top=%d bot=%d)",
          wpad, wpad/2, wpad - wpad/2,
          hpad, hpad/2, hpad - hpad/2);

    ncnn::Mat in_pad;
    ncnn::copy_make_border(in, in_pad,
        hpad / 2, hpad - hpad / 2,
        wpad / 2, wpad - wpad / 2,
        ncnn::BORDER_CONSTANT, 114.f);

    DLOG2("Padded input: w=%d h=%d (expected %d x %d)", in_pad.w, in_pad.h, target_size, target_size);

    if (in_pad.w != target_size || in_pad.h != target_size) {
        printf("[WARN] Padded input is NOT %dx%d — geometry mismatch!\n", target_size, target_size);
    }

    // -------------------------------------------------------------------------
    // STEP 4: Normalize /255
    // -------------------------------------------------------------------------
    in_pad.substract_mean_normalize(0, norm_vals);

    // Spot-check normalized values
    if (DEBUG_LEVEL >= 2) {
        const float* ch0 = in_pad.channel(0);
        const float* ch1 = in_pad.channel(1);
        const float* ch2 = in_pad.channel(2);
        DLOG2("Normalization spot-check pixel[0]: R=%.4f G=%.4f B=%.4f (all should be 0.0-1.0)",
              ch0[0], ch1[0], ch2[0]);
        if (ch0[0] < 0.f || ch0[0] > 1.f)
            printf("[WARN] Pixel value out of [0,1] — check normalization constants\n");
    }

    // -------------------------------------------------------------------------
    // STEP 5: Inference
    // -------------------------------------------------------------------------
    auto t_inf_start = std::chrono::high_resolution_clock::now();

    ncnn::Extractor ex = yolo.create_extractor();
    ex.input("in0", in_pad);

    ncnn::Mat out;
    int ret = ex.extract("out0", out);

    auto t_inf_end = std::chrono::high_resolution_clock::now();
    double inf_ms = std::chrono::duration<double, std::milli>(t_inf_end - t_inf_start).count();

    if (ret != 0) {
        printf("[ERROR] ex.extract(\"out0\") FAILED (ret=%d)\n", ret);
        printf("[ERROR] Check blob names above — \"out0\" may not exist in this model\n");
        return -1;
    }

    DLOG2("Inference time: %.2f ms (%.1f FPS)", inf_ms, 1000.0 / inf_ms);
    DLOG2("Raw output tensor: w=%d h=%d c=%d", out.w, out.h, out.c);

    // -------------------------------------------------------------------------
    // STEP 6: Generate anchor grid
    // -------------------------------------------------------------------------
    std::vector<int> strides = {8, 16, 32}; // add 64 if tensor row mismatch
    std::vector<GridAndStride> grid_strides;
    generate_grids_and_stride(in_pad.w, in_pad.h, strides, grid_strides);

    DLOG2("Stride config: {8,16,32}  Total grid anchors: %zu", grid_strides.size());
    DLOG2("  52x52=%d + 26x26=%d + 13x13=%d = %d",
          (416/8)*(416/8), (416/16)*(416/16), (416/32)*(416/32),
          (416/8)*(416/8) + (416/16)*(416/16) + (416/32)*(416/32));

    // -------------------------------------------------------------------------
    // STEP 7: Generate proposals (with full diagnostics inside)
    // -------------------------------------------------------------------------
    std::vector<Object> proposals;
    generate_proposals(grid_strides, out, prob_threshold, proposals);

    DLOG2("Total proposals after threshold: %zu", proposals.size());

    // -------------------------------------------------------------------------
    // STEP 8: Sort globally
    // -------------------------------------------------------------------------
    qsort_descent_inplace(proposals);

    // -------------------------------------------------------------------------
    // STEP 9: Class-wise NMS
    // -------------------------------------------------------------------------
    DSEC("CLASS-WISE NMS");
    std::vector<Object> final_objects;

    for (int c = 0; c < NUM_CLASSES; c++) {
        std::vector<Object> class_proposals;
        for (size_t i = 0; i < proposals.size(); i++)
            if (proposals[i].label == c)
                class_proposals.push_back(proposals[i]);

        if (class_proposals.empty()) continue;

        qsort_descent_inplace(class_proposals);

        std::vector<int> picked;
        nms_sorted_bboxes(class_proposals, picked, nms_threshold);

        DLOG2("Class %-10s : %zu proposals → %zu after NMS",
              class_names[c], class_proposals.size(), picked.size());

        for (size_t i = 0; i < picked.size(); i++)
            final_objects.push_back(class_proposals[picked[i]]);
    }

    objects = final_objects;
    DLOG1("Final detections after NMS: %zu", objects.size());

    // -------------------------------------------------------------------------
    // STEP 10: Rescale boxes back to original image coordinates
    // -------------------------------------------------------------------------
    DSEC("COORDINATE RESCALING");
    for (size_t i = 0; i < objects.size(); i++) {
        float x0 = (objects[i].rect.x - (wpad / 2)) / scale;
        float y0 = (objects[i].rect.y - (hpad / 2)) / scale;
        float x1 = (objects[i].rect.x + objects[i].rect.width  - (wpad / 2)) / scale;
        float y1 = (objects[i].rect.y + objects[i].rect.height - (hpad / 2)) / scale;

        x0 = std::max(std::min(x0, (float)(width  - 1)), 0.f);
        y0 = std::max(std::min(y0, (float)(height - 1)), 0.f);
        x1 = std::max(std::min(x1, (float)(width  - 1)), 0.f);
        y1 = std::max(std::min(y1, (float)(height - 1)), 0.f);

        objects[i].rect.x      = x0;
        objects[i].rect.y      = y0;
        objects[i].rect.width  = x1 - x0;
        objects[i].rect.height = y1 - y0;

        DLOG2("Detection[%zu] class=%-10s score=%.4f  box=(x=%.1f y=%.1f w=%.1f h=%.1f)",
              i, class_names[objects[i].label], objects[i].prob,
              objects[i].rect.x, objects[i].rect.y,
              objects[i].rect.width, objects[i].rect.height);
    }

    // -------------------------------------------------------------------------
    // STEP 11: Sort by area (largest first for drawing)
    // -------------------------------------------------------------------------
    std::sort(objects.begin(), objects.end(),
              [](const Object& a, const Object& b){ return a.rect.area() > b.rect.area(); });

    // -------------------------------------------------------------------------
    // TIMING SUMMARY
    // -------------------------------------------------------------------------
    auto t_end = std::chrono::high_resolution_clock::now();
    double total_ms = std::chrono::duration<double, std::milli>(t_end - t_start).count();
    DLOG1("Total detect() time: %.2f ms  (inf=%.2f ms + pre/post=%.2f ms)",
          total_ms, inf_ms, total_ms - inf_ms);

    // -------------------------------------------------------------------------
    // FINAL DETECTION SUMMARY
    // -------------------------------------------------------------------------
    if (DEBUG_LEVEL >= 1) {
        printf("\n[RESULT] ===== DETECTIONS: %zu =====\n", objects.size());
        for (size_t i = 0; i < objects.size(); i++) {
            printf("[RESULT] [%zu] %-10s  conf=%.1f%%  box=(x=%.0f y=%.0f w=%.0f h=%.0f)\n",
                   i,
                   class_names[objects[i].label],
                   objects[i].prob * 100,
                   objects[i].rect.x, objects[i].rect.y,
                   objects[i].rect.width, objects[i].rect.height);
        }
        printf("[RESULT] ===========================\n\n");
    }

    return 0;
}

// =============================================================================
// DRAW — with colored boxes per class
// =============================================================================
int YoloV8::draw(cv::Mat& rgb, const std::vector<Object>& objects)
{
    // Per-class colors: Buffalo=blue, Elephant=green, Rhino=red, Zebra=yellow
    static const cv::Scalar class_colors[] = {
        cv::Scalar(255, 100, 0),    // Buffalo  — blue-orange
        cv::Scalar(0, 200, 0),      // Elephant — green
        cv::Scalar(0, 0, 255),      // Rhino    — red
        cv::Scalar(0, 200, 255),    // Zebra    — yellow
    };

    for (size_t i = 0; i < objects.size(); i++) {
        const Object& obj = objects[i];

        cv::Scalar color = (obj.label >= 0 && obj.label < NUM_CLASSES)
                           ? class_colors[obj.label]
                           : cv::Scalar(255, 255, 255);

        // Draw bounding box (thickness 2)
        cv::rectangle(rgb, obj.rect, color, 2);

        // Label text
        char text[256];
        sprintf(text, "%s %.1f%%", class_names[obj.label], obj.prob * 100);

        int baseLine = 0;
        cv::Size label_size = cv::getTextSize(text, cv::FONT_HERSHEY_SIMPLEX, 0.5, 1, &baseLine);

        int x = (int)obj.rect.x;
        int y = (int)obj.rect.y - label_size.height - baseLine;
        if (y < 0) y = 0;
        if (x + label_size.width > rgb.cols) x = rgb.cols - label_size.width;

        // Background rect for label
        cv::rectangle(rgb,
            cv::Rect(cv::Point(x, y),
                     cv::Size(label_size.width, label_size.height + baseLine)),
            color, -1);

        // Text in black
        cv::putText(rgb, text, cv::Point(x, y + label_size.height),
                    cv::FONT_HERSHEY_SIMPLEX, 0.5, cv::Scalar(0, 0, 0));
    }

    return 0;
}