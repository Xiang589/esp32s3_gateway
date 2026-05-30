#pragma once

#include "esp_err.h"

#define APP_PROJECT_NAME "esp32s3_wireless_base"
#define APP_PROJECT_VERSION "0.1.0"

void app_common_print_banner(void);
esp_err_t app_common_check(esp_err_t err, const char *context);
