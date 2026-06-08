#include "board_config.h"

#include "esp_log.h"

static const char *TAG = "board_config";

static const board_config_t s_config = {
    .stm32_uart_port = BOARD_CONFIG_STM32_UART_PORT,
    .stm32_uart_tx_gpio = BOARD_CONFIG_STM32_UART_TX_GPIO,
    .stm32_uart_rx_gpio = BOARD_CONFIG_STM32_UART_RX_GPIO,
    .stm32_uart_rts_gpio = BOARD_CONFIG_STM32_UART_RTS_GPIO,
    .stm32_uart_cts_gpio = BOARD_CONFIG_STM32_UART_CTS_GPIO,
    .stm32_uart_hw_flow_control = BOARD_CONFIG_STM32_UART_HW_FLOW_CONTROL,
    .stm32_uart_baudrate = BOARD_CONFIG_STM32_UART_BAUDRATE,
    .stm32_uart_rx_buffer_size = BOARD_CONFIG_STM32_UART_RX_BUFFER_SIZE,
    .stm32_uart_tx_buffer_size = BOARD_CONFIG_STM32_UART_TX_BUFFER_SIZE,
    .status_led_gpio = BOARD_CONFIG_STATUS_LED_GPIO,
    .boot_button_gpio = BOARD_CONFIG_BOOT_BUTTON_GPIO,
    .wifi_default_mode = BOARD_CONFIG_WIFI_DEFAULT_MODE,
    .wifi_ap_ssid = BOARD_CONFIG_WIFI_AP_SSID,
    .wifi_ap_password = BOARD_CONFIG_WIFI_AP_PASSWORD,
    .wifi_sta_ssid = BOARD_CONFIG_WIFI_STA_SSID,
    .wifi_sta_password = BOARD_CONFIG_WIFI_STA_PASSWORD,
    .wifi_ap_channel = BOARD_CONFIG_WIFI_AP_CHANNEL,
    .wifi_ap_max_connections = BOARD_CONFIG_WIFI_AP_MAX_CONNECTIONS,
    .tcp_port = BOARD_CONFIG_TCP_PORT,
    .ble_default_enabled = BOARD_CONFIG_BLE_DEFAULT_ENABLED,
    .mqtt_broker_host = BOARD_CONFIG_MQTT_BROKER_HOST,
    .mqtt_broker_port = BOARD_CONFIG_MQTT_BROKER_PORT,
    .mqtt_device_id = BOARD_CONFIG_MQTT_DEVICE_ID,
    .device_name = BOARD_CONFIG_DEVICE_NAME,
};

esp_err_t board_config_init(void)
{
    ESP_LOGI(TAG, "Board config initialized for ESP32-S3 target");

    if (s_config.stm32_uart_tx_gpio == GPIO_NUM_NC ||
        s_config.stm32_uart_rx_gpio == GPIO_NUM_NC) {
        ESP_LOGW(TAG, "STM32 UART GPIOs are TODO placeholders; confirm wiring before hardware bring-up");
    }

    return ESP_OK;
}

const board_config_t *board_config_get(void)
{
    return &s_config;
}
