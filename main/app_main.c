#include <stdbool.h>

#include "app_storage.h"
#include "ble_manager.h"
#include "board_config.h"
#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gateway_core.h"
#include "mqtt_manager.h"
#include "status_cache.h"
#include "stm32_uart.h"
#include "tcp_server.h"
#include "wifi_manager.h"

static const char *TAG = "app_main";

static void enter_fault_and_halt(const char *step, esp_err_t err)
{
    ESP_LOGE(TAG, "%s failed: %s", step, esp_err_to_name(err));
    (void)gateway_core_enter_fault(step);

    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

#define RUN_INIT_STEP(step_name, call_expr)          \
    do {                                            \
        esp_err_t step_err = (call_expr);           \
        if (step_err != ESP_OK) {                   \
            enter_fault_and_halt((step_name), step_err); \
        }                                           \
    } while (0)

void app_main(void)
{
    ESP_LOGI(TAG, "Starting ESP32 motor gateway foundation");

    RUN_INIT_STEP("app_storage_init", app_storage_init());
    RUN_INIT_STEP("board_config_init", board_config_init());
    RUN_INIT_STEP("status_cache_init", status_cache_init());
    RUN_INIT_STEP("gateway_core_init", gateway_core_init());
    RUN_INIT_STEP("stm32_uart_init", stm32_uart_init());
    RUN_INIT_STEP("wifi_manager_init", wifi_manager_init());
    RUN_INIT_STEP("ble_manager_init", ble_manager_init());
    RUN_INIT_STEP("tcp_server_init", tcp_server_init());
    RUN_INIT_STEP("mqtt_manager_init", mqtt_manager_init());

    RUN_INIT_STEP("gateway_core_start", gateway_core_start());
    RUN_INIT_STEP("stm32_uart_start", stm32_uart_start());
    RUN_INIT_STEP("wifi_manager_start", wifi_manager_start());
    RUN_INIT_STEP("tcp_server_start", tcp_server_start());
    RUN_INIT_STEP("mqtt_manager_start", mqtt_manager_start());
    RUN_INIT_STEP("ble_manager_start", ble_manager_start());

    ESP_LOGI(TAG, "Gateway foundation started");
}
