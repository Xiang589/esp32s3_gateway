idf_component_register(
    SRCS "ble_manager.c"
    INCLUDE_DIRS "include"
    REQUIRES
        board_config
        gateway_core
        motor_protocol
        status_cache
        tcp_server
        wifi_manager
        bt
)
