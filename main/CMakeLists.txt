idf_component_register(
    SRCS "app_main.c"
    INCLUDE_DIRS "."
    REQUIRES
        app_storage
        board_config
        status_cache
        gateway_core
        stm32_uart
        wifi_manager
        ble_manager
        tcp_server
        mqtt_manager
)
