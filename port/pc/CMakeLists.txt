cmake_minimum_required(VERSION 3.20)
project(BattleTanxGA_PC LANGUAGES C CXX)

include(FetchContent)

set(BTGA_NET_BUILD_TESTS OFF CACHE BOOL "" FORCE)
FetchContent_Declare(btga_networking
    GIT_REPOSITORY https://github.com/TheGh0stShip/BattleTanx-Global-Assault-Networking.git
    GIT_TAG 24ba082051cae4076869ae087fb7371073b605ef)
FetchContent_MakeAvailable(btga_networking)

FetchContent_Declare(nlohmann_json
    GIT_REPOSITORY https://github.com/nlohmann/json.git
    GIT_TAG v3.11.3
    GIT_SHALLOW TRUE)
FetchContent_MakeAvailable(nlohmann_json)

option(BTGA_BUILD_RECOMP "Compile locally generated N64Recomp output" OFF)
option(BTGA_BUILD_RUNTIME_PROBE "Link the translated game against N64ModernRuntime" OFF)
option(BTGA_BUILD_RT64 "Build the optional RT64 renderer adapter" OFF)
set(BTGA_N64_RUNTIME_ROOT "${CMAKE_SOURCE_DIR}/../../.deps/N64ModernRuntime" CACHE PATH
    "Path to an N64ModernRuntime checkout")

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(btga_pc_core
    src/bootstrap_recovery.cpp
    src/campaign_presentation.cpp
    src/campaign_replay.cpp
    src/client_resync.cpp
    src/authority_health.cpp
    src/authority_lease.cpp
    src/authoritative_session.cpp
    src/authoritative_server.cpp
    src/authoritative_replica.cpp
    src/translated_authority.cpp
    src/controller_pak.cpp
    src/dedicated_resume.cpp
    src/gameplay_digest.cpp
    src/gameplay_snapshot.cpp
    src/game.cpp
    src/input_sync.cpp
    src/lzari.cpp
    src/master_client.cpp
    src/model_capture.cpp
    src/model_replacement.cpp
    src/online_bootstrap.cpp
    src/online_local_view.cpp
    src/online_multiplayer.cpp
    src/pc_settings.cpp
    src/recovery_barrier.cpp
    src/rom.cpp
    src/sha256.cpp
    src/snapshot_transfer.cpp
    src/texture_packs.cpp
    src/udp_online_io.cpp
    src/world.cpp
)
target_include_directories(btga_pc_core PUBLIC include)
target_link_libraries(btga_pc_core PUBLIC BattleTanxGA::NetProtocol)
target_link_libraries(btga_pc_core PRIVATE nlohmann_json::nlohmann_json)
if(WIN32)
    target_sources(btga_pc_core PRIVATE src/http_client_win32.cpp)
    target_link_libraries(btga_pc_core PUBLIC ws2_32 PRIVATE winhttp)
else()
    find_package(OpenSSL REQUIRED)
    target_sources(btga_pc_core PRIVATE src/http_client_openssl.cpp)
    target_link_libraries(btga_pc_core PRIVATE OpenSSL::SSL OpenSSL::Crypto)
endif()
target_compile_options(btga_pc_core PRIVATE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall;-Wextra;-Wpedantic;-Werror>
    $<$<CXX_COMPILER_ID:MSVC>:/W4;/WX>
)

add_executable(battletanx_ga_pc src/main.cpp)
target_link_libraries(battletanx_ga_pc PRIVATE btga_pc_core)

if(WIN32)
    target_sources(battletanx_ga_pc PRIVATE src/platform_win32.cpp)
    target_link_libraries(battletanx_ga_pc PRIVATE user32 gdi32)
else()
    find_package(X11 REQUIRED)
    target_sources(battletanx_ga_pc PRIVATE src/platform_x11.cpp)
    target_link_libraries(battletanx_ga_pc PRIVATE X11::X11)
endif()

enable_testing()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
        add_executable(btga_campaign_smoke tests/campaign_smoke.cpp)
        target_link_libraries(btga_campaign_smoke PRIVATE btga_pc_core)
        add_test(NAME btga_campaign_smoke COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/campaign_qa.py" synthetic
            --binary "$<TARGET_FILE:btga_campaign_smoke>")
        set_tests_properties(btga_campaign_smoke PROPERTIES TIMEOUT 20)
    endif()
endif()
add_executable(btga_pc_tests tests/core_tests.cpp)
target_link_libraries(btga_pc_tests PRIVATE btga_pc_core)
add_test(NAME btga_pc_core COMMAND btga_pc_tests)
add_executable(btga_campaign_presentation_tests tests/campaign_presentation_tests.cpp)
target_link_libraries(btga_campaign_presentation_tests PRIVATE btga_pc_core)
add_test(NAME btga_campaign_presentation COMMAND btga_campaign_presentation_tests)

add_executable(btga_model_capture_tests tests/model_capture_tests.cpp)
target_link_libraries(btga_model_capture_tests PRIVATE btga_pc_core)
add_test(NAME btga_model_capture COMMAND btga_model_capture_tests)
add_executable(btga_model_replacement_tests tests/model_replacement_tests.cpp)
target_link_libraries(btga_model_replacement_tests PRIVATE btga_pc_core)
add_test(NAME btga_model_replacement COMMAND btga_model_replacement_tests
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/scout-wedge.hull"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/diagnostic-box.hull"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/scout-vehicle"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/diagnostic-vehicle"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/scout-v2-standard"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/demo/scout-v2-enhanced"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/modernized/cinder-standard"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/modernized/cinder-enhanced"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/modernized/breakwater-native"
    "${CMAKE_CURRENT_SOURCE_DIR}/../../assets/modernized/breakwater/freight-pod.hull")

add_executable(btga_bootstrap_recovery_tests tests/bootstrap_recovery_tests.cpp)
target_link_libraries(btga_bootstrap_recovery_tests PRIVATE btga_pc_core)
add_test(NAME btga_bootstrap_recovery COMMAND btga_bootstrap_recovery_tests)

add_executable(btga_pc_synchronization_soak tests/synchronization_soak.cpp)
target_link_libraries(btga_pc_synchronization_soak PRIVATE btga_pc_core)
add_test(NAME btga_pc_synchronization_soak COMMAND btga_pc_synchronization_soak)

add_executable(btga_authoritative_server_soak tests/authoritative_server_soak.cpp)
target_link_libraries(btga_authoritative_server_soak PRIVATE btga_pc_core)
add_test(NAME btga_authoritative_server_soak COMMAND btga_authoritative_server_soak)

add_executable(btga_canonical_journal_soak tests/canonical_journal_soak.cpp)
target_link_libraries(btga_canonical_journal_soak PRIVATE btga_pc_core)
add_test(NAME btga_canonical_journal_soak COMMAND btga_canonical_journal_soak)

if(UNIX)
    add_test(
        NAME btga_linux_dedicated_supervisor
        COMMAND sh ${CMAKE_CURRENT_SOURCE_DIR}/tests/test_dedicated_supervisor.sh)
endif()

add_executable(btga_pc_live_multiplayer_test tests/live_multiplayer_test.cpp)
target_link_libraries(btga_pc_live_multiplayer_test PRIVATE btga_pc_core)

add_executable(btga_pc_native_online_e2e tests/native_online_e2e.cpp)
target_link_libraries(btga_pc_native_online_e2e PRIVATE btga_pc_core)

# Headless protocol participant used by local/CI dedicated-server tests. It
# binds one authenticated seat, streams distinctive inputs and verifies the
# canonical frames emitted by the real authoritative simulation.
add_executable(btga_dedicated_client_bot tests/dedicated_client_bot.cpp)
target_link_libraries(btga_dedicated_client_bot PRIVATE btga_pc_core)

option(BTGA_TEST_SHUTDOWN "Exercise pinned Linux guest workers without game data" OFF)
if(BTGA_TEST_SHUTDOWN AND CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_subdirectory("${BTGA_N64_RUNTIME_ROOT}" "${CMAKE_BINARY_DIR}/N64ModernRuntime")
    include(recomp/shutdown.cmake)
    add_executable(btga_shutdown_test tests/shutdown.cpp recomp/runtime_patches.cpp)
    target_include_directories(btga_shutdown_test PRIVATE include "${BTGA_N64_RUNTIME_ROOT}/N64Recomp/include")
    target_compile_options(btga_shutdown_test PRIVATE -ffunction-sections -fdata-sections -fno-strict-aliasing)
    target_link_options(btga_shutdown_test PRIVATE -Wl,--gc-sections
        -Wl,--wrap=_Z19run_thread_functionPhmmm -Wl,--wrap=yield_self_1ms -Wl,--wrap=munmap)
    target_link_libraries(btga_shutdown_test PRIVATE librecomp ultramodern btga_pc_core)
    add_test(NAME shutdown_watchdog COMMAND "${CMAKE_COMMAND}"
        "-DTEST_BINARY=$<TARGET_FILE:btga_shutdown_test>" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/shutdown_timeout.cmake")
    set_tests_properties(shutdown_watchdog PROPERTIES TIMEOUT 12 ENVIRONMENT "BTGA_SHUTDOWN_TRACE=1")
    foreach(case RANGE 0 22)
        add_test(NAME shutdown_${case} COMMAND btga_shutdown_test ${case})
        set_tests_properties(shutdown_${case} PROPERTIES TIMEOUT 5 ENVIRONMENT "BTGA_SHUTDOWN_TRACE=1")
    endforeach()
endif()

if(BTGA_BUILD_RECOMP)
    set(BTGA_RECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/recomp/generated/functions")
    set(BTGA_RECOMP_HEADER "${BTGA_RECOMP_DIR}/funcs.h")
    set(BTGA_RECOMP_INCLUDE "${BTGA_N64_RUNTIME_ROOT}/N64Recomp/include")
    set(BTGA_RECOMP_CONFIG "${CMAKE_CURRENT_SOURCE_DIR}/recomp/btga.toml")
    set(BTGA_RECOMP_CONFIG_HASH "${CMAKE_CURRENT_SOURCE_DIR}/recomp/generated/btga.toml.sha256")

    if(NOT EXISTS "${BTGA_RECOMP_HEADER}")
        message(FATAL_ERROR
            "Generated recompilation output is missing. Run port/pc/recomp/prepare.sh first.")
    endif()
    if(NOT EXISTS "${BTGA_RECOMP_CONFIG_HASH}")
        message(FATAL_ERROR
            "Generated recompilation output has no configuration fingerprint. "
            "Rerun port/pc/recomp/prepare.sh (or setup-windows.ps1).")
    endif()
    file(SHA256 "${BTGA_RECOMP_CONFIG}" BTGA_RECOMP_EXPECTED_HASH)
    file(READ "${BTGA_RECOMP_CONFIG_HASH}" BTGA_RECOMP_GENERATED_HASH)
    string(STRIP "${BTGA_RECOMP_GENERATED_HASH}" BTGA_RECOMP_GENERATED_HASH)
    if(NOT BTGA_RECOMP_GENERATED_HASH STREQUAL BTGA_RECOMP_EXPECTED_HASH)
        message(FATAL_ERROR
            "Generated recompilation output is stale for recomp/btga.toml. "
            "Rerun port/pc/recomp/prepare.sh (or setup-windows.ps1).")
    endif()
    if(NOT EXISTS "${BTGA_RECOMP_INCLUDE}/recomp.h")
        message(FATAL_ERROR
            "N64ModernRuntime is missing at ${BTGA_N64_RUNTIME_ROOT}. "
            "Bootstrap the pinned runtime before enabling BTGA_BUILD_RECOMP.")
    endif()

    file(GLOB BTGA_RECOMP_C CONFIGURE_DEPENDS "${BTGA_RECOMP_DIR}/funcs_*.c")
    add_library(btga_recompiled_game STATIC
        ${BTGA_RECOMP_C}
        "${BTGA_RECOMP_DIR}/lookup.cpp"
    )
    target_include_directories(btga_recompiled_game PRIVATE
        "${BTGA_RECOMP_DIR}"
        "${BTGA_RECOMP_INCLUDE}"
    )
    target_compile_options(btga_recompiled_game PRIVATE
        $<$<COMPILE_LANG_AND_ID:C,GNU,Clang>:-fno-strict-aliasing;-Wno-unused-variable;-include;${CMAKE_CURRENT_SOURCE_DIR}/recomp/runtime_compat.h>
        $<$<COMPILE_LANG_AND_ID:CXX,GNU,Clang>:-fno-strict-aliasing;-Wno-unused-variable>
        $<$<COMPILE_LANG_AND_ID:C,MSVC>:/FI${CMAKE_CURRENT_SOURCE_DIR}/recomp/runtime_compat.h>
    )

    if(BTGA_BUILD_RUNTIME_PROBE)
        if(NOT EXISTS "${BTGA_N64_RUNTIME_ROOT}/CMakeLists.txt")
            message(FATAL_ERROR
                "N64ModernRuntime is missing at ${BTGA_N64_RUNTIME_ROOT}. "
                "Run port/pc/recomp/bootstrap_runtime.sh first.")
        endif()
        if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/recomp/generated/n_aspMain.cpp")
            message(FATAL_ERROR
                "Generated audio microcode is missing. Build RSPRecomp and rerun "
                "port/pc/recomp/prepare.sh.")
        endif()

        if(NOT TARGET ultramodern)
            add_subdirectory("${BTGA_N64_RUNTIME_ROOT}" "${CMAKE_BINARY_DIR}/N64ModernRuntime")
            if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
                include(recomp/shutdown.cmake)
            endif()
        endif()
        # N64ModernRuntime currently adds a GCC-style warning suppression
        # unconditionally. MSVC parses it as /W... and rejects the build.
        if(MSVC)
            set_property(TARGET ultramodern PROPERTY COMPILE_OPTIONS "")
            set_property(TARGET librecomp PROPERTY COMPILE_OPTIONS "")
            # MSVC supports the C99 constructs used by o1heap but does not
            # advertise __STDC_VERSION__ in C mode.
            target_compile_definitions(librecomp PRIVATE
                $<$<COMPILE_LANGUAGE:C>:__STDC_VERSION__=199901L>)
        endif()
        if(BTGA_BUILD_RT64)
            set(BTGA_RT64_ROOT "${CMAKE_SOURCE_DIR}/../../.deps/rt64" CACHE PATH "Path to RT64")
            find_package(SDL2 CONFIG REQUIRED)
            set(RT64_STATIC ON CACHE BOOL "" FORCE)
            set(RT64_SDL_WINDOW_VULKAN ON CACHE BOOL "" FORCE)
            set(NFD_STUB ON CACHE BOOL "" FORCE)
            add_subdirectory("${BTGA_RT64_ROOT}" "${CMAKE_BINARY_DIR}/rt64")
            add_library(btga_rt64_renderer recomp/rt64_context.cpp)
            target_include_directories(btga_rt64_renderer PRIVATE
                "${CMAKE_CURRENT_SOURCE_DIR}/include"
                "${CMAKE_CURRENT_SOURCE_DIR}/recomp"
                "${BTGA_RT64_ROOT}/src"
                "${BTGA_RT64_ROOT}/src/contrib"
                "${BTGA_RT64_ROOT}/src/contrib/hlslpp/include"
                "${BTGA_RT64_ROOT}/src/contrib/dxc/inc"
                "${BTGA_N64_RUNTIME_ROOT}/ultramodern/include"
            )
            target_link_libraries(btga_rt64_renderer PRIVATE
                btga_pc_core rt64 ultramodern SDL2::SDL2)
            if(WIN32)
                target_link_libraries(btga_rt64_renderer PRIVATE shell32)
            endif()
            if(UNIX AND NOT APPLE)
                # Opt-in ROM-free swatch preview using the pinned texture cache and RDP.
                add_executable(btga_rt64_material_preview EXCLUDE_FROM_ALL tests/rt64_material_preview.cpp)
                target_include_directories(btga_rt64_material_preview PRIVATE
                    "${BTGA_RT64_ROOT}/src"
                    "${BTGA_RT64_ROOT}/src/contrib"
                    "${BTGA_RT64_ROOT}/src/contrib/hlslpp/include")
                target_compile_definitions(btga_rt64_material_preview PRIVATE RT64_SDL_WINDOW_VULKAN HLSL_CPU)
                target_link_libraries(btga_rt64_material_preview PRIVATE btga_pc_core rt64 SDL2::SDL2)
            endif()
            target_compile_definitions(btga_rt64_renderer PRIVATE
                RT64_SDL_WINDOW_VULKAN HLSL_CPU NOMINMAX)
        endif()
        add_executable(btga_runtime_probe
            recomp/controller_pak_hle.cpp
            recomp/dedicated_client_bridge.cpp
            recomp/dedicated_runtime_bridge.cpp
            recomp/generated/n_aspMain.cpp
            recomp/register_overlays.cpp
            recomp/runtime_probe.cpp
            recomp/runtime_compat.cpp
            recomp/runtime_patches.cpp
        )
        set_target_properties(btga_runtime_probe PROPERTIES OUTPUT_NAME "BattleTanxGA")
        target_include_directories(btga_runtime_probe PRIVATE
            "${CMAKE_CURRENT_SOURCE_DIR}/include"
            "${BTGA_RECOMP_DIR}"
            "${BTGA_N64_RUNTIME_ROOT}/librecomp/include"
            "${BTGA_N64_RUNTIME_ROOT}/N64Recomp/include"
            "${BTGA_N64_RUNTIME_ROOT}/thirdparty"
            "${BTGA_N64_RUNTIME_ROOT}/ultramodern/include"
        )
        target_link_libraries(btga_runtime_probe PRIVATE
            btga_pc_core
            btga_recompiled_game
            librecomp
            ultramodern
        )
        if(WIN32)
            target_link_libraries(btga_runtime_probe PRIVATE comdlg32 user32)
        endif()
        if(BTGA_BUILD_RT64)
            target_link_libraries(btga_runtime_probe PRIVATE btga_rt64_renderer SDL2::SDL2)
            target_compile_definitions(btga_runtime_probe PRIVATE BTGA_HAS_RT64)
            if(WIN32)
                target_link_directories(btga_runtime_probe PRIVATE
                    "${BTGA_RT64_ROOT}/src/contrib/mupen64plus-win32-deps/SDL2-2.26.3/lib/x64")
            endif()
        endif()
        if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|AMD64|amd64)$")
            target_compile_options(btga_runtime_probe PRIVATE
                $<$<CXX_COMPILER_ID:GNU,Clang>:-msse4.1>
            )
        endif()
    endif()
endif()
