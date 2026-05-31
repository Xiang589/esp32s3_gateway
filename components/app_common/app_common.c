#include "app_common.h"

#include "esp_log.h"

static const char *TAG = "app_common";

void app_common_print_banner(void)
{
    ESP_LOGI(TAG, "========================================");
    ESP_LOGI(TAG, "%s v%s", APP_PROJECT_NAME, APP_PROJECT_VERSION);
    ESP_LOGI(TAG, "ESP32-S3 wireless base scaffold");
    ESP_LOGI(TAG, "WiFi SoftAP / HTTP / BLE GATT / BLE time sync demo enabled");
    ESP_LOGI(TAG, "========================================");
}

esp_err_t app_common_check(esp_err_t err, const char *context)
{
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "%s failed: %s", context ? context : "operation", esp_err_to_name(err));
    }

    return err;
}
