idf_component_register(
    SRCS "stm32_uart.c"
    INCLUDE_DIRS "include"
    REQUIRES
        board_config
        gateway_core
        motor_protocol
        status_cache
        esp_driver_uart
        freertos
)
