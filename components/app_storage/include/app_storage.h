#pragma once

#include <stdbool.h>
#include <stddef.h>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

#define APP_STORAGE_WIFI_SSID_MAX_LEN 32
#define APP_STORAGE_WIFI_PASSWORD_MAX_LEN 64
#define APP_STORAGE_DEVICE_NAME_MAX_LEN 32
#define APP_STORAGE_MQTT_HOST_MAX_LEN 64
#define APP_STORAGE_MQTT_DEVICE_ID_MAX_LEN 32

typedef struct {
    bool configured;
    char ssid[APP_STORAGE_WIFI_SSID_MAX_LEN + 1];
    char password[APP_STORAGE_WIFI_PASSWORD_MAX_LEN + 1];
} app_storage_wifi_config_t;

typedef struct {
    uart_port_t port;
    int baudrate;
    gpio_num_t tx_gpio;
    gpio_num_t rx_gpio;
    gpio_num_t rts_gpio;
    gpio_num_t cts_gpio;
    bool hw_flow_control;
    int rx_buffer_size;
    int tx_buffer_size;
} app_storage_uart_config_t;

typedef struct {
    bool configured;
    char broker_host[APP_STORAGE_MQTT_HOST_MAX_LEN + 1];
    uint16_t broker_port;
    char device_id[APP_STORAGE_MQTT_DEVICE_ID_MAX_LEN + 1];
} app_storage_mqtt_config_t;

esp_err_t app_storage_init(void);
esp_err_t app_storage_get_wifi_config(app_storage_wifi_config_t *config);
esp_err_t app_storage_set_wifi_config(const app_storage_wifi_config_t *config);
esp_err_t app_storage_get_uart_config(app_storage_uart_config_t *config);
esp_err_t app_storage_set_uart_config(const app_storage_uart_config_t *config);
esp_err_t app_storage_get_mqtt_config(app_storage_mqtt_config_t *config);
esp_err_t app_storage_set_mqtt_config(const app_storage_mqtt_config_t *config);
esp_err_t app_storage_get_device_name(char *buffer, size_t buffer_len);
esp_err_t app_storage_set_device_name(const char *device_name);

#ifdef __cplusplus
}
#endif
