#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_wifi_types.h"
#include "sdkconfig.h"

#ifdef __cplusplus
extern "C" {
#endif

#define BOARD_CONFIG_DEVICE_NAME "esp32s3-gateway"

#define BOARD_CONFIG_STM32_UART_PORT UART_NUM_1
/* TODO: Confirm the actual ESP32-S3 board wiring before replacing GPIO_NUM_NC. */
#define BOARD_CONFIG_STM32_UART_TX_GPIO GPIO_NUM_NC
/* TODO: Confirm the actual ESP32-S3 board wiring before replacing GPIO_NUM_NC. */
#define BOARD_CONFIG_STM32_UART_RX_GPIO GPIO_NUM_NC
#define BOARD_CONFIG_STM32_UART_RTS_GPIO GPIO_NUM_NC
#define BOARD_CONFIG_STM32_UART_CTS_GPIO GPIO_NUM_NC
#define BOARD_CONFIG_STM32_UART_HW_FLOW_CONTROL false
#define BOARD_CONFIG_STM32_UART_BAUDRATE 115200
#define BOARD_CONFIG_STM32_UART_RX_BUFFER_SIZE 1024
#define BOARD_CONFIG_STM32_UART_TX_BUFFER_SIZE 1024

/* TODO: Confirm board LED/button GPIOs for the selected ESP32-S3 development board. */
#define BOARD_CONFIG_STATUS_LED_GPIO GPIO_NUM_NC
#define BOARD_CONFIG_BOOT_BUTTON_GPIO GPIO_NUM_NC

#define BOARD_CONFIG_WIFI_DEFAULT_MODE WIFI_MODE_AP
#define BOARD_CONFIG_WIFI_AP_SSID "esp32s3-gateway"
#define BOARD_CONFIG_WIFI_AP_PASSWORD "esp32gateway"
#define BOARD_CONFIG_WIFI_AP_CHANNEL 1
#define BOARD_CONFIG_WIFI_AP_MAX_CONNECTIONS 4
#define BOARD_CONFIG_TCP_PORT 3333
#define BOARD_CONFIG_BLE_DEFAULT_ENABLED true

#ifndef CONFIG_GATEWAY_MQTT_BROKER_HOST
#define CONFIG_GATEWAY_MQTT_BROKER_HOST "192.168.1.100"
#endif
#ifndef CONFIG_GATEWAY_MQTT_BROKER_PORT
#define CONFIG_GATEWAY_MQTT_BROKER_PORT 1883
#endif
#ifndef CONFIG_GATEWAY_MQTT_DEVICE_ID
#define CONFIG_GATEWAY_MQTT_DEVICE_ID "esp32_001"
#endif
#ifndef CONFIG_GATEWAY_WIFI_STA_SSID
#define CONFIG_GATEWAY_WIFI_STA_SSID ""
#endif
#ifndef CONFIG_GATEWAY_WIFI_STA_PASSWORD
#define CONFIG_GATEWAY_WIFI_STA_PASSWORD ""
#endif

#define BOARD_CONFIG_MQTT_BROKER_HOST CONFIG_GATEWAY_MQTT_BROKER_HOST
#define BOARD_CONFIG_MQTT_BROKER_PORT CONFIG_GATEWAY_MQTT_BROKER_PORT
#define BOARD_CONFIG_MQTT_DEVICE_ID CONFIG_GATEWAY_MQTT_DEVICE_ID
#define BOARD_CONFIG_WIFI_STA_SSID CONFIG_GATEWAY_WIFI_STA_SSID
#define BOARD_CONFIG_WIFI_STA_PASSWORD CONFIG_GATEWAY_WIFI_STA_PASSWORD

typedef struct {
    uart_port_t stm32_uart_port;
    gpio_num_t stm32_uart_tx_gpio;
    gpio_num_t stm32_uart_rx_gpio;
    gpio_num_t stm32_uart_rts_gpio;
    gpio_num_t stm32_uart_cts_gpio;
    bool stm32_uart_hw_flow_control;
    int stm32_uart_baudrate;
    int stm32_uart_rx_buffer_size;
    int stm32_uart_tx_buffer_size;
    gpio_num_t status_led_gpio;
    gpio_num_t boot_button_gpio;
    wifi_mode_t wifi_default_mode;
    const char *wifi_ap_ssid;
    const char *wifi_ap_password;
    const char *wifi_sta_ssid;
    const char *wifi_sta_password;
    uint8_t wifi_ap_channel;
    uint8_t wifi_ap_max_connections;
    uint16_t tcp_port;
    bool ble_default_enabled;
    const char *mqtt_broker_host;
    uint16_t mqtt_broker_port;
    const char *mqtt_device_id;
    const char *device_name;
} board_config_t;

esp_err_t board_config_init(void);
const board_config_t *board_config_get(void);

#ifdef __cplusplus
}
#endif
