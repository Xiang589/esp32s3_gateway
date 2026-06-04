#include "gateway_core.h"

#include <stdbool.h>

#include "esp_log.h"
#include "freertos/timers.h"

static const char *TAG = "gateway_core";

#define KEEPALIVE_TIMER_PERIOD_MS 1000
#define STATUS_QUERY_TIMER_PERIOD_MS 500

static QueueHandle_t s_command_queue;
static QueueHandle_t s_uart_tx_queue;
static EventGroupHandle_t s_event_group;
static TimerHandle_t s_keepalive_timer;
static TimerHandle_t s_status_query_timer;
static gateway_state_t s_state = GATEWAY_STATE_INIT;
static portMUX_TYPE s_state_lock = portMUX_INITIALIZER_UNLOCKED;
static bool s_initialized;

const char *gateway_core_state_to_string(gateway_state_t state)
{
    switch (state) {
    case GATEWAY_STATE_INIT:
        return "INIT";
    case GATEWAY_STATE_IDLE:
        return "IDLE";
    case GATEWAY_STATE_WIFI_READY:
        return "WIFI_READY";
    case GATEWAY_STATE_STM32_LINK_READY:
        return "STM32_LINK_READY";
    case GATEWAY_STATE_RUNNING:
        return "RUNNING";
    case GATEWAY_STATE_FAULT:
        return "FAULT";
    default:
        return "UNKNOWN";
    }
}

static void keepalive_timer_cb(TimerHandle_t timer)
{
    (void)timer;
    ESP_LOGD(TAG, "keepalive timer tick; STM32 ping scheduling is reserved for UART integration");
}

static void status_query_timer_cb(TimerHandle_t timer)
{
    (void)timer;
    ESP_LOGD(TAG, "status query timer tick; GET_STATUS scheduling is reserved for command routing");
}

esp_err_t gateway_core_set_state(gateway_state_t state)
{
    portENTER_CRITICAL(&s_state_lock);
    gateway_state_t previous = s_state;
    s_state = state;
    portEXIT_CRITICAL(&s_state_lock);

    if (previous != state) {
        ESP_LOGI(TAG, "state %s -> %s",
                 gateway_core_state_to_string(previous),
                 gateway_core_state_to_string(state));
    }

    return ESP_OK;
}

gateway_state_t gateway_core_get_state(void)
{
    portENTER_CRITICAL(&s_state_lock);
    gateway_state_t state = s_state;
    portEXIT_CRITICAL(&s_state_lock);
    return state;
}

esp_err_t gateway_core_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    s_command_queue = xQueueCreate(GATEWAY_COMMAND_QUEUE_LEN, sizeof(gateway_command_t));
    s_uart_tx_queue = xQueueCreate(GATEWAY_UART_TX_QUEUE_LEN, sizeof(MotorProtocol_Frame_t));
    s_event_group = xEventGroupCreate();
    s_keepalive_timer = xTimerCreate("gw_keepalive",
                                     pdMS_TO_TICKS(KEEPALIVE_TIMER_PERIOD_MS),
                                     pdTRUE,
                                     NULL,
                                     keepalive_timer_cb);
    s_status_query_timer = xTimerCreate("gw_status_query",
                                        pdMS_TO_TICKS(STATUS_QUERY_TIMER_PERIOD_MS),
                                        pdTRUE,
                                        NULL,
                                        status_query_timer_cb);

    if (s_command_queue == NULL || s_uart_tx_queue == NULL || s_event_group == NULL ||
        s_keepalive_timer == NULL || s_status_query_timer == NULL) {
        return ESP_ERR_NO_MEM;
    }

    s_initialized = true;
    return gateway_core_set_state(GATEWAY_STATE_INIT);
}

esp_err_t gateway_core_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (xTimerStart(s_keepalive_timer, 0) != pdPASS ||
        xTimerStart(s_status_query_timer, 0) != pdPASS) {
        return ESP_FAIL;
    }

    return gateway_core_set_state(GATEWAY_STATE_IDLE);
}

esp_err_t gateway_core_enter_fault(const char *reason)
{
    if (s_event_group != NULL) {
        xEventGroupSetBits(s_event_group, GATEWAY_EVENT_FAULT);
    }

    ESP_LOGE(TAG, "entering fault state: %s", reason != NULL ? reason : "unspecified");
    return gateway_core_set_state(GATEWAY_STATE_FAULT);
}

esp_err_t gateway_core_set_event_bits(EventBits_t bits)
{
    if (s_event_group == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    xEventGroupSetBits(s_event_group, bits);
    return ESP_OK;
}

esp_err_t gateway_core_clear_event_bits(EventBits_t bits)
{
    if (s_event_group == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    xEventGroupClearBits(s_event_group, bits);
    return ESP_OK;
}

QueueHandle_t gateway_core_get_command_queue(void)
{
    return s_command_queue;
}

QueueHandle_t gateway_core_get_uart_tx_queue(void)
{
    return s_uart_tx_queue;
}

EventGroupHandle_t gateway_core_get_event_group(void)
{
    return s_event_group;
}
