#include "mqtt_manager.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_storage.h"
#include "cJSON.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mqtt_client.h"

static const char *TAG = "mqtt_manager";

#define MQTT_TOPIC_MAX_LEN 128
#define MQTT_URI_MAX_LEN 96
#define MQTT_PAYLOAD_MAX_LEN 256
#define MQTT_TELEMETRY_PERIOD_MS 2000
#define MQTT_FW_VERSION "0.1.0"

static app_storage_mqtt_config_t s_config;
static esp_mqtt_client_handle_t s_client;
static TaskHandle_t s_telemetry_task;
static bool s_initialized;
static bool s_started;
static bool s_start_requested;
static bool s_connected;
static uint8_t s_channel;
static char s_uri[MQTT_URI_MAX_LEN];
static char s_status_topic[MQTT_TOPIC_MAX_LEN];
static char s_telemetry_topic[MQTT_TOPIC_MAX_LEN];
static char s_channel_set_topic[MQTT_TOPIC_MAX_LEN];
static char s_reboot_topic[MQTT_TOPIC_MAX_LEN];
static char s_ack_topic[MQTT_TOPIC_MAX_LEN];
static char s_lwt_payload[MQTT_PAYLOAD_MAX_LEN];

static esp_err_t start_client_if_ready(void);

static esp_err_t checked_snprintf(char *buffer, size_t buffer_len, const char *format, ...)
{
    va_list args;
    va_start(args, format);
    const int written = vsnprintf(buffer, buffer_len, format, args);
    va_end(args);

    if (written < 0 || written >= (int)buffer_len) {
        return ESP_ERR_INVALID_SIZE;
    }
    return ESP_OK;
}

static esp_err_t build_topic(char *buffer, size_t buffer_len, const char *suffix)
{
    return checked_snprintf(buffer, buffer_len, "gateway/%s/%s", s_config.device_id, suffix);
}

static esp_err_t build_topics(void)
{
    esp_err_t err = build_topic(s_status_topic, sizeof(s_status_topic), "status");
    if (err != ESP_OK) {
        return err;
    }
    err = build_topic(s_telemetry_topic, sizeof(s_telemetry_topic), "telemetry");
    if (err != ESP_OK) {
        return err;
    }
    err = build_topic(s_channel_set_topic, sizeof(s_channel_set_topic), "cmd/channel/set");
    if (err != ESP_OK) {
        return err;
    }
    err = build_topic(s_reboot_topic, sizeof(s_reboot_topic), "cmd/reboot");
    if (err != ESP_OK) {
        return err;
    }
    return build_topic(s_ack_topic, sizeof(s_ack_topic), "cmd/ack");
}

static void get_ip_string(char *buffer, size_t buffer_len)
{
    (void)snprintf(buffer, buffer_len, "0.0.0.0");
    esp_netif_t *netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    if (netif == NULL) {
        return;
    }

    esp_netif_ip_info_t ip_info = {0};
    if (esp_netif_get_ip_info(netif, &ip_info) == ESP_OK && ip_info.ip.addr != 0) {
        (void)snprintf(buffer, buffer_len, IPSTR, IP2STR(&ip_info.ip));
    }
}

static int get_wifi_rssi(void)
{
    wifi_ap_record_t ap_info = {0};
    if (esp_wifi_sta_get_ap_info(&ap_info) == ESP_OK) {
        return ap_info.rssi;
    }
    return 0;
}

static char *json_print(cJSON *root)
{
    char *payload = cJSON_PrintUnformatted(root);
    cJSON_Delete(root);
    return payload;
}

static esp_err_t publish_json(const char *topic, cJSON *root, int qos, int retain)
{
    if (s_client == NULL || !s_connected) {
        cJSON_Delete(root);
        return ESP_ERR_INVALID_STATE;
    }

    char *payload = json_print(root);
    if (payload == NULL) {
        return ESP_ERR_NO_MEM;
    }

    const int msg_id = esp_mqtt_client_publish(s_client, topic, payload, 0, qos, retain);
    cJSON_free(payload);
    return msg_id >= 0 ? ESP_OK : ESP_FAIL;
}

static esp_err_t publish_status(const char *status)
{
    cJSON *root = cJSON_CreateObject();
    if (root == NULL) {
        return ESP_ERR_NO_MEM;
    }

    (void)cJSON_AddStringToObject(root, "device_id", s_config.device_id);
    (void)cJSON_AddStringToObject(root, "status", status);
    if (strcmp(status, "online") == 0) {
        char ip[16];
        get_ip_string(ip, sizeof(ip));
        (void)cJSON_AddStringToObject(root, "fw_version", MQTT_FW_VERSION);
        (void)cJSON_AddStringToObject(root, "ip", ip);
    }

    return publish_json(s_status_topic, root, 1, 1);
}

static esp_err_t publish_telemetry(void)
{
    cJSON *root = cJSON_CreateObject();
    if (root == NULL) {
        return ESP_ERR_NO_MEM;
    }

    (void)cJSON_AddStringToObject(root, "device_id", s_config.device_id);
    (void)cJSON_AddNumberToObject(root, "uptime_ms", (double)(esp_log_timestamp()));
    (void)cJSON_AddNumberToObject(root, "rssi", get_wifi_rssi());
    (void)cJSON_AddNumberToObject(root, "channel", s_channel);
    (void)cJSON_AddNumberToObject(root, "error_code", 0);

    return publish_json(s_telemetry_topic, root, 0, 0);
}

static esp_err_t publish_ack(const char *cmd_id, bool ok, const char *message)
{
    cJSON *root = cJSON_CreateObject();
    if (root == NULL) {
        return ESP_ERR_NO_MEM;
    }

    (void)cJSON_AddStringToObject(root, "cmd_id", cmd_id != NULL ? cmd_id : "");
    (void)cJSON_AddBoolToObject(root, "ok", ok);
    (void)cJSON_AddNumberToObject(root, "channel", s_channel);
    (void)cJSON_AddStringToObject(root, "message", message != NULL ? message : "");

    return publish_json(s_ack_topic, root, 1, 0);
}

static bool event_topic_equals(esp_mqtt_event_handle_t event, const char *topic)
{
    const size_t topic_len = strlen(topic);
    return event->topic_len == (int)topic_len && strncmp(event->topic, topic, topic_len) == 0;
}

static void handle_channel_set(const char *payload)
{
    cJSON *root = cJSON_Parse(payload);
    if (root == NULL) {
        (void)publish_ack("", false, "invalid json");
        return;
    }

    const cJSON *cmd_id = cJSON_GetObjectItem(root, "cmd_id");
    const cJSON *channel = cJSON_GetObjectItem(root, "channel");
    const char *cmd_id_text = cJSON_IsString(cmd_id) ? cmd_id->valuestring : "";
    if (!cJSON_IsString(cmd_id) || !cJSON_IsNumber(channel) ||
        channel->valueint < 0 || channel->valueint > 255) {
        (void)publish_ack(cmd_id_text, false, "invalid channel command");
        cJSON_Delete(root);
        return;
    }

    s_channel = (uint8_t)channel->valueint;
    ESP_LOGI(TAG, "mock channel switched to %u", (unsigned int)s_channel);
    (void)publish_ack(cmd_id_text, true, "channel switched");
    cJSON_Delete(root);
}

static void handle_reboot(const char *payload)
{
    cJSON *root = cJSON_Parse(payload);
    const cJSON *cmd_id = root != NULL ? cJSON_GetObjectItem(root, "cmd_id") : NULL;
    const char *cmd_id_text = cJSON_IsString(cmd_id) ? cmd_id->valuestring : "";
    (void)publish_ack(cmd_id_text, true, "reboot command reserved");
    cJSON_Delete(root);
}

static void handle_mqtt_data(esp_mqtt_event_handle_t event)
{
    if (event->data_len >= MQTT_PAYLOAD_MAX_LEN) {
        ESP_LOGW(TAG, "MQTT command payload too large: %d bytes", event->data_len);
        (void)publish_ack("", false, "payload too large");
        return;
    }

    const int payload_len = event->data_len < MQTT_PAYLOAD_MAX_LEN - 1 ? event->data_len : MQTT_PAYLOAD_MAX_LEN - 1;
    char payload[MQTT_PAYLOAD_MAX_LEN];
    memcpy(payload, event->data, payload_len);
    payload[payload_len] = '\0';

    if (event_topic_equals(event, s_channel_set_topic)) {
        handle_channel_set(payload);
    } else if (event_topic_equals(event, s_reboot_topic)) {
        handle_reboot(payload);
    }
}

static void mqtt_event_handler(void *handler_args,
                               esp_event_base_t base,
                               int32_t event_id,
                               void *event_data)
{
    (void)handler_args;
    (void)base;
    esp_mqtt_event_handle_t event = (esp_mqtt_event_handle_t)event_data;

    switch ((esp_mqtt_event_id_t)event_id) {
    case MQTT_EVENT_CONNECTED:
        s_connected = true;
        ESP_LOGI(TAG, "MQTT connected to %s", s_uri);
        (void)esp_mqtt_client_subscribe(s_client, s_channel_set_topic, 1);
        (void)esp_mqtt_client_subscribe(s_client, s_reboot_topic, 1);
        (void)publish_status("online");
        break;
    case MQTT_EVENT_DISCONNECTED:
        s_connected = false;
        ESP_LOGW(TAG, "MQTT disconnected");
        break;
    case MQTT_EVENT_DATA:
        handle_mqtt_data(event);
        break;
    case MQTT_EVENT_ERROR:
        ESP_LOGE(TAG, "MQTT event error");
        break;
    default:
        break;
    }
}

static bool sta_has_ip(void)
{
    esp_netif_t *netif = esp_netif_get_handle_from_ifkey("WIFI_STA_DEF");
    if (netif == NULL) {
        return false;
    }

    esp_netif_ip_info_t ip_info = {0};
    return esp_netif_get_ip_info(netif, &ip_info) == ESP_OK && ip_info.ip.addr != 0;
}

static void network_event_handler(void *handler_args,
                                  esp_event_base_t base,
                                  int32_t event_id,
                                  void *event_data)
{
    (void)handler_args;
    (void)event_data;

    if (base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        if (s_start_requested && !s_started) {
            esp_err_t err = start_client_if_ready();
            if (err != ESP_OK) {
                ESP_LOGE(TAG, "deferred MQTT start failed: %s", esp_err_to_name(err));
            }
        }
    } else if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        s_connected = false;
    }
}

static void telemetry_task(void *arg)
{
    (void)arg;
    while (true) {
        if (s_connected) {
            (void)publish_telemetry();
        }
        vTaskDelay(pdMS_TO_TICKS(MQTT_TELEMETRY_PERIOD_MS));
    }
}

esp_err_t mqtt_manager_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    esp_err_t err = app_storage_get_mqtt_config(&s_config);
    if (err != ESP_OK) {
        return err;
    }

    if (s_config.broker_host[0] == '\0' || s_config.device_id[0] == '\0') {
        return ESP_ERR_INVALID_STATE;
    }

    err = build_topics();
    if (err != ESP_OK) {
        return err;
    }

    err = checked_snprintf(s_uri, sizeof(s_uri), "mqtt://%s:%u", s_config.broker_host, (unsigned int)s_config.broker_port);
    if (err != ESP_OK) {
        return err;
    }

    err = checked_snprintf(s_lwt_payload,
                           sizeof(s_lwt_payload),
                           "{\"device_id\":\"%s\",\"status\":\"offline\"}",
                           s_config.device_id);
    if (err != ESP_OK) {
        return err;
    }

    const esp_mqtt_client_config_t mqtt_config = {
        .broker.address.uri = s_uri,
        .credentials.client_id = s_config.device_id,
        .session.last_will.topic = s_status_topic,
        .session.last_will.msg = s_lwt_payload,
        .session.last_will.qos = 1,
        .session.last_will.retain = 1,
        .network.reconnect_timeout_ms = 5000,
        .task.stack_size = 4096,
    };

    s_client = esp_mqtt_client_init(&mqtt_config);
    if (s_client == NULL) {
        return ESP_ERR_NO_MEM;
    }

    err = esp_mqtt_client_register_event(s_client, ESP_EVENT_ANY_ID, mqtt_event_handler, NULL);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_event_handler_instance_register(IP_EVENT,
                                              IP_EVENT_STA_GOT_IP,
                                              network_event_handler,
                                              NULL,
                                              NULL);
    if (err != ESP_OK) {
        return err;
    }

    err = esp_event_handler_instance_register(WIFI_EVENT,
                                              WIFI_EVENT_STA_DISCONNECTED,
                                              network_event_handler,
                                              NULL,
                                              NULL);
    if (err != ESP_OK) {
        return err;
    }

    s_initialized = true;
    ESP_LOGI(TAG, "MQTT manager initialized uri=%s device_id=%s", s_uri, s_config.device_id);
    return ESP_OK;
}

static esp_err_t start_client_if_ready(void)
{
    if (!s_initialized || s_client == NULL) {
        return ESP_ERR_INVALID_STATE;
    }
    if (s_started) {
        return ESP_OK;
    }
    if (!sta_has_ip()) {
        ESP_LOGI(TAG, "MQTT start deferred until STA obtains an IP address");
        return ESP_OK;
    }

    esp_err_t err = esp_mqtt_client_start(s_client);
    if (err != ESP_OK) {
        return err;
    }

    if (s_telemetry_task == NULL) {
        if (xTaskCreate(telemetry_task, "mqtt_telemetry", 4096, NULL, 5, &s_telemetry_task) != pdPASS) {
            return ESP_ERR_NO_MEM;
        }
    }

    s_started = true;
    return ESP_OK;
}

esp_err_t mqtt_manager_start(void)
{
    s_start_requested = true;
    return start_client_if_ready();
}

esp_err_t mqtt_manager_stop(void)
{
    s_start_requested = false;
    if (!s_started || s_client == NULL) {
        return ESP_OK;
    }

    if (s_connected) {
        (void)publish_status("offline");
    }
    s_connected = false;
    s_started = false;
    return esp_mqtt_client_stop(s_client);
}

bool mqtt_manager_is_connected(void)
{
    return s_connected;
}
