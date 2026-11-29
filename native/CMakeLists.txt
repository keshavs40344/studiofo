cmake_minimum_required(VERSION 3.20)
project(vactior_media_worker VERSION 0.1.0 LANGUAGES CXX)

add_executable(vactior-media-worker src/media_worker.cpp)
target_compile_features(vactior-media-worker PRIVATE cxx_std_20)
set_target_properties(vactior-media-worker PROPERTIES
    CXX_STANDARD 20
    CXX_STANDARD_REQUIRED YES
    CXX_EXTENSIONS NO
)
if(MSVC)
    target_compile_options(vactior-media-worker PRIVATE /W4 /permissive- /EHsc)
    target_compile_definitions(vactior-media-worker PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN)
else()
    target_compile_options(vactior-media-worker PRIVATE -Wall -Wextra -Wpedantic)
endif()
