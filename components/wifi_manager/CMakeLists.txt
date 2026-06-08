idf_component_register(
    SRCS "wifi_manager.c"
    INCLUDE_DIRS "include"
    REQUIRES app_storage gateway_core esp_event esp_netif esp_wifi
)
