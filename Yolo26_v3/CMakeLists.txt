cmake_minimum_required(VERSION 3.0)
project(YoloV8)

# --- POINT CMAKE TO YOUR NEW WSL NCNN BUILD ---


if(NOT DEFINED ncnn_DIR)
    set(ncnn_DIR "/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install/lib/cmake/ncnn")
endif()

find_package(OpenCV REQUIRED)
find_package(OpenMP REQUIRED)
find_package(ncnn REQUIRED)
find_package(Threads REQUIRED)

set(CMAKE_CXX_STANDARD 11)

option(ENABLE_PROFILING "Enable optional DEFENDER C++ profiler" OFF)
if(ENABLE_PROFILING)
    set(PROFILING_DEFINE 1)
else()
    set(PROFILING_DEFINE 0)
endif()

# Matches your exact filenames (yolov8main.cpp with lowercase v)
add_executable(YoloV8 
    ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp 
    ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/../instrumentation/cpp/profiler.cpp
)

target_include_directories(
    YoloV8
    PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/../instrumentation/cpp
)

target_compile_definitions(
    YoloV8
    PRIVATE
        ENABLE_PROFILING=${PROFILING_DEFINE}
)

target_link_libraries(
    YoloV8
    ncnn
    ${OpenCV_LIBS}
    OpenMP::OpenMP_CXX
    Threads::Threads
)
