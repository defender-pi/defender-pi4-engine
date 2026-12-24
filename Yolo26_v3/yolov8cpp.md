# Analysis report: `yoloV8.cpp` (ncnn detector for four wildlife classes)

**Commit:** [NOT FOUND: only one file supplied] · **Date:** 2026-12-23

## Index
| Block | Status |
|---|---|
| [Executive summary](#executive-summary) | done |
| [0 Inventory](#block-0-inventory) | done |
| [1 Architecture](#block-1-architecture-and-structure) | partial |
| [2 Algorithms](#block-2-algorithms-and-methods) | done |
| [3 Parameters](#block-3-parameter-and-factor-taxonomy) | done |
| [4 Tuning](#block-4-tuning-and-sensitivity) | done (none found) |
| [5 Reproducibility](#block-5-environment-and-reproducibility) | partial |
| [6 Evaluation](#block-6-evaluation-baselines-validity) | partial |
| [7 Engineering health](#block-7-engineering-health) | partial |
| [8 Verdict](#block-8-verdict) | done |
| 9 Paper outline | Not applicable (assumed internal documentation) |

**Assumptions:** embedded computer vision; internal documentation; target is Raspberry Pi 4.

**Evidence tags:** `[CODE function]` (function names replace line numbers because the file arrived as text) · `[RUN]` arithmetic re-run in Python, not the C++ · `[INFERRED]` · `[NOT FOUND]` · `[OWNER]` · `[WEB n]` external source, an added tag, listed at the end.

## Executive summary
- The post-processing is coherent for a raw four-class YOLO export: transpose, decode, per-class NMS, map back to the image.
- **Inference failures are reported as success with zero detections.** For a monitoring system this is the worst defect.
- The input image is not validated.
- The score range and model output layout are assumed, not checked.
- No accuracy or speed evidence was supplied.
- Licensing of the model needs a decision before commercial use.
- The C++ was not compiled or run.

## Coverage ledger
| Item | Status | Reason |
|---|---|---|
| `yoloV8.cpp` | read | supplied |
| `yoloV8.h`, `main`, build files | skipped | not supplied |
| `.param` / `.bin` model files, dataset, training config | skipped | not supplied |

## Resume here
Supply the header, `main`, the build file and the `.param` file, then revisit Blocks 1, 5 and 6.

---

## Block 0: Inventory
**In short**
- One C++ file using ncnn (Tencent's on-device neural network runtime) and OpenCV (image library). `[CODE includes]`
- Public methods: constructor, `load`, `detect`, `draw`. `[CODE YoloV8::*]`
- Classes: Buffalo, Elephant, Rhino, Zebra. `[CODE class_names]`
- Build system, tests and configs: `[NOT FOUND: the single file]`

**Subsystems:** model loading · preprocessing · inference · decoding · suppression · drawing.

**Gaps and risks:** types `Object` and `GridAndStride` are declared elsewhere.

**Questions for the owner:** Which parts did you write, and which came from the upstream example?

## Block 1: Architecture and structure
**In short**
- A *pipeline*: each stage feeds the next. That suits one-frame-at-a-time detection.
- `detect` does preprocessing, inference, suppression and coordinate mapping in one function.

```mermaid
flowchart LR
  A[BGR frame] --> B[Resize + pad to square] --> C[Scale by 1/255] --> D[ncnn: in0 to out0]
  D --> E[Transpose if needed] --> F[Decode + threshold] --> G[Per-class NMS] --> H[Map to original] --> I[Sort by area]
```

| Module | Input | Output |
|---|---|---|
| `load` | param path, bin path, size | 0 or -1 |
| `detect` | image, two thresholds | object list; always returns 0 |
| `generate_proposals` | output tensor | candidate boxes |
| `nms_sorted_bboxes` | sorted boxes | kept indices |
| `draw` | image, objects | annotated image |

- *Tensor* means a multi-dimensional array. The blobs are named `in0` and `out0`. `[CODE detect]`
- Dependency versions: `[NOT FOUND: includes only]`.
- Provenance: the header names Tencent (BSD-3-Clause) and a Q-engineering modification. `[CODE file header]`

**Gaps and risks:** `detect` is hard to test in parts. The class is named `YoloV8` while comments say it decodes YOLO26.

**Questions for the owner:** Is one detector shared between threads?

## Block 2: Algorithms and methods
**In short**
- *Letterboxing*: resize keeping aspect ratio, then pad to a square.
- *Anchor*: here, one output prediction slot.
- *NMS* (non-maximum suppression): drop a box that overlaps a stronger one.
- *IoU* (intersection over union): shared area divided by combined area.

**Steps** `[CODE detect, generate_proposals]`
1. `scale = T / max(W,H)`; resize; pad with value 114.
2. Convert BGR to RGB; multiply by 1/255.
3. For each anchor take the highest class score; keep it if `score >= prob_threshold`.
4. Convert centre/size `(cx, cy, w, h)` to corner/size.
5. Sort by score; run greedy NMS separately per class.
6. `x_original = (x - wpad/2) / scale`, likewise for y; clamp to the image.

At T = 416 the grids are 52², 26², 13² = **3549 anchors**. `[RUN]` The grid coordinates and strides are never read during decoding; only the count is used. So the code assumes boxes are already in input pixels. `[CODE generate_proposals]`

NMS is required here: the Ultralytics NCNN export gives raw predictions, not NMS-free output. `[WEB 1]`

**Complexity** (N anchors, C classes, P proposals, K kept, T input size)
| Stage | Time | Space |
|---|---|---|
| Resize, pad, normalise | O(WH + T²) at most | O(T²) |
| Transpose, decode | O(N·C) | O(N·C) |
| Quicksort | O(P log P) average, O(P²) worst | O(P) worst stack |
| NMS | O(P·K), O(P²) worst | O(P) |
| Network inference | depends on model | depends on model |

**Optimisations present:** 4 threads. Suspected bottleneck is inference. `[INFERRED]` Nothing was measured.

**Minor waste:** proposals are sorted globally and again per class; the NMS inner loop has no `break`; the grid is rebuilt and copied every frame.

**Gaps and risks:** `fast_exp` and `sigmoid` are never called in the pipeline (`sigmoid` has no caller). If re-enabled, `fast_exp` has up to about 4.4% relative error over -10 to 10. `[RUN]`

**Questions for the owner:** Have you confirmed `out0` scores lie in 0 to 1?

## Block 3: Parameter and factor taxonomy
**In short:** most settings are hardcoded.

**Fixed constants**
| Name | Value | Location | Effect | Change by |
|---|---|---|---|---|
| strides | 8, 16, 32 | `detect` | anchor count | must match model |
| padding | 114 | `detect` | border grey | must match training |
| normalisation | 1/255 | `load` | input range | must match training |
| mean | 0 | `load` | unused (null is passed) | delete |
| classes | 4 | `class_names`, `detect` | silently drops class index 4+ | derive from one source |

**Independent variables:** camera resolution, lighting, distance to animal, scene. `[INFERRED]`

**Tunable settings**
| Name | Default | Location | Effect |
|---|---|---|---|
| `target_size` | [NOT FOUND] | `load` argument | accuracy against speed; keep a multiple of 32 and match the export |
| `prob_threshold` | [NOT FOUND: header absent] | `detect` | misses against false alarms |
| `nms_threshold` | [NOT FOUND] | `detect` | duplicate boxes against merged neighbours |
| `num_threads` | 4 | `load` | latency, heat |
| fp16 / int8 options | off | `load` | precision, speed, memory |

**Learned parameters:** network weights in the `.bin` file.

**Control variables for comparisons:** same images, thresholds, input size, board, cooling and build flags.

**Magic numbers to move to config:** 4 threads, 4 classes, 114, strides, the 256-byte label buffer.

## Block 4: Tuning and sensitivity
**In short:** search space, budget, validation split and ablations are all `[NOT FOUND]`.

**PROPOSED experiment** (an *ablation* changes one factor to see its effect)
| Factor | Values |
|---|---|
| `prob_threshold` | 0.05 to 0.80, step 0.05 |
| `nms_threshold` | 0.3 to 0.7, step 0.1 |
| `target_size` | 320, 416, 640, each with a matching export |
| fp16 | off, on |

Choose thresholds on a validation set and report once on an untouched test set. Split by camera site or video, so near-identical frames cannot appear on both sides (*data leakage*).

## Block 5: Environment and reproducibility
**In short:** an outside engineer cannot reproduce this yet.

| Item | State |
|---|---|
| Hardware | Pi 4, 4 cores `[CODE load comment]`; RAM, camera, cooling `[OWNER]` |
| OS, compiler, ncnn and OpenCV versions | `[NOT FOUND: the single file]` |
| Model files, checksums, export command | `[NOT FOUND]` |
| Randomness | none in this file; multi-threaded floating point may differ slightly `[INFERRED]` |

**Steps from clean clone:** all unverified, because no build file was supplied.

**Gaps and risks:** `uint32_t`, `FLT_MAX`, `printf` and `std::sort` rely on headers not included directly here (`<cstdint>`, `<cfloat>`, `<cstdio>`, `<algorithm>`).

**Questions for the owner:** What is the exact export command and Ultralytics version?

## Block 6: Evaluation, baselines, validity
**In short:** no metrics or baselines were supplied.

**Metrics to record**
- Precision = TP / (TP + FP); recall = TP / (TP + FN), where TP, FP, FN are true positives, false alarms and misses.
- mAP@0.5:0.95: average precision over classes and IoU thresholds.
- Latency p50 and p95 per stage; frames per second; temperature; watts.

**Baseline:** the same model run in Python on the same images, at the same size and thresholds.

**Validity threats**
- Internal: C++ and Python preprocessing may differ; Pi heat throttling may distort timing.
- External: zoo or internet photos may not represent night, rain, occlusion or distant animals.
- Construct: high mAP does not prove timely warnings. Measure missed events and false alarms per day.

**Geometry** `[RUN]`: at 640×480, 25% of the input is padding. At 16:9 it is 43.8%. A 1280-wide frame shrinks to 0.325 scale, so small, distant animals lose detail.

## Block 7: Engineering health
**In short:** reliability is the weak point.

| Area | Finding |
|---|---|
| Errors | `ex.input` and `ex.extract` results ignored; `detect` always returns 0 |
| Errors | tensor mismatch only prints a message |
| Input | no check for empty image or 8-bit 3-channel format |
| Input | an empty image leads to division by zero and an invalid integer conversion |
| Input | no row stride is passed, so a cropped (non-continuous) OpenCV image would be read wrongly |
| Naming | parameter `rgb` must actually be BGR for the conversion to be correct |
| Bounds | `draw` indexes `class_names[obj.label]` unchecked; use `snprintf` |
| Security | model files are trusted input; store them read-only and verify checksums |
| Secrets | none seen in this file |
| Tests, monitoring | `[NOT FOUND: the single file]` |
| Licence | keep the BSD-3 notice. Ultralytics states its code and trained models are AGPL-3.0 by default, with a paid Enterprise licence as the alternative `[WEB 2]`. Whether this applies depends on your model's origin `[OWNER]`. Get legal advice before selling. |

**Suggested fix (not applied, not compiled)**
```cpp
if (rgb.empty() || rgb.type() != CV_8UC3) return -1;
cv::Mat bgr = rgb.isContinuous() ? rgb : rgb.clone();
// ... preprocessing uses bgr.data ...
if (ex.input("in0", in_pad) != 0) return -2;
if (ex.extract("out0", out) != 0 || out.empty()) return -3;
```
Also make `generate_proposals` return a status, and have the caller check it.

## Block 8: Verdict
**Reasonable prototype; not yet dependable for unattended monitoring.**

| # | Severity | Evidence | Impact | Fix | Effort |
|---|---|---|---|---|---|
| 1 | Critical | ignored return codes | blind system looks healthy | propagate errors, add heartbeat | hours |
| 2 | High | no input checks | crash or garbage | validate frame | hours |
| 3 | High | no evaluation | accuracy unknown | labelled test set | days |
| 4 | High if commercial | `[WEB 2]` | legal exposure | confirm model origin, choose licence | days |
| 5 | Medium | shape assumptions | wrong or missing boxes | assert shape and class count at load or first frame | hours |
| 6 | Medium | score range only asserted in a comment | thresholds meaningless if raw logits | parity test against Python | hours |
| 7 | Medium | letterbox geometry | distant animals missed | measure recall by object size | days |
| 8 | Medium | per-class NMS | one animal can get two species labels | decide an alert rule | hours |
| 9 | Medium | missing build and model records | not reproducible | pin versions and checksums | hours |
| 10 | Low | dead code, misleading names | maintenance errors | clean up after tests exist | hours |

**Supported claims:** the file implements a four-class ncnn detection post-processing pipeline.
**Unsupported claims:** real-time speed, any accuracy level, field reliability.

**Next actions**
1. Fix findings 1 and 2.
2. Write a parity test on 20 images against Python.
3. Time each stage on the Pi.

**Could not verify:** compilation, runtime behaviour, model output, thresholds, header contents.

## Sources (seen as search excerpts)
1. https://docs.ultralytics.com/integrations/ncnn
2. https://www.ultralytics.com/license