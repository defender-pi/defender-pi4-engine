# cmake_minimum_required(VERSION 3.0)
# project(YoloV8)

# # --- POINT CMAKE TO YOUR NEW WSL NCNN BUILD ---


# set(ncnn_DIR "/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install/lib/cmake/ncnn")

# find_package(OpenCV REQUIRED)
# find_package(OpenMP REQUIRED)
# find_package(ncnn REQUIRED)

# set(CMAKE_CXX_STANDARD 11)

# # Matches your exact filenames (yolov8main.cpp with lowercase v)
# add_executable(YoloV8 
#     ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp 
#     ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
# )

# target_link_libraries(YoloV8 ncnn ${OpenCV_LIBS} OpenMP::OpenMP_CXX)



cmake_minimum_required(VERSION 3.10)
project(DEFENDER_YoloV8)

# --- EXACT PATHS FROM YOUR WSL SYSTEM ---
set(ncnn_DIR "/mnt/c/Users/Swarag/defender/ncnn/ncnn/build/install/lib/cmake/ncnn")
set(OpenCV_DIR "/usr/lib/x86_64-linux-gnu/cmake/opencv4")

# Find required packages
find_package(OpenCV REQUIRED)
find_package(ncnn REQUIRED)

# Use C++17 for standard threading 
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Matches your exact filenames
add_executable(YoloV8 
    ${CMAKE_CURRENT_SOURCE_DIR}/yolov8main.cpp 
    ${CMAKE_CURRENT_SOURCE_DIR}/yoloV8.cpp
)

# Enable aggressive CPU optimizations for WSL host
if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    target_compile_options(YoloV8 PRIVATE -O3 -march=native)
endif()

# Link NCNN and OpenCV
target_link_libraries(YoloV8 ncnn ${OpenCV_LIBS})