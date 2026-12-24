# DEFENDER — Technical Architecture Notes & Engineering Observations

## 1. Beyond Object Detection: A Multi-Component Edge-AI System
An interesting characteristic of DEFENDER is that its architecture extends beyond running a neural network on an edge device.

The project brings together several engineering domains:

- Computer vision and deep learning inference.
- C++ application development.
- Python-based camera and network communication.
- Embedded systems and servo control.
- Performance benchmarking.
- Runtime monitoring and experimental instrumentation.

These components address different parts of the same engineering problem: how to execute an AI-based detection workflow on constrained hardware while observing its operational behaviour.

## 2. Separation of Inference and Image Acquisition
One of the more meaningful architectural decisions is the separation of camera acquisition from model inference.

Instead of making the C++ inference engine responsible for directly acquiring camera frames, the system uses a Python client to capture, resize and encode images before transmitting them to the inference server.

This creates a distributed processing arrangement:

- The camera client handles image acquisition.
- The TCP communication layer transfers frames.
- The C++ application performs model inference.
- Detection results are transmitted back to the client.
- The client handles visualization.

This separation makes it possible to change the camera source or inference host without necessarily redesigning the entire detection engine.

It also introduces additional engineering considerations, including network overhead, serialization, communication failures and request-response latency.

## 3. Edge Inference Optimization
The use of NCNN is particularly relevant to the project's deployment objectives.

Rather than depending exclusively on a full Python deep-learning environment, the primary inference implementation uses C++ and NCNN.

This approach is relevant to edge-computing environments where memory consumption, CPU utilization, startup overhead and inference latency matter.

The project also maintains model benchmarking implementations for PyTorch, ONNX and NCNN, allowing different deployment approaches to be evaluated.

An important distinction is that a smaller or faster inference runtime does not automatically guarantee better end-to-end performance. Image preprocessing, JPEG encoding, network transfer and rendering can all contribute to total response time.

## 4. An Experimental Instrumentation Layer
Perhaps the most interesting extension of DEFENDER is its instrumentation framework.

Instead of treating FPS as the only measure of system performance, the framework attempts to observe the application at several levels.

### Application-level measurements

- Camera capture duration.
- Image resizing and JPEG encoding time.
- TCP transmission duration.
- Response waiting time.
- Detection response processing.
- Frame completion and throughput.

### System-level measurements

- CPU utilization.
- Memory consumption.
- Process resource usage.
- CPU frequency.
- Thermal measurements.
- Raspberry Pi throttling indicators.

### Network-level measurements

- Interface throughput.
- TCP retransmission counters.
- Connection uptime.
- Reconnection events.
- Application request-response duration.

### Experimental evaluation
The offline evaluation components also address:

- Detection accuracy.
- Robustness.
- Reliability.
- Power and energy measurements.
- Experiment reporting.

This creates a foundation for evaluating not only whether the detector works, but also how the complete system behaves under different operating conditions.

## 5. Bounded and Asynchronous Telemetry Collection
An important implementation detail is that telemetry collection is designed to avoid directly performing CSV or SQLite writes inside the inference-processing path.

The Python collector uses a bounded queue and a background persistence worker.

The C++ profiler also uses bounded queueing and background writing.

This is a meaningful design choice because synchronous disk operations in a real-time processing loop can introduce unwanted latency.

The framework additionally accounts for queue overflow, sampling intervals and collection failures.

This is particularly relevant when evaluating an edge application where the monitoring system itself should not significantly distort the performance being measured.

## 6. Experiment Reproducibility
The experiment-management component introduces experiment IDs, session IDs, configuration metadata and structured output.

This makes it possible to distinguish between different experimental executions instead of combining all collected measurements into an unstructured log.

The shared telemetry schema also establishes common fields for measurements from different components.

This is a useful foundation for comparing runs, analyzing performance changes and preparing technical reports.

## 7. Multi-Dimensional Performance Evaluation
Another interesting direction is the project's recognition that inference performance and system performance are not interchangeable.

For example:

- High FPS does not necessarily mean low end-to-end latency.
- Low inference latency does not necessarily mean low network latency.
- Low average CPU utilization does not guarantee thermal stability.
- A successful detection does not necessarily imply reliable operation over extended periods.

The frame-flow analyzer is particularly useful because it distinguishes captured, submitted, processed and completed frames.

This provides a more meaningful view of throughput and frame loss than relying on a single FPS measurement.

## 8. Embedded Tracking Extension
The Arduino-based pan-tilt subsystem adds a physical-control dimension to the project.

Detection coordinates can be used to calculate the movement required to orient a camera toward a target.

This connects computer vision with embedded control systems.

The important distinction is between object detection and object tracking: identifying an object in an individual frame is not equivalent to maintaining a persistent identity across multiple frames.

The current pan-tilt prototype should therefore be described as coordinate-based target following rather than a complete multi-object tracking system.

## 9. What Makes the Architecture Interesting
The project's most valuable engineering characteristic is the combination of:

1. A lightweight edge-inference implementation.
2. A distributed camera-to-inference workflow.
3. A separate embedded tracking prototype.
4. Multiple model deployment formats for benchmarking.
5. Application and system-level instrumentation.
6. Structured experiment management and offline evaluation.

Together, these components provide a platform for exploring edge-AI deployment as a systems-engineering problem rather than treating it exclusively as a machine-learning problem.

## 10. Further Engineering Opportunities
The existing architecture provides several opportunities for future development:

- Introduce persistent object tracking across frames.
- Improve TCP framing and communication recovery.
- Implement automated process health checks and restart policies.
- Connect the C++ profiler directly to the common experiment lifecycle.
- Improve experiment configuration validation.
- Establish reproducible hardware-specific benchmarking procedures.
- Integrate the pan-tilt controller with the main inference workflow.
- Compare detection accuracy and resource consumption across deployment formats.
- Conduct extended thermal and endurance testing.

## Conclusion
DEFENDER is best understood as an edge-AI experimentation and wildlife detection platform with an inference pipeline, network-based image processing, an embedded tracking prototype and a developing performance-evaluation framework.

Its distinguishing technical direction is the attempt to evaluate the complete deployment system, including the software and hardware surrounding the neural network.

That systems-level perspective is particularly important for real-world edge-AI applications, where model accuracy is only one part of successful deployment.
