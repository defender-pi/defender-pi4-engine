cmake_minimum_required(VERSION 3.0)
project(YoloV8)

# --- POINT CMAKE TO YOUR NEW WSL NCNN BUILD ---


set(ncnn_DIR "/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install/lib/cmake/ncnn")

find_package(OpenCV REQUIRED)
find_package(OpenMP REQUIRED)
find_package(ncnn REQUIRED)

set(CMAKE_CXX_STANDARD 11)

# Matches your exact filenames (yolov8main.cpp with lowercase v)
add_executable(YoloV8 
    ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp 
    ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
)

target_link_libraries(YoloV8 ncnn ${OpenCV_LIBS} OpenMP::OpenMP_CXX)
