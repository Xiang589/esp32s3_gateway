#include "stm32_uart.h"

#include <string.h>

#include "board_config.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "gateway_core.h"
#include "status_cache.h"

static const char *TAG = "stm32_uart";

#define STM32_UART_EVENT_QUEUE_LEN 20
#define STM32_UART_TX_QUEUE_LEN 10
#define STM32_UART_RX_TASK_STACK_SIZE 4096
#define STM32_UART_TX_TASK_STACK_SIZE 4096
#define STM32_UART_TASK_PRIORITY 8
#define STM32_UART_READ_CHUNK_SIZE 128

static const board_config_t *s_board;
static QueueHandle_t s_uart_event_queue;
static QueueHandle_t s_tx_queue;
static TaskHandle_t s_rx_task_handle;
static TaskHandle_t s_tx_task_handle;
static MotorProtocol_Decoder_t s_decoder;
static bool s_initialized;
static bool s_started;
static uint8_t s_keepalive_sequence;

static void process_rx_byte(uint8_t byte)
{
    MotorProtocol_Frame_t frame;
    MotorProtocol_Result_t result = MotorProtocol_DecodeByte(&s_decoder, byte, &frame);

    if (result == MOTOR_PROTOCOL_RESULT_FRAME_READY) {
        (void)status_cache_note_rx();
        (void)gateway_core_set_event_bits(GATEWAY_EVENT_STM32_ALIVE);
        ESP_LOGI(TAG, "received STM32 frame type=0x%02x seq=%u len=%u",
                 frame.type,
                 frame.sequence,
                 frame.length);

        if (frame.type == MOTOR_PROTOCOL_CMD_PONG ||
            frame.type == MOTOR_PROTOCOL_CMD_STATUS_REPORT) {
            (void)status_cache_set_link_alive(true);
            (void)gateway_core_set_state(GATEWAY_STATE_STM32_LINK_READY);
        }
    } else if (result == MOTOR_PROTOCOL_RESULT_ERR_CRC) {
        ESP_LOGW(TAG, "discarded STM32 frame with invalid CRC");
    } else if (result == MOTOR_PROTOCOL_RESULT_ERR_PAYLOAD_TOO_LONG) {
        ESP_LOGW(TAG, "discarded STM32 frame with oversized payload");
    }
}

static void rx_task(void *arg)
{
    (void)arg;

    uint8_t data[STM32_UART_READ_CHUNK_SIZE];
    uart_event_t event;

    while (true) {
        if (xQueueReceive(s_uart_event_queue, &event, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        switch (event.type) {
        case UART_DATA: {
            size_t remaining = event.size;
            while (remaining > 0U) {
                const uint32_t to_read = remaining > sizeof(data) ? sizeof(data) : remaining;
                const int len = uart_read_bytes(s_board->stm32_uart_port,
                                                data,
                                                to_read,
                                                pdMS_TO_TICKS(20));
                if (len <= 0) {
                    break;
                }

                for (int i = 0; i < len; ++i) {
                    process_rx_byte(data[i]);
                }
                remaining -= (size_t)len;
            }
            break;
        }

        case UART_FIFO_OVF:
            ESP_LOGW(TAG, "UART FIFO overflow");
            uart_flush_input(s_board->stm32_uart_port);
            xQueueReset(s_uart_event_queue);
            break;

        case UART_BUFFER_FULL:
            ESP_LOGW(TAG, "UART RX buffer full");
            uart_flush_input(s_board->stm32_uart_port);
            xQueueReset(s_uart_event_queue);
            break;

        case UART_BREAK:
            ESP_LOGW(TAG, "UART break detected");
            break;

        case UART_PARITY_ERR:
            ESP_LOGW(TAG, "UART parity error");
            break;

        case UART_FRAME_ERR:
            ESP_LOGW(TAG, "UART frame error");
            break;

        default:
            ESP_LOGD(TAG, "unhandled UART event type=%d", event.type);
            break;
        }
    }
}

static void tx_task(void *arg)
{
    (void)arg;

    MotorProtocol_Frame_t frame;
    uint8_t encoded[MOTOR_PROTOCOL_MAX_FRAME_LEN];
    size_t encoded_len = 0;

    while (true) {
        if (xQueueReceive(s_tx_queue, &frame, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        MotorProtocol_Result_t result = MotorProtocol_EncodeFrame(&frame,
                                                                   encoded,
                                                                   sizeof(encoded),
                                                                   &encoded_len);
        if (result != MOTOR_PROTOCOL_RESULT_OK) {
            ESP_LOGE(TAG, "failed to encode UART frame: result=%d", result);
            continue;
        }

        const int written = uart_write_bytes(s_board->stm32_uart_port,
                                             encoded,
                                             encoded_len);
        if (written != (int)encoded_len) {
            ESP_LOGW(TAG, "UART write short: wrote %d of %u bytes",
                     written,
                     (unsigned int)encoded_len);
        } else {
            (void)status_cache_note_tx();
        }
    }
}

esp_err_t stm32_uart_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    s_board = board_config_get();
    if (s_board == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    uart_config_t uart_config = {
        .baud_rate = s_board->stm32_uart_baudrate,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = s_board->stm32_uart_hw_flow_control ? UART_HW_FLOWCTRL_CTS_RTS : UART_HW_FLOWCTRL_DISABLE,
        .rx_flow_ctrl_thresh = 122,
        .source_clk = UART_SCLK_DEFAULT,
    };

    esp_err_t err = uart_param_config(s_board->stm32_uart_port, &uart_config);
    if (err != ESP_OK) {
        return err;
    }

    err = uart_set_pin(s_board->stm32_uart_port,
                       s_board->stm32_uart_tx_gpio,
                       s_board->stm32_uart_rx_gpio,
                       s_board->stm32_uart_rts_gpio,
                       s_board->stm32_uart_cts_gpio);
    if (err != ESP_OK) {
        return err;
    }

    err = uart_driver_install(s_board->stm32_uart_port,
                              s_board->stm32_uart_rx_buffer_size,
                              s_board->stm32_uart_tx_buffer_size,
                              STM32_UART_EVENT_QUEUE_LEN,
                              &s_uart_event_queue,
                              0);
    if (err != ESP_OK) {
        return err;
    }

    s_tx_queue = xQueueCreate(STM32_UART_TX_QUEUE_LEN, sizeof(MotorProtocol_Frame_t));
    if (s_tx_queue == NULL) {
        uart_driver_delete(s_board->stm32_uart_port);
        return ESP_ERR_NO_MEM;
    }

    MotorProtocol_DecoderInit(&s_decoder);
    s_initialized = true;
    ESP_LOGI(TAG, "STM32 UART initialized on port %d at %d baud",
             s_board->stm32_uart_port,
             s_board->stm32_uart_baudrate);
    return ESP_OK;
}

esp_err_t stm32_uart_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (s_started) {
        return ESP_OK;
    }

    BaseType_t task_ok = xTaskCreate(rx_task,
                                     "stm32_uart_rx",
                                     STM32_UART_RX_TASK_STACK_SIZE,
                                     NULL,
                                     STM32_UART_TASK_PRIORITY,
                                     &s_rx_task_handle);
    if (task_ok != pdPASS) {
        return ESP_ERR_NO_MEM;
    }

    task_ok = xTaskCreate(tx_task,
                          "stm32_uart_tx",
                          STM32_UART_TX_TASK_STACK_SIZE,
                          NULL,
                          STM32_UART_TASK_PRIORITY,
                          &s_tx_task_handle);
    if (task_ok != pdPASS) {
        vTaskDelete(s_rx_task_handle);
        s_rx_task_handle = NULL;
        return ESP_ERR_NO_MEM;
    }

    s_started = true;
    ESP_LOGI(TAG, "STM32 UART RX/TX tasks started");
    return ESP_OK;
}

esp_err_t stm32_uart_stop(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    if (s_rx_task_handle != NULL) {
        vTaskDelete(s_rx_task_handle);
        s_rx_task_handle = NULL;
    }

    if (s_tx_task_handle != NULL) {
        vTaskDelete(s_tx_task_handle);
        s_tx_task_handle = NULL;
    }

    s_started = false;
    return ESP_OK;
}

esp_err_t stm32_uart_send_frame(const MotorProtocol_Frame_t *frame, TickType_t ticks_to_wait)
{
    if (frame == NULL) {
        return ESP_ERR_INVALID_ARG;
    }
    if (s_tx_queue == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    if (xQueueSend(s_tx_queue, frame, ticks_to_wait) != pdTRUE) {
        return ESP_ERR_TIMEOUT;
    }

    return ESP_OK;
}

esp_err_t stm32_uart_send_keepalive(void)
{
    MotorProtocol_Frame_t frame = {
        .version = MOTOR_PROTOCOL_VERSION,
        .type = MOTOR_PROTOCOL_CMD_PING,
        .sequence = s_keepalive_sequence++,
        .length = 0,
    };

    return stm32_uart_send_frame(&frame, pdMS_TO_TICKS(20));
}

bool stm32_uart_is_started(void)
{
    return s_started;
}
