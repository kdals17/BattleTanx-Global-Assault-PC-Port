#pragma once

#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <mutex>
#include <thread>
#include <unistd.h>

namespace {
// One runtime invocation per process. Repeated quit requests must not reset
// the deadline. Do not acquire the runtime's locks or unwind on timeout.
std::jthread& shutdown_watchdog() {
    using namespace std::chrono;
    static std::jthread worker([deadline = steady_clock::now() + seconds(5)](std::stop_token stop) {
        std::mutex mutex;
        std::condition_variable_any wake;
        std::unique_lock lock(mutex);
        wake.wait_until(lock, stop, deadline, [] { return false; });
        if (stop.stop_requested()) return;
        constexpr char message[] = "BTGA_SHUTDOWN join_timeout\n";
        (void)::write(STDERR_FILENO, message, sizeof(message) - 1);
        std::_Exit(74);
    });
    return worker;
}
}
