#include "app_ble.h"

#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_time.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "host/ble_hs.h"
#include "host/ble_hs_mbuf.h"
#include "host/ble_store.h"
#include "host/ble_uuid.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "os/os_mbuf.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "sdkconfig.h"

static const char *TAG = "app_ble";

#define APP_BLE_DEVICE_NAME "ESP32S3_BLE_TEST"
#define APP_BLE_DEFAULT_VALUE "hello from esp32s3"
#define APP_BLE_PONG_VALUE "pong"
#define APP_BLE_TIME_PREFIX "TIME:"
#define APP_BLE_TIME_OK_PREFIX "TIME_OK:"
#define APP_BLE_TIME_ERR_VALUE "TIME_ERR"
#define APP_BLE_VALUE_MAX_LEN 64

void ble_store_config_init(void);

static int app_ble_gap_event(struct ble_gap_event *event, void *arg);
static int app_ble_gatt_access(uint16_t conn_handle, uint16_t attr_handle,
                               struct ble_gatt_access_ctxt *ctxt, void *arg);
static void app_ble_on_reset(int reason);
static void app_ble_on_sync(void);
static void app_ble_host_task(void *param);

static uint8_t s_own_addr_type;
static uint16_t s_conn_handle = BLE_HS_CONN_HANDLE_NONE;
static uint16_t s_demo_chr_val_handle;
static bool s_notify_enabled;
static bool s_ble_initialized;
static bool s_ble_started;
static char s_demo_chr_value[APP_BLE_VALUE_MAX_LEN] = APP_BLE_DEFAULT_VALUE;

static const ble_uuid128_t s_demo_service_uuid =
    BLE_UUID128_INIT(0x6e, 0x40, 0x00, 0x01, 0xb5, 0xa3, 0xf3, 0x93,
                     0xe0, 0xa9, 0xe5, 0x0e, 0x24, 0xdc, 0xca, 0x9e);
static const ble_uuid128_t s_demo_chr_uuid =
    BLE_UUID128_INIT(0x6e, 0x40, 0x00, 0x02, 0xb5, 0xa3, 0xf3, 0x93,
                     0xe0, 0xa9, 0xe5, 0x0e, 0x24, 0xdc, 0xca, 0x9e);

static const struct ble_gatt_svc_def s_gatt_svcs[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &s_demo_service_uuid.u,
        .characteristics = (struct ble_gatt_chr_def[]) {
            {
                .uuid = &s_demo_chr_uuid.u,
                .access_cb = app_ble_gatt_access,
                .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_NOTIFY,
                .val_handle = &s_demo_chr_val_handle,
            },
            {0},
        },
    },
    {0},
};

static void app_ble_format_addr(char *addr_str, size_t addr_str_len, const uint8_t addr[6])
{
    snprintf(addr_str, addr_str_len, "%02X:%02X:%02X:%02X:%02X:%02X",
             addr[5], addr[4], addr[3], addr[2], addr[1], addr[0]);
}

static void app_ble_set_value(const char *value)
{
    strlcpy(s_demo_chr_value, value, sizeof(s_demo_chr_value));
}

static void app_ble_set_binary_value(const uint8_t *data, uint16_t len)
{
    uint16_t copy_len = len;
    if (copy_len >= sizeof(s_demo_chr_value)) {
        copy_len = sizeof(s_demo_chr_value) - 1;
    }

    memcpy(s_demo_chr_value, data, copy_len);
    s_demo_chr_value[copy_len] = '\0';
}

static bool app_ble_parse_time_command(const char *command,
                                       int64_t *epoch_seconds,
                                       int32_t *tz_offset_min)
{
    if (command == NULL || epoch_seconds == NULL || tz_offset_min == NULL) {
        return false;
    }

    if (strncmp(command, APP_BLE_TIME_PREFIX, strlen(APP_BLE_TIME_PREFIX)) != 0) {
        return false;
    }

    const char *epoch_start = command + strlen(APP_BLE_TIME_PREFIX);
    char *endptr = NULL;
    errno = 0;
    long long parsed_epoch = strtoll(epoch_start, &endptr, 10);
    if (errno != 0 || endptr == epoch_start || *endptr != ':' || parsed_epoch < 0) {
        return false;
    }

    const char *tz_start = endptr + 1;
    errno = 0;
    long parsed_tz = strtol(tz_start, &endptr, 10);
    if (errno != 0 || endptr == tz_start || *endptr != '\0') {
        return false;
    }

    if (parsed_tz < -1440 || parsed_tz > 1440) {
        return false;
    }

    *epoch_seconds = (int64_t)parsed_epoch;
    *tz_offset_min = (int32_t)parsed_tz;
    return true;
}

static void app_ble_set_time_error_value(void)
{
    app_ble_set_value(APP_BLE_TIME_ERR_VALUE);
}

static esp_err_t app_ble_handle_time_command(const char *command)
{
    int64_t epoch_seconds = 0;
    int32_t tz_offset_min = 0;

    ESP_LOGI(TAG, "received time sync command");

    if (!app_ble_parse_time_command(command, &epoch_seconds, &tz_offset_min)) {
        ESP_LOGW(TAG, "invalid time sync command: %s", command);
        app_ble_set_time_error_value();
        return ESP_ERR_INVALID_ARG;
    }

    ESP_LOGI(TAG, "epoch=%" PRId64, epoch_seconds);
    ESP_LOGI(TAG, "timezone offset=%" PRId32, tz_offset_min);

    esp_err_t err = app_time_set_from_epoch(epoch_seconds, tz_offset_min);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to set time: %s", esp_err_to_name(err));
        app_ble_set_time_error_value();
        return err;
    }

    char formatted_time[48];
    err = app_time_format_local(formatted_time, sizeof(formatted_time));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to format local time: %s", esp_err_to_name(err));
        app_ble_set_time_error_value();
        return err;
    }

    ESP_LOGI(TAG, "formatted local time=%s", formatted_time);

    char response[APP_BLE_VALUE_MAX_LEN];
    int written = snprintf(response, sizeof(response), "%s%s",
                           APP_BLE_TIME_OK_PREFIX, formatted_time);
    if (written < 0 || (size_t)written >= sizeof(response)) {
        app_ble_set_time_error_value();
        return ESP_ERR_NO_MEM;
    }

    app_ble_set_value(response);
    return ESP_OK;
}

static int app_ble_notify_current_value(void)
{
    if (!s_notify_enabled || s_conn_handle == BLE_HS_CONN_HANDLE_NONE) {
        return 0;
    }

    struct os_mbuf *om = ble_hs_mbuf_from_flat(s_demo_chr_value,
                                               strlen(s_demo_chr_value));
    if (om == NULL) {
        ESP_LOGE(TAG, "failed to allocate notify buffer");
        return BLE_HS_ENOMEM;
    }

    int rc = ble_gatts_notify_custom(s_conn_handle, s_demo_chr_val_handle, om);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to send notify, rc=%d", rc);
        return rc;
    }

    ESP_LOGI(TAG, "notify sent: %s", s_demo_chr_value);
    return 0;
}

static int app_ble_gatt_access(uint16_t conn_handle, uint16_t attr_handle,
                               struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    (void)arg;

    if (attr_handle != s_demo_chr_val_handle) {
        ESP_LOGE(TAG, "unexpected GATT attr handle: %d", attr_handle);
        return BLE_ATT_ERR_UNLIKELY;
    }

    switch (ctxt->op) {
    case BLE_GATT_ACCESS_OP_READ_CHR: {
        ESP_LOGI(TAG, "read data: %s", s_demo_chr_value);
        int rc = os_mbuf_append(ctxt->om, s_demo_chr_value, strlen(s_demo_chr_value));
        return rc == 0 ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
    }

    case BLE_GATT_ACCESS_OP_WRITE_CHR: {
        uint8_t data[APP_BLE_VALUE_MAX_LEN];
        uint16_t data_len = 0;
        int rc = ble_hs_mbuf_to_flat(ctxt->om, data, sizeof(data) - 1, &data_len);
        if (rc != 0) {
            ESP_LOGE(TAG, "failed to read write data, rc=%d", rc);
            return BLE_ATT_ERR_UNLIKELY;
        }

        data[data_len] = '\0';
        ESP_LOGI(TAG, "write data: %.*s", data_len, (const char *)data);

        if (data_len == strlen("ping") && memcmp(data, "ping", data_len) == 0) {
            app_ble_set_value(APP_BLE_PONG_VALUE);
            rc = app_ble_notify_current_value();
            return rc == 0 ? 0 : BLE_ATT_ERR_UNLIKELY;
        }

        if (data_len >= strlen(APP_BLE_TIME_PREFIX) &&
            memcmp(data, APP_BLE_TIME_PREFIX, strlen(APP_BLE_TIME_PREFIX)) == 0) {
            esp_err_t err = app_ble_handle_time_command((const char *)data);
            rc = app_ble_notify_current_value();
            if (rc != 0) {
                return BLE_ATT_ERR_UNLIKELY;
            }
            if (err != ESP_OK) {
                ESP_LOGW(TAG, "time sync command failed, response=%s", s_demo_chr_value);
            }
            return 0;
        }

        app_ble_set_binary_value(data, data_len);
        rc = app_ble_notify_current_value();
        return rc == 0 ? 0 : BLE_ATT_ERR_UNLIKELY;
    }

    default:
        ESP_LOGE(TAG, "unexpected GATT operation: %d", ctxt->op);
        return BLE_ATT_ERR_UNLIKELY;
    }
}

static void app_ble_gatt_register_cb(struct ble_gatt_register_ctxt *ctxt, void *arg)
{
    (void)arg;

    char uuid_str[BLE_UUID_STR_LEN];

    switch (ctxt->op) {
    case BLE_GATT_REGISTER_OP_SVC:
        ESP_LOGI(TAG, "GATT service registered uuid=%s handle=%d",
                 ble_uuid_to_str(ctxt->svc.svc_def->uuid, uuid_str),
                 ctxt->svc.handle);
        break;

    case BLE_GATT_REGISTER_OP_CHR:
        ESP_LOGI(TAG, "GATT characteristic registered uuid=%s val_handle=%d",
                 ble_uuid_to_str(ctxt->chr.chr_def->uuid, uuid_str),
                 ctxt->chr.val_handle);
        break;

    default:
        break;
    }
}

static int app_ble_start_advertising(void)
{
    int rc = ble_hs_util_ensure_addr(0);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to ensure BLE address, rc=%d", rc);
        return rc;
    }

    rc = ble_hs_id_infer_auto(0, &s_own_addr_type);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to infer BLE address type, rc=%d", rc);
        return rc;
    }

    uint8_t addr_val[6] = {0};
    rc = ble_hs_id_copy_addr(s_own_addr_type, addr_val, NULL);
    if (rc == 0) {
        char addr_str[18];
        app_ble_format_addr(addr_str, sizeof(addr_str), addr_val);
        ESP_LOGI(TAG, "BLE address: %s", addr_str);
    }

    struct ble_hs_adv_fields fields = {0};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.tx_pwr_lvl_is_present = 1;
    fields.tx_pwr_lvl = BLE_HS_ADV_TX_PWR_LVL_AUTO;
    fields.name = (uint8_t *)APP_BLE_DEVICE_NAME;
    fields.name_len = strlen(APP_BLE_DEVICE_NAME);
    fields.name_is_complete = 1;

    rc = ble_gap_adv_set_fields(&fields);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to set advertising fields, rc=%d", rc);
        return rc;
    }

    struct ble_gap_adv_params adv_params = {0};
    adv_params.conn_mode = BLE_GAP_CONN_MODE_UND;
    adv_params.disc_mode = BLE_GAP_DISC_MODE_GEN;

    rc = ble_gap_adv_start(s_own_addr_type, NULL, BLE_HS_FOREVER,
                           &adv_params, app_ble_gap_event, NULL);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to start advertising, rc=%d", rc);
        return rc;
    }

    ESP_LOGI(TAG, "advertising started");
    return 0;
}

static int app_ble_gap_event(struct ble_gap_event *event, void *arg)
{
    (void)arg;

    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (event->connect.status == 0) {
            s_conn_handle = event->connect.conn_handle;
            ESP_LOGI(TAG, "connected, conn_handle=%d", s_conn_handle);
        } else {
            ESP_LOGW(TAG, "connection failed, status=%d", event->connect.status);
            app_ble_start_advertising();
        }
        return 0;

    case BLE_GAP_EVENT_DISCONNECT:
        ESP_LOGI(TAG, "disconnected, reason=%d", event->disconnect.reason);
        s_conn_handle = BLE_HS_CONN_HANDLE_NONE;
        s_notify_enabled = false;
        app_ble_start_advertising();
        return 0;

    case BLE_GAP_EVENT_ADV_COMPLETE:
        ESP_LOGI(TAG, "advertising complete, reason=%d", event->adv_complete.reason);
        app_ble_start_advertising();
        return 0;

    case BLE_GAP_EVENT_SUBSCRIBE:
        if (event->subscribe.attr_handle == s_demo_chr_val_handle) {
            s_notify_enabled = event->subscribe.cur_notify;
            s_conn_handle = event->subscribe.conn_handle;
            ESP_LOGI(TAG, "notify subscription %s, conn_handle=%d",
                     s_notify_enabled ? "enabled" : "disabled",
                     s_conn_handle);
        }
        return 0;

    case BLE_GAP_EVENT_NOTIFY_TX:
        ESP_LOGI(TAG, "notify tx, conn_handle=%d attr_handle=%d status=%d",
                 event->notify_tx.conn_handle,
                 event->notify_tx.attr_handle,
                 event->notify_tx.status);
        return 0;

    case BLE_GAP_EVENT_MTU:
        ESP_LOGI(TAG, "MTU updated, conn_handle=%d mtu=%d",
                 event->mtu.conn_handle, event->mtu.value);
        return 0;

    default:
        return 0;
    }
}

static void app_ble_on_reset(int reason)
{
    ESP_LOGE(TAG, "BLE host reset, reason=%d", reason);
}

static void app_ble_on_sync(void)
{
    app_ble_start_advertising();
}

static void app_ble_host_task(void *param)
{
    (void)param;

    ESP_LOGI(TAG, "BLE host task started");
    nimble_port_run();
    nimble_port_freertos_deinit();
    s_ble_started = false;
    vTaskDelete(NULL);
}

esp_err_t app_ble_init(void)
{
    if (s_ble_initialized) {
        ESP_LOGW(TAG, "BLE already initialized");
        return ESP_OK;
    }

    esp_err_t err = nimble_port_init();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nimble_port_init failed: %s", esp_err_to_name(err));
        return err;
    }

    ble_svc_gap_init();
    int rc = ble_svc_gap_device_name_set(APP_BLE_DEVICE_NAME);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to set BLE device name, rc=%d", rc);
        return ESP_FAIL;
    }

    ble_svc_gatt_init();
    rc = ble_gatts_count_cfg(s_gatt_svcs);
    if (rc != 0) {
        ESP_LOGE(TAG, "ble_gatts_count_cfg failed, rc=%d", rc);
        return ESP_FAIL;
    }

    rc = ble_gatts_add_svcs(s_gatt_svcs);
    if (rc != 0) {
        ESP_LOGE(TAG, "ble_gatts_add_svcs failed, rc=%d", rc);
        return ESP_FAIL;
    }

    ble_hs_cfg.reset_cb = app_ble_on_reset;
    ble_hs_cfg.sync_cb = app_ble_on_sync;
    ble_hs_cfg.gatts_register_cb = app_ble_gatt_register_cb;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;
    ble_store_config_init();

    app_ble_set_value(APP_BLE_DEFAULT_VALUE);
    s_ble_initialized = true;

    ESP_LOGI(TAG, "BLE init done");
    return ESP_OK;
}

esp_err_t app_ble_start(void)
{
    if (!s_ble_initialized) {
        ESP_LOGE(TAG, "BLE is not initialized");
        return ESP_ERR_INVALID_STATE;
    }

    if (s_ble_started) {
        ESP_LOGW(TAG, "BLE already started");
        return ESP_OK;
    }

    nimble_port_freertos_init(app_ble_host_task);
    s_ble_started = true;

    return ESP_OK;
}

esp_err_t app_ble_stop(void)
{
    if (!s_ble_started) {
        ESP_LOGW(TAG, "BLE is not started");
        return ESP_OK;
    }

    int rc = ble_gap_adv_stop();
    if (rc != 0 && rc != BLE_HS_EALREADY && rc != BLE_HS_ENOENT) {
        ESP_LOGW(TAG, "ble_gap_adv_stop returned rc=%d", rc);
    }

    rc = nimble_port_stop();
    if (rc != 0) {
        ESP_LOGE(TAG, "nimble_port_stop failed, rc=%d", rc);
        return ESP_FAIL;
    }

    ESP_LOGI(TAG, "BLE stop requested");
    return ESP_OK;
}
