cmake_minimum_required(VERSION 3.16)
project(benchmark_ncnn CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# ncnn install path
set(NCNN_ROOT "$ENV{HOME}/ncnn/build/install"
    CACHE PATH "Path to ncnn install prefix")

# OpenCV
find_package(OpenCV REQUIRED)

# Try to find ncnn config
find_package(ncnn QUIET
    PATHS "${NCNN_ROOT}/lib/cmake/ncnn"
          "${NCNN_ROOT}"
    NO_DEFAULT_PATH
)

if (NOT ncnn_FOUND)
    message(STATUS "ncnn CMake config not found – using manual target")

    add_library(ncnn STATIC IMPORTED)
    set_target_properties(ncnn PROPERTIES
        IMPORTED_LOCATION             "${NCNN_ROOT}/lib/libncnn.a"
        INTERFACE_INCLUDE_DIRECTORIES "${NCNN_ROOT}/include/ncnn"
    )

    find_package(Threads REQUIRED)

    set_property(TARGET ncnn APPEND PROPERTY
        INTERFACE_LINK_LIBRARIES Threads::Threads ${CMAKE_DL_LIBS}
    )
endif()

add_executable(benchmark_ncnn scripts/benchmark_ncnn.cpp)

target_link_libraries(benchmark_ncnn
    PRIVATE
        ncnn
        ${OpenCV_LIBS}
)
