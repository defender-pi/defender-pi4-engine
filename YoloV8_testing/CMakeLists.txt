cmake_minimum_required(VERSION 3.0)
project(YoloV8)

find_package(OpenCV REQUIRED)
find_package(OpenMP REQUIRED)
find_package(ncnn REQUIRED)

set(CMAKE_CXX_STANDARD 11)

# UPDATED: Matches your exact filenames (yolov8main.cpp with lowercase v)
add_executable(YoloV8 
    ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp 
    ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
)

target_link_libraries(YoloV8 ncnn ${OpenCV_LIBS} OpenMP::OpenMP_CXX)
