#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

esp_err_t app_time_init(void);
esp_err_t app_time_set_from_epoch(int64_t epoch_seconds, int32_t tz_offset_min);
bool app_time_is_valid(void);
esp_err_t app_time_get_epoch(int64_t *epoch_seconds);
esp_err_t app_time_get_tz_offset_min(int32_t *tz_offset_min);
esp_err_t app_time_format_local(char *buf, size_t buf_size);
esp_err_t app_time_get_status_json(char *buf, size_t buf_size);
