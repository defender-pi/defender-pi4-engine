cmake_minimum_required(VERSION 3.10)
project(YoloV8)

set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Find dependencies
find_package(OpenCV REQUIRED)
find_package(OpenMP REQUIRED)
find_package(ncnn REQUIRED)

# Create executable
add_executable(YoloV8
    yolov8main.cpp
    yoloV8.cpp
)

# Link libraries
target_link_libraries(YoloV8
    ncnn
    ${OpenCV_LIBS}
    OpenMP::OpenMP_CXX
)
