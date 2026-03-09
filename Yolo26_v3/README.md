# YOLOv8 African Wildlife Defender Server v3

This project implements a real-time object detection system for African wildlife using YOLOv8 and the NCNN framework. It detects Buffalo, Elephant, Rhino, and Zebra in video streams.

## Features

- Real-time object detection using YOLOv8
- Optimized for NCNN inference engine
- Flask-based web server for streaming detected video
- CORS enabled for web access
- Tailscale integration for remote access
- RAM disk optimization for high performance

## Dependencies

- NCNN framework (https://github.com/Tencent/ncnn)
- OpenCV 4.x
- CMake 3.0+
- Python 3.x with Flask and flask-cors
- OpenMP (for parallel processing)

## Building the C++ Detector

1. Ensure NCNN and OpenCV are installed and built.

2. Update the `ncnn_DIR` in `CMakeLists.txt` to point to your NCNN installation:
   ```
   set(ncnn_DIR "/path/to/your/ncnn/build/install/lib/cmake/ncnn")
   ```

3. Create a build directory:
   ```bash
   mkdir build
   cd build
   ```

4. Configure with CMake:
   ```bash
   cmake ..
   ```

5. Build the executable:
   ```bash
   make
   ```

## Running the Server

1. Ensure the model files (`model.ncnn.param` and `model.ncnn.bin`) are in the same directory as the executable.

2. Run the Python server:
   ```bash
   python defender_server.py
   ```

3. Access the stream at `http://<local_ip>:5000` or `http://<tailscale_ip>:5000`

## Configuration

- Adjust detection confidence and NMS thresholds in the C++ code if needed.
- The server targets 30 FPS by default.
- Frames and detection data are stored in `/dev/shm/` for performance.

## Model

The model is trained to detect:
- Buffalo
- Elephant
- Rhino
- Zebra

## License

BSD 3-Clause License
To extract and run the network in Code::Blocks <br/>
$ mkdir *MyDir* <br/>
$ cd *MyDir* <br/>
$ wget https://github.com/Qengineering/YoloV8-ncnn-Raspberry-Pi-4/archive/refs/heads/main.zip <br/>
$ unzip -j master.zip <br/>
Remove master.zip, LICENSE and README.md as they are no longer needed. <br/> 
$ rm master.zip <br/>
$ rm LICENSE <br/>
$ rm README.md <br/> <br/>
Your *MyDir* folder must now look like this: <br/> 
parking.jpg <br/>
busstop.jpg <br/>
YoloV8.cpb <br/>
yoloV8main.cpp <br/>
yoloV8.cpp <br/>
yoloV8.h <br/>
yolov8s.bin <br/>
yolov8s.param <br/>
yolov8n.bin <br/>
yolov8n.param <br/>

------------

## Running the app.
To run the application load the project file YoloV8.cbp in Code::Blocks. More info or<br/> 
if you want to connect a camera to the app, follow the instructions at [Hands-On](https://qengineering.eu/deep-learning-examples-on-raspberry-32-64-os.html#HandsOn).<br/>

------------

### Thanks.
A more than special thanks to [***FeiGeChuanShu***](https://github.com/FeiGeChuanShu/ncnn-android-yolov8), who adapted the YoloV8 model to the ncnn framework.<br><br>
![output image]( https://qengineering.eu/github/test_busV8.webp )

------------

[![paypal](https://qengineering.eu/images/TipJarSmall4.png)](https://www.paypal.com/cgi-bin/webscr?cmd=_s-xclick&hosted_button_id=CPZTM5BB3FCYL) 


