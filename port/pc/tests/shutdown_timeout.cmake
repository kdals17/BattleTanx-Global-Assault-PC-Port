execute_process(COMMAND "${TEST_BINARY}" 23
    RESULT_VARIABLE status OUTPUT_VARIABLE out ERROR_VARIABLE err TIMEOUT 9)
if(NOT status STREQUAL "74" OR NOT err MATCHES "BTGA_SHUTDOWN join_timeout"
        OR "${out}${err}" MATCHES "workers_joined|host_cleanup_complete|unexpected_unmap")
    message(FATAL_ERROR "Unexpected watchdog result ${status} ${out} ${err}")
endif()
