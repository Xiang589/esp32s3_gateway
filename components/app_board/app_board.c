#include "app_board.h"

#include "esp_log.h"

static const char *TAG = "app_board";

esp_err_t app_board_init(void)
{
    ESP_LOGI(TAG, "board init stub");
    ESP_LOGI(TAG, "board=%s target=%s flash=%dMB psram=%s",
             APP_BOARD_NAME,
             APP_BOARD_TARGET,
             APP_BOARD_FLASH_SIZE_MB,
             APP_BOARD_PSRAM_ENABLED ? "enabled" : "disabled");
    ESP_LOGI(TAG, "led_gpio=%d button_gpio=%d", APP_BOARD_LED_GPIO, APP_BOARD_BUTTON_GPIO);

    return ESP_OK;
}
