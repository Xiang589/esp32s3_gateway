#include "app_wifi.h"

#include <stdbool.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "app_time.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "esp_http_server.h"
#include "lwip/inet.h"

static const char *TAG = "app_wifi";

#define APP_WIFI_AP_SSID "ESP32S3_TEST_AP"
#define APP_WIFI_AP_PASSWORD "12345678"
#define APP_WIFI_AP_CHANNEL 6
#define APP_WIFI_AP_MAX_CONN 4
#define APP_HTTP_RESPONSE "ESP32-S3 WiFi AP OK"

static esp_netif_t *s_ap_netif;
static httpd_handle_t s_http_server;
static bool s_wifi_initialized;
static bool s_wifi_started;

static void app_wifi_event_handler(void *arg, esp_event_base_t event_base,
                                   int32_t event_id, void *event_data)
{
    (void)arg;
    (void)event_base;

    if (event_id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *event = (wifi_event_ap_staconnected_t *)event_data;
        ESP_LOGI(TAG, "station connected, mac=" MACSTR ", aid=%d",
                 MAC2STR(event->mac), event->aid);
    } else if (event_id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *event = (wifi_event_ap_stadisconnected_t *)event_data;
        ESP_LOGI(TAG, "station disconnected, mac=" MACSTR ", aid=%d, reason=%d",
                 MAC2STR(event->mac), event->aid, event->reason);
    }
}

static esp_err_t app_http_root_get_handler(httpd_req_t *req)
{
    ESP_LOGI(TAG, "HTTP GET %s from socket %d", req->uri, httpd_req_to_sockfd(req));

    esp_err_t err = httpd_resp_set_type(req, "text/plain");
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to set HTTP response type: %s", esp_err_to_name(err));
        return err;
    }

    char response[256];
    if (!app_time_is_valid()) {
        snprintf(response, sizeof(response), "%s\nTime not synced\n", APP_HTTP_RESPONSE);
        return httpd_resp_sendstr(req, response);
    }

    char local_time[48];
    int64_t epoch_seconds = 0;
    int32_t tz_offset_min = 0;
    err = app_time_format_local(local_time, sizeof(local_time));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to format local time: %s", esp_err_to_name(err));
        return err;
    }

    err = app_time_get_epoch(&epoch_seconds);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to get epoch time: %s", esp_err_to_name(err));
        return err;
    }

    err = app_time_get_tz_offset_min(&tz_offset_min);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to get timezone offset: %s", esp_err_to_name(err));
        return err;
    }

    int written = snprintf(response, sizeof(response),
                           "%s\n"
                           "Current time: %s\n"
                           "Unix epoch: %" PRId64 "\n"
                           "Time source: BLE\n"
                           "Time zone offset: %" PRId32 " minutes\n",
                           APP_HTTP_RESPONSE,
                           local_time,
                           epoch_seconds,
                           tz_offset_min);
    if (written < 0 || (size_t)written >= sizeof(response)) {
        return ESP_ERR_NO_MEM;
    }

    return httpd_resp_sendstr(req, response);
}

static esp_err_t app_http_status_get_handler(httpd_req_t *req)
{
    ESP_LOGI(TAG, "HTTP GET %s from socket %d", req->uri, httpd_req_to_sockfd(req));

    esp_err_t err = httpd_resp_set_type(req, "application/json");
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to set HTTP response type: %s", esp_err_to_name(err));
        return err;
    }

    char response[384];
    err = app_time_get_status_json(response, sizeof(response));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to build status JSON: %s", esp_err_to_name(err));
        return err;
    }

    return httpd_resp_sendstr(req, response);
}

static esp_err_t app_http_start(void)
{
    if (s_http_server != NULL) {
        ESP_LOGW(TAG, "HTTP server already started");
        return ESP_OK;
    }

    httpd_config_t config = HTTPD_DEFAULT_CONFIG();
    config.lru_purge_enable = true;

    esp_err_t err = httpd_start(&s_http_server, &config);
    if (err != ESP_OK) {
        s_http_server = NULL;
        ESP_LOGE(TAG, "failed to start HTTP server: %s", esp_err_to_name(err));
        return err;
    }

    const httpd_uri_t root_uri = {
        .uri = "/",
        .method = HTTP_GET,
        .handler = app_http_root_get_handler,
        .user_ctx = NULL,
    };
    const httpd_uri_t status_uri = {
        .uri = "/status",
        .method = HTTP_GET,
        .handler = app_http_status_get_handler,
        .user_ctx = NULL,
    };

    err = httpd_register_uri_handler(s_http_server, &root_uri);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to register root HTTP handler: %s", esp_err_to_name(err));
        httpd_stop(s_http_server);
        s_http_server = NULL;
        return err;
    }

    err = httpd_register_uri_handler(s_http_server, &status_uri);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to register status HTTP handler: %s", esp_err_to_name(err));
        httpd_stop(s_http_server);
        s_http_server = NULL;
        return err;
    }

    ESP_LOGI(TAG, "HTTP server started on port %d", config.server_port);
    return ESP_OK;
}

static esp_err_t app_http_stop(void)
{
    if (s_http_server == NULL) {
        return ESP_OK;
    }

    esp_err_t err = httpd_stop(s_http_server);
    if (err == ESP_OK) {
        s_http_server = NULL;
        ESP_LOGI(TAG, "HTTP server stopped");
    } else {
        ESP_LOGE(TAG, "failed to stop HTTP server: %s", esp_err_to_name(err));
    }

    return err;
}

static esp_err_t app_wifi_log_ap_ip(void)
{
    esp_netif_ip_info_t ip_info;
    esp_err_t err = esp_netif_get_ip_info(s_ap_netif, &ip_info);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to get AP IP address: %s", esp_err_to_name(err));
        return err;
    }

    char ip_addr[16];
    inet_ntoa_r(ip_info.ip.addr, ip_addr, sizeof(ip_addr));
    ESP_LOGI(TAG, "AP IP address: %s", ip_addr);

    return ESP_OK;
}

esp_err_t app_wifi_init(void)
{
    if (s_wifi_initialized) {
        ESP_LOGW(TAG, "WiFi already initialized");
        return ESP_OK;
    }

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_netif_init failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_LOGE(TAG, "esp_event_loop_create_default failed: %s", esp_err_to_name(err));
        return err;
    }

    s_ap_netif = esp_netif_create_default_wifi_ap();
    if (s_ap_netif == NULL) {
        ESP_LOGE(TAG, "failed to create default WiFi AP netif");
        return ESP_FAIL;
    }

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_init failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                     app_wifi_event_handler, NULL);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_event_handler_register failed: %s", esp_err_to_name(err));
        return err;
    }

    s_wifi_initialized = true;
    ESP_LOGI(TAG, "WiFi init done");

    return ESP_OK;
}

esp_err_t app_wifi_start(void)
{
    if (!s_wifi_initialized) {
        ESP_LOGE(TAG, "WiFi is not initialized");
        return ESP_ERR_INVALID_STATE;
    }

    if (s_wifi_started) {
        ESP_LOGW(TAG, "SoftAP already started");
        return ESP_OK;
    }

    wifi_config_t wifi_config = {
        .ap = {
            .ssid = APP_WIFI_AP_SSID,
            .ssid_len = strlen(APP_WIFI_AP_SSID),
            .channel = APP_WIFI_AP_CHANNEL,
            .password = APP_WIFI_AP_PASSWORD,
            .max_connection = APP_WIFI_AP_MAX_CONN,
            .authmode = WIFI_AUTH_WPA2_PSK,
            .pmf_cfg = {
                .required = false,
            },
        },
    };

    esp_err_t err = esp_wifi_set_mode(WIFI_MODE_AP);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_mode failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_wifi_set_config(WIFI_IF_AP, &wifi_config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_config failed: %s", esp_err_to_name(err));
        return err;
    }

    err = esp_wifi_start();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_start failed: %s", esp_err_to_name(err));
        return err;
    }

    s_wifi_started = true;

    ESP_LOGI(TAG, "SoftAP started");
    ESP_LOGI(TAG, "SSID=%s password=%s channel=%d max_connection=%d",
             APP_WIFI_AP_SSID,
             APP_WIFI_AP_PASSWORD,
             APP_WIFI_AP_CHANNEL,
             APP_WIFI_AP_MAX_CONN);

    err = app_wifi_log_ap_ip();
    if (err != ESP_OK) {
        return err;
    }

    err = app_http_start();
    if (err != ESP_OK) {
        return err;
    }

    return ESP_OK;
}

esp_err_t app_wifi_stop(void)
{
    esp_err_t err = app_http_stop();
    if (err != ESP_OK) {
        return err;
    }

    if (!s_wifi_started) {
        ESP_LOGW(TAG, "SoftAP is not started");
        return ESP_OK;
    }

    err = esp_wifi_stop();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_stop failed: %s", esp_err_to_name(err));
        return err;
    }

    s_wifi_started = false;
    ESP_LOGI(TAG, "SoftAP stopped");

    return ESP_OK;
}
