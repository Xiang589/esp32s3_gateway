idf_component_register(
    SRCS "app_ble.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_common
    PRIV_REQUIRES
        bt
        freertos
        log
)
