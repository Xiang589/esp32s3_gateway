#include "wifi_manager.h"

#include <string.h>

#include "app_storage.h"
#include "board_config.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "gateway_core.h"

static const char *TAG = "wifi_manager";

static esp_netif_t *s_sta_netif;
static esp_netif_t *s_ap_netif;
static bool s_initialized;
static bool s_started;
static bool s_sta_connected;
static bool s_ap_started;
static bool s_has_credentials;
static app_storage_wifi_config_t s_wifi_config;

static void wifi_event_handler(void *arg,
                               esp_event_base_t event_base,
                               int32_t event_id,
                               void *event_data)
{
    (void)arg;
    (void)event_data;

    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        if (s_has_credentials) {
            ESP_LOGI(TAG, "STA started, connecting to configured AP");
            (void)esp_wifi_connect();
        } else {
            ESP_LOGW(TAG, "No Wi-Fi credentials; TODO enter provisioning mode");
        }
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_START) {
        s_ap_started = true;
        (void)gateway_core_set_event_bits(GATEWAY_EVENT_WIFI_CONNECTED);
        (void)gateway_core_set_state(GATEWAY_STATE_WIFI_READY);
        ESP_LOGI(TAG, "SoftAP started");
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_STOP) {
        s_ap_started = false;
        if (!s_sta_connected) {
            (void)gateway_core_clear_event_bits(GATEWAY_EVENT_WIFI_CONNECTED);
        }
        ESP_LOGI(TAG, "SoftAP stopped");
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *event = (wifi_event_ap_staconnected_t *)event_data;
        ESP_LOGI(TAG, "SoftAP client connected aid=%d", event->aid);
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *event = (wifi_event_ap_stadisconnected_t *)event_data;
        ESP_LOGI(TAG, "SoftAP client disconnected aid=%d", event->aid);
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        s_sta_connected = false;
        if (!s_ap_started) {
            (void)gateway_core_clear_event_bits(GATEWAY_EVENT_WIFI_CONNECTED);
        }
        ESP_LOGW(TAG, "STA disconnected");
        if (s_has_credentials) {
            (void)esp_wifi_connect();
        }
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        s_sta_connected = true;
        (void)gateway_core_set_event_bits(GATEWAY_EVENT_WIFI_CONNECTED);
        (void)gateway_core_set_state(GATEWAY_STATE_WIFI_READY);
        ESP_LOGI(TAG, "STA got IP address");
    }
}

esp_err_t wifi_manager_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    if (s_sta_netif == NULL) {
        s_sta_netif = esp_netif_create_default_wifi_sta();
        if (s_sta_netif == NULL) {
            return ESP_FAIL;
        }
    }

    if (s_ap_netif == NULL) {
        s_ap_netif = esp_netif_create_default_wifi_ap();
        if (s_ap_netif == NULL) {
            return ESP_FAIL;
        }
    }

    wifi_init_config_t wifi_init_config = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&wifi_init_config);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_event_handler_instance_register(WIFI_EVENT,
                                              ESP_EVENT_ANY_ID,
                                              wifi_event_handler,
                                              NULL,
                                              NULL);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_event_handler_instance_register(IP_EVENT,
                                              IP_EVENT_STA_GOT_IP,
                                              wifi_event_handler,
                                              NULL,
                                              NULL);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_wifi_set_storage(WIFI_STORAGE_RAM);
    if (err != ESP_OK) {
        return err;
    }

    s_initialized = true;
    ESP_LOGI(TAG, "Wi-Fi manager initialized with SoftAP support");
    return ESP_OK;
}

esp_err_t wifi_manager_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    esp_err_t err = app_storage_get_wifi_config(&s_wifi_config);
    if (err != ESP_OK) {
        return err;
    }

    const board_config_t *board = board_config_get();
    if (board == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    s_has_credentials = s_wifi_config.configured;
    wifi_mode_t mode = s_has_credentials ? WIFI_MODE_APSTA : board->wifi_default_mode;
    if (mode != WIFI_MODE_AP && mode != WIFI_MODE_APSTA) {
        mode = s_has_credentials ? WIFI_MODE_APSTA : WIFI_MODE_AP;
    }

    err = esp_wifi_set_mode(mode);
    if (err != ESP_OK) {
        return err;
    }

    wifi_config_t ap_config = {0};
    const size_t ap_ssid_len = strlen(board->wifi_ap_ssid);
    const size_t ap_password_len = strlen(board->wifi_ap_password);

    if (ap_ssid_len == 0U || ap_ssid_len > sizeof(ap_config.ap.ssid) ||
        ap_password_len > sizeof(ap_config.ap.password)) {
        return ESP_ERR_INVALID_SIZE;
    }

    memcpy(ap_config.ap.ssid, board->wifi_ap_ssid, ap_ssid_len);
    memcpy(ap_config.ap.password, board->wifi_ap_password, ap_password_len);
    ap_config.ap.ssid_len = ap_ssid_len;
    ap_config.ap.channel = board->wifi_ap_channel;
    ap_config.ap.max_connection = board->wifi_ap_max_connections;
    ap_config.ap.authmode = ap_password_len == 0U ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK;

    err = esp_wifi_set_config(WIFI_IF_AP, &ap_config);
    if (err != ESP_OK) {
        return err;
    }

    if (s_has_credentials) {
        wifi_config_t wifi_config = {0};
        const size_t ssid_len = strlen(s_wifi_config.ssid);
        const size_t password_len = strlen(s_wifi_config.password);

        if (ssid_len > sizeof(wifi_config.sta.ssid) ||
            password_len > sizeof(wifi_config.sta.password)) {
            return ESP_ERR_INVALID_SIZE;
        }

        memcpy(wifi_config.sta.ssid, s_wifi_config.ssid, ssid_len);
        memcpy(wifi_config.sta.password, s_wifi_config.password, password_len);
        wifi_config.sta.threshold.authmode = password_len == 0U ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK;

        err = esp_wifi_set_config(WIFI_IF_STA, &wifi_config);
        if (err != ESP_OK) {
            return err;
        }
    } else {
        ESP_LOGI(TAG, "No stored STA credentials; starting SoftAP-only mode");
    }

    err = esp_wifi_start();
    if (err != ESP_OK) {
        return err;
    }

    s_started = true;
    ESP_LOGI(TAG, "SoftAP SSID=%s port=%u",
             board->wifi_ap_ssid,
             (unsigned int)board->tcp_port);
    return ESP_OK;
}

esp_err_t wifi_manager_stop(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    s_sta_connected = false;
    s_ap_started = false;
    s_started = false;
    (void)gateway_core_clear_event_bits(GATEWAY_EVENT_WIFI_CONNECTED);
    return esp_wifi_stop();
}

bool wifi_manager_is_connected(void)
{
    return s_sta_connected || s_ap_started;
}

bool wifi_manager_is_ap_started(void)
{
    return s_ap_started;
}
