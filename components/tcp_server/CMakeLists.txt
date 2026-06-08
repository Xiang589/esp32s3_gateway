idf_component_register(
    SRCS "tcp_server.c"
    INCLUDE_DIRS "include"
    REQUIRES
        board_config
        gateway_core
        motor_protocol
        status_cache
        stm32_uart
        wifi_manager
        lwip
)
