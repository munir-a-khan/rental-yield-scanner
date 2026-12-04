cmake_minimum_required(VERSION 3.15)
project(rys_quote VERSION 1.0.0 LANGUAGES C)
include(GNUInstallDirs)
include(CTest)

add_library(rysquote SHARED src/rys_quote.c)
add_library(rysquote_static STATIC src/rys_quote.c)
set_target_properties(rysquote PROPERTIES VERSION 1.0.0 SOVERSION 1)
if(NOT WIN32)
    set_target_properties(rysquote_static PROPERTIES OUTPUT_NAME rysquote)
endif()
target_compile_definitions(rysquote PRIVATE RYS_BUILD_DLL)
foreach(target rysquote rysquote_static)
    set_target_properties(${target} PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
    if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(${target} PRIVATE -ffp-contract=off)
    elseif(MSVC)
        target_compile_options(${target} PRIVATE /fp:strict)
    endif()
    target_include_directories(${target} PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
        $<INSTALL_INTERFACE:${CMAKE_INSTALL_INCLUDEDIR}>)
endforeach()

if(BUILD_TESTING)
    add_executable(rys_quote_smoke tests/consumer.c)
    target_link_libraries(rys_quote_smoke PRIVATE rysquote_static)
    set_target_properties(rys_quote_smoke PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
    add_test(NAME rys_quote_consumer COMMAND rys_quote_smoke)
endif()

install(TARGETS rysquote rysquote_static
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(FILES include/rys_quote.h DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})
