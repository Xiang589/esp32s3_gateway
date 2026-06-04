idf_component_register(
    SRCS "app_storage.c"
    INCLUDE_DIRS "include"
    REQUIRES board_config nvs_flash esp_driver_gpio esp_driver_uart
)
