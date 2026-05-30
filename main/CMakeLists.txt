idf_component_register(
    SRCS "app_main.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES
        app_ble
        app_board
        app_common
        app_wifi
        esp_common
        log
        nvs_flash
)
