#include "ble_manager.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "board_config.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/timers.h"
#include "gateway_core.h"
#include "host/ble_att.h"
#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "host/ble_uuid.h"
#include "host/util/util.h"
#include "motor_protocol.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "os/os_mbuf.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "status_cache.h"
#include "tcp_server.h"
#include "wifi_manager.h"

static const char *TAG = "ble_manager";

#define BLE_HEARTBEAT_PERIOD_MS 1000

static const ble_uuid128_t s_diag_service_uuid =
    BLE_UUID128_INIT(0x41, 0x72, 0x97, 0x13, 0x88, 0x20, 0x4a, 0xa1,
                     0x8b, 0x10, 0x20, 0x9f, 0x00, 0x00, 0x00, 0x01);
static const ble_uuid128_t s_status_chr_uuid =
    BLE_UUID128_INIT(0x41, 0x72, 0x97, 0x13, 0x88, 0x20, 0x4a, 0xa1,
                     0x8b, 0x10, 0x20, 0x9f, 0x00, 0x00, 0x00, 0x02);
static const ble_uuid128_t s_heartbeat_chr_uuid =
    BLE_UUID128_INIT(0x41, 0x72, 0x97, 0x13, 0x88, 0x20, 0x4a, 0xa1,
                     0x8b, 0x10, 0x20, 0x9f, 0x00, 0x00, 0x00, 0x03);
static const ble_uuid128_t s_command_chr_uuid =
    BLE_UUID128_INIT(0x41, 0x72, 0x97, 0x13, 0x88, 0x20, 0x4a, 0xa1,
                     0x8b, 0x10, 0x20, 0x9f, 0x00, 0x00, 0x00, 0x04);

static uint16_t s_heartbeat_val_handle;
static uint8_t s_own_addr_type;
static uint16_t s_conn_handle;
static TimerHandle_t s_heartbeat_timer;
static uint32_t s_heartbeat_counter;
static char s_heartbeat_text[32];
static bool s_initialized;
static bool s_enabled;
static bool s_started;
static bool s_connected;

void ble_store_config_init(void);

static int gap_event(struct ble_gap_event *event, void *arg);

static void build_status_text(char *buffer, size_t buffer_len)
{
    status_cache_snapshot_t snapshot = {0};
    (void)status_cache_get(&snapshot);

    uint32_t fault_flags = snapshot.fault_flags;
    if (!snapshot.link_alive) {
        fault_flags |= MOTOR_PROTOCOL_FAULT_STM32_OFFLINE;
    }

    (void)snprintf(buffer,
                   buffer_len,
                   "{\"wifi\":%u,\"client\":%u,\"stm32\":%u,\"fault\":%lu,\"up\":%lu}",
                   wifi_manager_is_connected() ? 1U : 0U,
                   tcp_server_is_client_connected() ? 1U : 0U,
                   snapshot.link_alive ? 1U : 0U,
                   (unsigned long)fault_flags,
                   (unsigned long)(xTaskGetTickCount() / configTICK_RATE_HZ));
}

static void update_heartbeat_text(void)
{
    ++s_heartbeat_counter;
    (void)snprintf(s_heartbeat_text,
                   sizeof(s_heartbeat_text),
                   "hb=%lu",
                   (unsigned long)s_heartbeat_counter);
}

static int append_text(struct os_mbuf *om, const char *text)
{
    int rc = os_mbuf_append(om, text, strlen(text));
    return rc == 0 ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
}

static bool write_is_allowed_diag_command(const char *command)
{
    return strcmp(command, "PING") == 0 || strcmp(command, "GET_STATUS") == 0;
}

static int gatt_access(uint16_t conn_handle,
                       uint16_t attr_handle,
                       struct ble_gatt_access_ctxt *ctxt,
                       void *arg)
{
    (void)conn_handle;
    (void)arg;

    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        if (ble_uuid_cmp(ctxt->chr->uuid, &s_status_chr_uuid.u) == 0) {
            char status_text[96];
            build_status_text(status_text, sizeof(status_text));
            return append_text(ctxt->om, status_text);
        }

        if (ble_uuid_cmp(ctxt->chr->uuid, &s_heartbeat_chr_uuid.u) == 0) {
            update_heartbeat_text();
            return append_text(ctxt->om, s_heartbeat_text);
        }
    }

    if (ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR &&
        ble_uuid_cmp(ctxt->chr->uuid, &s_command_chr_uuid.u) == 0) {
        char command[24];
        uint16_t command_len = 0;
        int rc = ble_hs_mbuf_to_flat(ctxt->om, command, sizeof(command) - 1U, &command_len);
        if (rc != 0) {
            return BLE_ATT_ERR_UNLIKELY;
        }

        command[command_len] = '\0';
        if (!write_is_allowed_diag_command(command)) {
            ESP_LOGW(TAG, "BLE command rejected: %s", command);
            return BLE_ATT_ERR_VALUE_NOT_ALLOWED;
        }

        ESP_LOGI(TAG, "BLE diagnostic command accepted: %s", command);
        update_heartbeat_text();
        if (s_heartbeat_val_handle != 0U) {
            ble_gatts_chr_updated(s_heartbeat_val_handle);
        }
        (void)attr_handle;
        return 0;
    }

    return BLE_ATT_ERR_UNLIKELY;
}

static const struct ble_gatt_svc_def s_gatt_services[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &s_diag_service_uuid.u,
        .characteristics = (struct ble_gatt_chr_def[])
        {
            {
                .uuid = &s_status_chr_uuid.u,
                .access_cb = gatt_access,
                .flags = BLE_GATT_CHR_F_READ,
            },
            {
                .uuid = &s_heartbeat_chr_uuid.u,
                .access_cb = gatt_access,
                .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_NOTIFY,
                .val_handle = &s_heartbeat_val_handle,
            },
            {
                .uuid = &s_command_chr_uuid.u,
                .access_cb = gatt_access,
                .flags = BLE_GATT_CHR_F_WRITE,
            },
            {
                0,
            },
        },
    },
    {
        0,
    },
};

static void advertise(void)
{
    struct ble_hs_adv_fields fields;
    memset(&fields, 0, sizeof(fields));
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.tx_pwr_lvl_is_present = 1;
    fields.tx_pwr_lvl = BLE_HS_ADV_TX_PWR_LVL_AUTO;
    const char *name = ble_svc_gap_device_name();
    fields.name = (uint8_t *)name;
    fields.name_len = strlen(name);
    fields.name_is_complete = 1;

    int rc = ble_gap_adv_set_fields(&fields);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to set BLE advertising fields rc=%d", rc);
        return;
    }

    struct ble_gap_adv_params adv_params;
    memset(&adv_params, 0, sizeof(adv_params));
    adv_params.conn_mode = BLE_GAP_CONN_MODE_UND;
    adv_params.disc_mode = BLE_GAP_DISC_MODE_GEN;

    rc = ble_gap_adv_start(s_own_addr_type,
                           NULL,
                           BLE_HS_FOREVER,
                           &adv_params,
                           gap_event,
                           NULL);
    if (rc != 0) {
        ESP_LOGE(TAG, "failed to start BLE advertising rc=%d", rc);
    } else {
        ESP_LOGI(TAG, "BLE advertising as %s", name);
    }
}

static int gap_event(struct ble_gap_event *event, void *arg)
{
    (void)arg;

    switch (event->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (event->connect.status == 0) {
            s_connected = true;
            s_conn_handle = event->connect.conn_handle;
            (void)gateway_core_set_event_bits(GATEWAY_EVENT_BLE_CONNECTED);
            ESP_LOGI(TAG, "BLE client connected");
        } else {
            ESP_LOGW(TAG, "BLE connect failed status=%d", event->connect.status);
            advertise();
        }
        return 0;

    case BLE_GAP_EVENT_DISCONNECT:
        s_connected = false;
        s_conn_handle = 0;
        (void)gateway_core_clear_event_bits(GATEWAY_EVENT_BLE_CONNECTED);
        ESP_LOGI(TAG, "BLE client disconnected reason=%d", event->disconnect.reason);
        advertise();
        return 0;

    case BLE_GAP_EVENT_ADV_COMPLETE:
        ESP_LOGI(TAG, "BLE advertising complete; restarting");
        advertise();
        return 0;

    case BLE_GAP_EVENT_SUBSCRIBE:
        ESP_LOGI(TAG, "BLE subscribe attr=%u notify=%u",
                 event->subscribe.attr_handle,
                 event->subscribe.cur_notify);
        return 0;

    default:
        return 0;
    }
}

static void on_reset(int reason)
{
    ESP_LOGE(TAG, "BLE host reset reason=%d", reason);
}

static void on_sync(void)
{
    int rc = ble_hs_util_ensure_addr(0);
    assert(rc == 0);

    rc = ble_hs_id_infer_auto(0, &s_own_addr_type);
    assert(rc == 0);

    advertise();
}

static void host_task(void *param)
{
    (void)param;
    ESP_LOGI(TAG, "BLE host task started");
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static void heartbeat_timer_cb(TimerHandle_t timer)
{
    (void)timer;

    if (!s_started) {
        return;
    }

    update_heartbeat_text();
    if (s_connected && s_heartbeat_val_handle != 0U) {
        ble_gatts_chr_updated(s_heartbeat_val_handle);
        ESP_LOGD(TAG, "BLE heartbeat notify conn=%u %s", s_conn_handle, s_heartbeat_text);
    }
}

esp_err_t ble_manager_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    const board_config_t *config = board_config_get();
    s_enabled = config != NULL && config->ble_default_enabled;
    s_initialized = true;

    if (!s_enabled) {
        ESP_LOGI(TAG, "BLE diagnostics disabled by board config");
        return ESP_OK;
    }

    s_heartbeat_timer = xTimerCreate("ble_hb",
                                     pdMS_TO_TICKS(BLE_HEARTBEAT_PERIOD_MS),
                                     pdTRUE,
                                     NULL,
                                     heartbeat_timer_cb);
    if (s_heartbeat_timer == NULL) {
        return ESP_ERR_NO_MEM;
    }

    ESP_LOGI(TAG, "BLE diagnostics initialized");
    return ESP_OK;
}

esp_err_t ble_manager_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (!s_enabled) {
        return ESP_OK;
    }

    if (s_started) {
        return ESP_OK;
    }

    esp_err_t err = nimble_port_init();
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nimble_port_init failed: %s", esp_err_to_name(err));
        return err;
    }

    ble_hs_cfg.reset_cb = on_reset;
    ble_hs_cfg.sync_cb = on_sync;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;

    ble_svc_gap_init();
    ble_svc_gatt_init();

    int rc = ble_gatts_count_cfg(s_gatt_services);
    if (rc != 0) {
        ESP_LOGE(TAG, "ble_gatts_count_cfg failed rc=%d", rc);
        return ESP_FAIL;
    }

    rc = ble_gatts_add_svcs(s_gatt_services);
    if (rc != 0) {
        ESP_LOGE(TAG, "ble_gatts_add_svcs failed rc=%d", rc);
        return ESP_FAIL;
    }

    const board_config_t *config = board_config_get();
    rc = ble_svc_gap_device_name_set(config != NULL ? config->device_name : "esp32s3-gateway");
    if (rc != 0) {
        ESP_LOGE(TAG, "ble_svc_gap_device_name_set failed rc=%d", rc);
        return ESP_FAIL;
    }

    ble_store_config_init();
    nimble_port_freertos_init(host_task);

    s_started = true;
    update_heartbeat_text();
    if (xTimerStart(s_heartbeat_timer, 0) != pdPASS) {
        return ESP_FAIL;
    }

    ESP_LOGI(TAG, "BLE diagnostic service started");
    return ESP_OK;
}

esp_err_t ble_manager_stop(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    s_started = false;
    s_connected = false;
    if (s_heartbeat_timer != NULL) {
        (void)xTimerStop(s_heartbeat_timer, 0);
    }
    (void)gateway_core_clear_event_bits(GATEWAY_EVENT_BLE_CONNECTED);
    return ESP_OK;
}

bool ble_manager_is_connected(void)
{
    return s_connected;
}
