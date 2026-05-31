#include "app_time.h"

#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"

static const char *TAG = "app_time";

#define APP_TIME_PROJECT_NAME "esp32s3_wireless_base"
#define APP_TIME_WIFI_MODE "softap"
#define APP_TIME_BLE_DEVICE_NAME "ESP32S3_BLE_TEST"
#define APP_TIME_NOT_SYNCED_TEXT "Time not synced"
#define APP_TIME_US_PER_SEC 1000000LL

typedef struct {
    bool valid;
    int64_t base_epoch_seconds;
    int64_t base_monotonic_us;
    int32_t tz_offset_min;
} app_time_state_t;

static SemaphoreHandle_t s_time_mutex;
static app_time_state_t s_time_state;

static esp_err_t app_time_lock(void)
{
    if (s_time_mutex == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    if (xSemaphoreTake(s_time_mutex, portMAX_DELAY) != pdTRUE) {
        return ESP_ERR_TIMEOUT;
    }

    return ESP_OK;
}

static void app_time_unlock(void)
{
    xSemaphoreGive(s_time_mutex);
}

static void app_time_format_tz_offset(int32_t tz_offset_min, char *buf, size_t buf_size)
{
    if (buf_size == 0) {
        return;
    }

    char sign = '+';
    int32_t offset = tz_offset_min;
    if (offset < 0) {
        sign = '-';
        offset = -offset;
    }

    int32_t hours = offset / 60;
    int32_t minutes = offset % 60;
    snprintf(buf, buf_size, "UTC%c%02" PRId32 ":%02" PRId32, sign, hours, minutes);
}

static esp_err_t app_time_snapshot(app_time_state_t *state, int64_t *now_monotonic_us)
{
    if (state == NULL || now_monotonic_us == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t err = app_time_lock();
    if (err != ESP_OK) {
        return err;
    }

    *state = s_time_state;
    *now_monotonic_us = esp_timer_get_time();
    app_time_unlock();

    if (!state->valid) {
        return ESP_ERR_INVALID_STATE;
    }

    return ESP_OK;
}

static int64_t app_time_epoch_from_snapshot(const app_time_state_t *state, int64_t now_monotonic_us)
{
    int64_t elapsed_us = now_monotonic_us - state->base_monotonic_us;
    if (elapsed_us < 0) {
        elapsed_us = 0;
    }

    return state->base_epoch_seconds + (elapsed_us / APP_TIME_US_PER_SEC);
}

static esp_err_t app_time_format_local_from_values(int64_t epoch_seconds, int32_t tz_offset_min,
                                                   char *buf, size_t buf_size)
{
    if (buf == NULL || buf_size == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    int64_t local_epoch_seconds = epoch_seconds + ((int64_t)tz_offset_min * 60);
    time_t local_time = (time_t)local_epoch_seconds;
    struct tm time_info = {0};
    if (gmtime_r(&local_time, &time_info) == NULL) {
        return ESP_FAIL;
    }

    char tz_buf[16];
    app_time_format_tz_offset(tz_offset_min, tz_buf, sizeof(tz_buf));

    int written = snprintf(buf, buf_size,
                           "%04d-%02d-%02d %02d:%02d:%02d %s",
                           time_info.tm_year + 1900,
                           time_info.tm_mon + 1,
                           time_info.tm_mday,
                           time_info.tm_hour,
                           time_info.tm_min,
                           time_info.tm_sec,
                           tz_buf);
    if (written < 0 || (size_t)written >= buf_size) {
        return ESP_ERR_NO_MEM;
    }

    return ESP_OK;
}

esp_err_t app_time_init(void)
{
    if (s_time_mutex != NULL) {
        ESP_LOGW(TAG, "time module already initialized");
        return ESP_OK;
    }

    s_time_mutex = xSemaphoreCreateMutex();
    if (s_time_mutex == NULL) {
        ESP_LOGE(TAG, "failed to create time mutex");
        return ESP_ERR_NO_MEM;
    }

    memset(&s_time_state, 0, sizeof(s_time_state));
    ESP_LOGI(TAG, "time init done");
    return ESP_OK;
}

esp_err_t app_time_set_from_epoch(int64_t epoch_seconds, int32_t tz_offset_min)
{
    if (epoch_seconds < 0) {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t err = app_time_lock();
    if (err != ESP_OK) {
        return err;
    }

    s_time_state.valid = true;
    s_time_state.base_epoch_seconds = epoch_seconds;
    s_time_state.base_monotonic_us = esp_timer_get_time();
    s_time_state.tz_offset_min = tz_offset_min;

    app_time_unlock();
    return ESP_OK;
}

bool app_time_is_valid(void)
{
    if (app_time_lock() != ESP_OK) {
        return false;
    }

    bool valid = s_time_state.valid;
    app_time_unlock();
    return valid;
}

esp_err_t app_time_get_epoch(int64_t *epoch_seconds)
{
    if (epoch_seconds == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    app_time_state_t state;
    int64_t now_monotonic_us = 0;
    esp_err_t err = app_time_snapshot(&state, &now_monotonic_us);
    if (err != ESP_OK) {
        return err;
    }

    *epoch_seconds = app_time_epoch_from_snapshot(&state, now_monotonic_us);
    return ESP_OK;
}

esp_err_t app_time_get_tz_offset_min(int32_t *tz_offset_min)
{
    if (tz_offset_min == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    app_time_state_t state;
    int64_t now_monotonic_us = 0;
    esp_err_t err = app_time_snapshot(&state, &now_monotonic_us);
    if (err != ESP_OK) {
        return err;
    }

    *tz_offset_min = state.tz_offset_min;
    return ESP_OK;
}

esp_err_t app_time_format_local(char *buf, size_t buf_size)
{
    if (buf == NULL || buf_size == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    app_time_state_t state;
    int64_t now_monotonic_us = 0;
    esp_err_t err = app_time_snapshot(&state, &now_monotonic_us);
    if (err != ESP_OK) {
        strlcpy(buf, APP_TIME_NOT_SYNCED_TEXT, buf_size);
        return err;
    }

    int64_t epoch_seconds = app_time_epoch_from_snapshot(&state, now_monotonic_us);
    return app_time_format_local_from_values(epoch_seconds, state.tz_offset_min, buf, buf_size);
}

esp_err_t app_time_get_status_json(char *buf, size_t buf_size)
{
    if (buf == NULL || buf_size == 0) {
        return ESP_ERR_INVALID_ARG;
    }

    app_time_state_t state;
    int64_t now_monotonic_us = 0;
    esp_err_t err = app_time_snapshot(&state, &now_monotonic_us);
    if (err != ESP_OK) {
        int written = snprintf(buf, buf_size,
                               "{"
                               "\"project\":\"%s\","
                               "\"wifi\":\"%s\","
                               "\"ble_device\":\"%s\","
                               "\"time_valid\":false,"
                               "\"epoch\":null,"
                               "\"local_time\":\"%s\","
                               "\"tz_offset_min\":null"
                               "}",
                               APP_TIME_PROJECT_NAME,
                               APP_TIME_WIFI_MODE,
                               APP_TIME_BLE_DEVICE_NAME,
                               APP_TIME_NOT_SYNCED_TEXT);
        return (written >= 0 && (size_t)written < buf_size) ? ESP_OK : ESP_ERR_NO_MEM;
    }

    int64_t epoch_seconds = app_time_epoch_from_snapshot(&state, now_monotonic_us);
    char local_time[48];
    err = app_time_format_local_from_values(epoch_seconds, state.tz_offset_min,
                                            local_time, sizeof(local_time));
    if (err != ESP_OK) {
        return err;
    }

    int written = snprintf(buf, buf_size,
                           "{"
                           "\"project\":\"%s\","
                           "\"wifi\":\"%s\","
                           "\"ble_device\":\"%s\","
                           "\"time_valid\":true,"
                           "\"epoch\":%" PRId64 ","
                           "\"local_time\":\"%s\","
                           "\"tz_offset_min\":%" PRId32
                           "}",
                           APP_TIME_PROJECT_NAME,
                           APP_TIME_WIFI_MODE,
                           APP_TIME_BLE_DEVICE_NAME,
                           epoch_seconds,
                           local_time,
                           state.tz_offset_min);
    return (written >= 0 && (size_t)written < buf_size) ? ESP_OK : ESP_ERR_NO_MEM;
}
