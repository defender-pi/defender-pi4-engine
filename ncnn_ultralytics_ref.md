# Ultralytics YOLO and NCNN: Relevant Notes

*Source: [Ultralytics NCNN integration documentation](https://docs.ultralytics.com/integrations/ncnn/). This summary reflects the documentation text provided in the chat.*

## What NCNN is

NCNN is Tencent’s neural network inference framework for phones, embedded boards, and desktop computers. Ultralytics can export supported YOLO models to NCNN for deployment. The export produces a directory containing a `.param` network graph and a `.bin` weights file. ([Ultralytics NCNN integration](https://docs.ultralytics.com/integrations/ncnn/))

## Exported model files

An exported model directory can include:

- `model.ncnn.param` — network graph
- `model.ncnn.bin` — model weights
- `model_ncnn.py` — generated example inference script
- `metadata.yaml` — class names, task, input size, stride, and export arguments

The documentation says the model input is one RGB image in channels-first format, `float32`, scaled to 0–1, with a fixed exported input size and no batch dimension at the NCNN model level. ([Ultralytics NCNN integration](https://docs.ultralytics.com/integrations/ncnn/))

## Precision and supported export settings

Ultralytics documents FP32 and FP16 weight exports. FP16 stores smaller weights; input and outputs remain `float32`. The supplied documentation states that NCNN export does not support INT8 quantization. It also describes the export input size as fixed and says dynamic input size and batch sizes other than 1 are unsupported. ([Ultralytics NCNN integration](https://docs.ultralytics.com/integrations/ncnn/))

## Output processing matters

For detection, segmentation, pose, and oriented bounding box models, NCNN returns raw predictions. The application must apply non-maximum suppression (NMS) itself when using NCNN directly. The Ultralytics `YOLO` wrapper handles the output layout and NMS when loading the exported model directory. ([Ultralytics NCNN integration](https://docs.ultralytics.com/integrations/ncnn/))

This is relevant to DEFENDER: its C++ decoder and NMS need to match the actual model export’s output shape and conventions. A successful NCNN model load or successful compilation does not by itself verify correct detections.

## CPU and Vulkan deployment

NCNN can run on CPUs and can use GPUs through Vulkan. The documentation cautions that Vulkan is not always faster than CPU inference, so both paths should be measured on the target device. Selecting a Vulkan device requires an index such as `vulkan:0`, and that device should be checked because it may be a software renderer rather than a hardware GPU. ([Ultralytics NCNN integration](https://docs.ultralytics.com/integrations/ncnn/))

## Relevance to DEFENDER research

When documenting the DEFENDER model, record:

- The model export format and weight precision (FP32 or FP16)
- Export input size and preprocessing steps
- The NCNN and PNNX versions, if the model was exported with Ultralytics
- The output tensor shape and the decoder/NMS implementation
- Whether the benchmark used CPU or Vulkan, and the actual device name
- Accuracy and timing results for the exact model and settings tested

The documentation’s sample timings and accuracy results are for its own test models and hardware. They should not be presented as DEFENDER measurements. Cite the Ultralytics documentation for NCNN behavior and export details, and report DEFENDER’s own measurements separately.