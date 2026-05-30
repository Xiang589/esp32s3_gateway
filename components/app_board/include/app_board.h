#pragma once

#include "esp_err.h"

#define APP_BOARD_NAME "ESP32-S3 Wireless Base"
#define APP_BOARD_TARGET "esp32s3"
#define APP_BOARD_FLASH_SIZE_MB 16
#define APP_BOARD_PSRAM_ENABLED 0

#define APP_BOARD_LED_GPIO (-1)
#define APP_BOARD_BUTTON_GPIO (-1)

esp_err_t app_board_init(void);
