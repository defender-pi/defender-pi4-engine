cmake_minimum_required(VERSION 3.0)
project(defender_cpp_profiler CXX)

set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)

add_library(defender_cpp_profiler STATIC profiler.cpp)
target_include_directories(
    defender_cpp_profiler
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}
)
target_link_libraries(defender_cpp_profiler Threads::Threads)

option(BUILD_PROFILER_TESTS "Build C++ profiler tests" ON)
if(BUILD_PROFILER_TESTS)
    add_executable(profiler_test tests/profiler_test.cpp)
    target_link_libraries(profiler_test defender_cpp_profiler)
endif()
