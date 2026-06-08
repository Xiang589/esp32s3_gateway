idf_component_register(
    SRCS "mqtt_manager.c"
    INCLUDE_DIRS "include"
    REQUIRES
        app_storage
        gateway_core
        status_cache
        esp_wifi
        esp_netif
        mqtt
        cjson
)
