#include "app_ble.h"
#include "app_board.h"
#include "app_common.h"
#include "app_time.h"
#include "app_wifi.h"
#include "esp_err.h"
#include "esp_log.h"
#include "nvs_flash.h"

static const char *TAG = "app_main";

static esp_err_t app_init_nvs(void)
{
    esp_err_t err = nvs_flash_init();

    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS partition needs erase before reinitialization");

        err = nvs_flash_erase();
        if (err != ESP_OK) {
            return app_common_check(err, "nvs_flash_erase");
        }

        err = nvs_flash_init();
    }

    return app_common_check(err, "nvs_flash_init");
}

void app_main(void)
{
    app_common_print_banner();

    ESP_ERROR_CHECK(app_init_nvs());
    ESP_ERROR_CHECK(app_board_init());
    ESP_ERROR_CHECK(app_time_init());
    ESP_ERROR_CHECK(app_wifi_init());
    ESP_ERROR_CHECK(app_ble_init());
    ESP_ERROR_CHECK(app_wifi_start());
    ESP_ERROR_CHECK(app_ble_start());

    ESP_LOGI(TAG, "system bringup done");
}
