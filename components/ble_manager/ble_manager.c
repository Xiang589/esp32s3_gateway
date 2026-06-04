#include "ble_manager.h"

#include "board_config.h"
#include "esp_log.h"

static const char *TAG = "ble_manager";

static bool s_initialized;
static bool s_enabled;
static bool s_connected;

esp_err_t ble_manager_init(void)
{
    const board_config_t *config = board_config_get();
    s_enabled = config != NULL && config->ble_default_enabled;
    s_initialized = true;

    if (s_enabled) {
        ESP_LOGW(TAG, "BLE is enabled in board config, but GATT service is still a first-phase stub");
    } else {
        ESP_LOGI(TAG, "BLE manager initialized as disabled stub");
    }

    return ESP_OK;
}

esp_err_t ble_manager_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (!s_enabled) {
        ESP_LOGI(TAG, "BLE disabled by default; Wi-Fi remains the first-phase control path");
        return ESP_OK;
    }

    ESP_LOGW(TAG, "BLE start requested, but BLE transport implementation is reserved");
    return ESP_OK;
}

esp_err_t ble_manager_stop(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    s_connected = false;
    return ESP_OK;
}

bool ble_manager_is_connected(void)
{
    return s_connected;
}
