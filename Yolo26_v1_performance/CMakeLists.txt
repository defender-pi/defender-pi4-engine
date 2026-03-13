cmake_minimum_required(VERSION 3.0)
project(YoloV8)

# -------------------------------------------------------------------
# C++ Standard
# -------------------------------------------------------------------
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# -------------------------------------------------------------------
# NCNN Path (WSL build)
# -------------------------------------------------------------------
set(ncnn_DIR "/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install/lib/cmake/ncnn")

# -------------------------------------------------------------------
# Find Packages
# -------------------------------------------------------------------
find_package(OpenCV REQUIRED)
find_package(OpenMP REQUIRED)
find_package(ncnn REQUIRED)

# -------------------------------------------------------------------
# Source Files
# -------------------------------------------------------------------
set(SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/metrics_logger.cpp
)

# -------------------------------------------------------------------
# Executable
# -------------------------------------------------------------------
add_executable(YoloV8 ${SOURCES})

# -------------------------------------------------------------------
# Link Libraries
# -------------------------------------------------------------------
target_link_libraries(YoloV8
    ncnn
    ${OpenCV_LIBS}
    OpenMP::OpenMP_CXX
)