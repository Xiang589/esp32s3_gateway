#pragma once

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "motor_protocol.h"

#ifdef __cplusplus
extern "C" {
#endif

#define GATEWAY_EVENT_WIFI_CONNECTED BIT0
#define GATEWAY_EVENT_BLE_CONNECTED BIT1
#define GATEWAY_EVENT_STM32_ALIVE BIT2
#define GATEWAY_EVENT_COMM_TIMEOUT BIT3
#define GATEWAY_EVENT_FAULT BIT4
#define GATEWAY_EVENT_PC_CLIENT_CONNECTED BIT5

#define GATEWAY_COMMAND_QUEUE_LEN 10
#define GATEWAY_UART_TX_QUEUE_LEN 10

typedef enum {
    GATEWAY_STATE_INIT = 0,
    GATEWAY_STATE_IDLE,
    GATEWAY_STATE_WIFI_READY,
    GATEWAY_STATE_STM32_LINK_READY,
    GATEWAY_STATE_RUNNING,
    GATEWAY_STATE_FAULT,
} gateway_state_t;

typedef enum {
    GATEWAY_COMMAND_SOURCE_WIFI = 0,
    GATEWAY_COMMAND_SOURCE_BLE,
} gateway_command_source_t;

typedef struct {
    gateway_command_source_t source;
    MotorProtocol_CommandType_t command;
    uint8_t sequence;
    uint8_t length;
    uint8_t payload[MOTOR_PROTOCOL_MAX_PAYLOAD_LEN];
} gateway_command_t;

esp_err_t gateway_core_init(void);
esp_err_t gateway_core_start(void);
esp_err_t gateway_core_enter_fault(const char *reason);
esp_err_t gateway_core_set_state(gateway_state_t state);
gateway_state_t gateway_core_get_state(void);
esp_err_t gateway_core_set_event_bits(EventBits_t bits);
esp_err_t gateway_core_clear_event_bits(EventBits_t bits);
QueueHandle_t gateway_core_get_command_queue(void);
QueueHandle_t gateway_core_get_uart_tx_queue(void);
EventGroupHandle_t gateway_core_get_event_group(void);
const char *gateway_core_state_to_string(gateway_state_t state);

#ifdef __cplusplus
}
#endif
