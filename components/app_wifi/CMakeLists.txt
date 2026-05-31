idf_component_register(
    SRCS "app_wifi.c"
    INCLUDE_DIRS "include"
    REQUIRES
        app_time
        esp_common
    PRIV_REQUIRES
        esp_event
        esp_http_server
        esp_netif
        esp_wifi
        log
)
