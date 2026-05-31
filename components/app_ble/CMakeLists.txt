idf_component_register(
    SRCS "app_ble.c"
    INCLUDE_DIRS "include"
    REQUIRES
        app_time
        esp_common
    PRIV_REQUIRES
        bt
        freertos
        log
)
