#include "tcp_server.h"

#include <errno.h>
#include <string.h>
#include <unistd.h>

#include "board_config.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gateway_core.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"
#include "motor_protocol.h"
#include "status_cache.h"
#include "stm32_uart.h"
#include "wifi_manager.h"

static const char *TAG = "tcp_server";

#define TCP_SERVER_TASK_STACK_SIZE 4096
#define TCP_SERVER_TASK_PRIORITY 6
#define TCP_SERVER_RX_BUFFER_SIZE 256

static TaskHandle_t s_server_task_handle;
static portMUX_TYPE s_state_lock = portMUX_INITIALIZER_UNLOCKED;
static int s_listen_fd = -1;
static int s_client_fd = -1;
static uint32_t s_protocol_error_count;
static bool s_initialized;
static bool s_started;
static uint16_t s_port;

static void set_listen_fd(int fd)
{
    portENTER_CRITICAL(&s_state_lock);
    s_listen_fd = fd;
    portEXIT_CRITICAL(&s_state_lock);
}

static int get_listen_fd(void)
{
    portENTER_CRITICAL(&s_state_lock);
    int fd = s_listen_fd;
    portEXIT_CRITICAL(&s_state_lock);
    return fd;
}

static void set_client_fd(int fd)
{
    portENTER_CRITICAL(&s_state_lock);
    s_client_fd = fd;
    portEXIT_CRITICAL(&s_state_lock);

    if (fd >= 0) {
        (void)gateway_core_set_event_bits(GATEWAY_EVENT_PC_CLIENT_CONNECTED);
    } else {
        (void)gateway_core_clear_event_bits(GATEWAY_EVENT_PC_CLIENT_CONNECTED);
    }
}

static void note_protocol_error(void)
{
    portENTER_CRITICAL(&s_state_lock);
    ++s_protocol_error_count;
    portEXIT_CRITICAL(&s_state_lock);
}

bool tcp_server_is_client_connected(void)
{
    portENTER_CRITICAL(&s_state_lock);
    bool connected = s_client_fd >= 0;
    portEXIT_CRITICAL(&s_state_lock);
    return connected;
}

uint32_t tcp_server_get_protocol_error_count(void)
{
    portENTER_CRITICAL(&s_state_lock);
    uint32_t count = s_protocol_error_count;
    portEXIT_CRITICAL(&s_state_lock);
    return count;
}

static esp_err_t send_all(int fd, const uint8_t *data, size_t len)
{
    size_t sent = 0;
    while (sent < len) {
        int written = send(fd, data + sent, len - sent, 0);
        if (written <= 0) {
            return ESP_FAIL;
        }
        sent += (size_t)written;
    }
    return ESP_OK;
}

static esp_err_t send_protocol_frame(int fd,
                                     MotorProtocol_CommandType_t type,
                                     uint8_t sequence,
                                     const uint8_t *payload,
                                     uint8_t payload_len)
{
    MotorProtocol_Frame_t response = {
        .version = MOTOR_PROTOCOL_VERSION,
        .type = type,
        .sequence = sequence,
        .length = payload_len,
    };
    if (payload_len > 0U && payload != NULL) {
        memcpy(response.payload, payload, payload_len);
    }

    uint8_t encoded[MOTOR_PROTOCOL_MAX_FRAME_LEN];
    size_t encoded_len = 0;
    MotorProtocol_Result_t result = MotorProtocol_EncodeFrame(&response,
                                                               encoded,
                                                               sizeof(encoded),
                                                               &encoded_len);
    if (result != MOTOR_PROTOCOL_RESULT_OK) {
        ESP_LOGE(TAG, "failed to encode response type=0x%02x result=%d", type, result);
        return ESP_FAIL;
    }

    return send_all(fd, encoded, encoded_len);
}

static esp_err_t send_ack(int fd, const MotorProtocol_Frame_t *request)
{
    uint8_t payload[] = {request->type};
    return send_protocol_frame(fd,
                               MOTOR_PROTOCOL_CMD_ACK,
                               request->sequence,
                               payload,
                               sizeof(payload));
}

static esp_err_t send_nack(int fd,
                           const MotorProtocol_Frame_t *request,
                           MotorProtocol_NackReason_t reason)
{
    uint8_t payload[] = {request->type, reason};
    return send_protocol_frame(fd,
                               MOTOR_PROTOCOL_CMD_NACK,
                               request->sequence,
                               payload,
                               sizeof(payload));
}

static void write_u16(uint8_t *payload, size_t *offset, uint16_t value)
{
    payload[(*offset)++] = (uint8_t)(value & 0xFFU);
    payload[(*offset)++] = (uint8_t)(value >> 8);
}

static void write_i16(uint8_t *payload, size_t *offset, int16_t value)
{
    write_u16(payload, offset, (uint16_t)value);
}

static void write_u32(uint8_t *payload, size_t *offset, uint32_t value)
{
    payload[(*offset)++] = (uint8_t)(value & 0xFFU);
    payload[(*offset)++] = (uint8_t)((value >> 8) & 0xFFU);
    payload[(*offset)++] = (uint8_t)((value >> 16) & 0xFFU);
    payload[(*offset)++] = (uint8_t)((value >> 24) & 0xFFU);
}

static void write_i32(uint8_t *payload, size_t *offset, int32_t value)
{
    write_u32(payload, offset, (uint32_t)value);
}

static uint8_t bool_to_u8(bool value)
{
    return value ? 1U : 0U;
}

static uint8_t build_status_payload(uint8_t *payload, size_t payload_len)
{
    if (payload == NULL || payload_len < MOTOR_PROTOCOL_STATUS_PAYLOAD_V2_LEN) {
        return 0;
    }

    status_cache_snapshot_t snapshot = {0};
    (void)status_cache_get(&snapshot);

    bool stm32_alive = snapshot.link_alive;
    uint32_t fault_flags = snapshot.fault_flags;
    if (!stm32_alive) {
        fault_flags |= MOTOR_PROTOCOL_FAULT_STM32_OFFLINE;
    }

    size_t offset = 0;
    payload[offset++] = MOTOR_PROTOCOL_STATUS_PAYLOAD_VERSION;
    payload[offset++] = bool_to_u8(wifi_manager_is_connected() || tcp_server_is_client_connected());
    payload[offset++] = bool_to_u8(wifi_manager_is_connected());
    payload[offset++] = bool_to_u8(tcp_server_is_client_connected());
    payload[offset++] = bool_to_u8(stm32_alive);
    payload[offset++] = snapshot.motor_mode;
    payload[offset++] = snapshot.motor_state;
    write_u32(payload, &offset, fault_flags);
    write_i32(payload, &offset, snapshot.target_rpm);
    write_i32(payload, &offset, snapshot.current_rpm);
    write_i32(payload, &offset, snapshot.target_position);
    write_i32(payload, &offset, snapshot.current_position);
    write_u16(payload, &offset, snapshot.angle_raw);
    write_u16(payload, &offset, snapshot.bus_voltage_mv);
    write_i16(payload, &offset, snapshot.temperature_cdeg);
    write_u32(payload, &offset, tcp_server_get_protocol_error_count());
    write_u32(payload, &offset, (uint32_t)snapshot.last_rx_tick);
    write_u32(payload, &offset, (uint32_t)snapshot.last_tx_tick);

    return (uint8_t)offset;
}

static bool command_is_motion_related(uint8_t type)
{
    switch (type) {
    case MOTOR_PROTOCOL_CMD_START:
    case MOTOR_PROTOCOL_CMD_SET_MODE:
    case MOTOR_PROTOCOL_CMD_SET_DUTY:
    case MOTOR_PROTOCOL_CMD_SET_TARGET_RPM:
    case MOTOR_PROTOCOL_CMD_SET_TARGET_POSITION:
    case MOTOR_PROTOCOL_CMD_SET_FOC_VOLTAGE:
        return true;
    default:
        return false;
    }
}

static bool payload_is_valid(const MotorProtocol_Frame_t *frame)
{
    switch (frame->type) {
    case MOTOR_PROTOCOL_CMD_SET_MODE:
        return frame->length >= 1U;
    case MOTOR_PROTOCOL_CMD_SET_DUTY:
    case MOTOR_PROTOCOL_CMD_SET_FOC_VOLTAGE:
        return frame->length >= 2U;
    case MOTOR_PROTOCOL_CMD_SET_TARGET_RPM:
    case MOTOR_PROTOCOL_CMD_SET_TARGET_POSITION:
        return frame->length >= 4U;
    default:
        return true;
    }
}

static bool stm32_link_is_alive(void)
{
    status_cache_snapshot_t snapshot = {0};
    if (status_cache_get(&snapshot) != ESP_OK) {
        return false;
    }
    return snapshot.link_alive;
}

static void set_cached_fault(uint32_t set_mask, uint32_t clear_mask)
{
    status_cache_snapshot_t snapshot = {0};
    if (status_cache_get(&snapshot) != ESP_OK) {
        return;
    }

    snapshot.fault_flags |= set_mask;
    snapshot.fault_flags &= ~clear_mask;
    (void)status_cache_update(&snapshot);
}

static void handle_frame(int fd, const MotorProtocol_Frame_t *frame)
{
    ESP_LOGI(TAG, "RX PC frame type=0x%02x seq=%u len=%u",
             frame->type,
             frame->sequence,
             frame->length);

    if (!payload_is_valid(frame)) {
        note_protocol_error();
        (void)send_nack(fd, frame, MOTOR_PROTOCOL_NACK_REASON_INVALID_PAYLOAD);
        return;
    }

    switch (frame->type) {
    case MOTOR_PROTOCOL_CMD_PING:
        (void)send_protocol_frame(fd,
                                  MOTOR_PROTOCOL_CMD_PONG,
                                  frame->sequence,
                                  NULL,
                                  0);
        return;

    case MOTOR_PROTOCOL_CMD_GET_STATUS: {
        uint8_t payload[MOTOR_PROTOCOL_MAX_PAYLOAD_LEN];
        uint8_t payload_len = build_status_payload(payload, sizeof(payload));
        (void)send_protocol_frame(fd,
                                  MOTOR_PROTOCOL_CMD_STATUS_REPORT,
                                  frame->sequence,
                                  payload,
                                  payload_len);
        return;
    }

    case MOTOR_PROTOCOL_CMD_STOP:
        if (!stm32_link_is_alive()) {
            ESP_LOGW(TAG, "STOP accepted by gateway while STM32 is offline");
            (void)send_ack(fd, frame);
            return;
        }
        break;

    case MOTOR_PROTOCOL_CMD_ESTOP:
        set_cached_fault(MOTOR_PROTOCOL_FAULT_ESTOP, 0);
        if (!stm32_link_is_alive()) {
            ESP_LOGW(TAG, "ESTOP accepted by gateway while STM32 is offline");
            (void)gateway_core_set_event_bits(GATEWAY_EVENT_FAULT);
            (void)send_ack(fd, frame);
            return;
        }
        break;

    case MOTOR_PROTOCOL_CMD_CLEAR_FAULT:
        set_cached_fault(0, MOTOR_PROTOCOL_FAULT_ESTOP);
        (void)gateway_core_clear_event_bits(GATEWAY_EVENT_FAULT);
        (void)send_ack(fd, frame);
        return;

    default:
        break;
    }

    if (command_is_motion_related(frame->type) && !stm32_link_is_alive()) {
        ESP_LOGW(TAG, "motion command 0x%02x rejected: STM32 offline", frame->type);
        (void)send_nack(fd, frame, MOTOR_PROTOCOL_NACK_REASON_STM32_OFFLINE);
        return;
    }

    if (command_is_motion_related(frame->type) || frame->type == MOTOR_PROTOCOL_CMD_STOP ||
        frame->type == MOTOR_PROTOCOL_CMD_ESTOP) {
        esp_err_t err = stm32_uart_send_frame(frame, pdMS_TO_TICKS(50));
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "failed to queue UART frame: %s", esp_err_to_name(err));
            (void)send_nack(fd, frame, MOTOR_PROTOCOL_NACK_REASON_UART_QUEUE_FULL);
            return;
        }

        ESP_LOGI(TAG, "queued frame 0x%02x to STM32 UART; STM32 ACK forwarding is a later phase",
                 frame->type);
        (void)send_ack(fd, frame);
        return;
    }

    (void)send_nack(fd, frame, MOTOR_PROTOCOL_NACK_REASON_UNSUPPORTED_COMMAND);
}

static void handle_client(int fd)
{
    MotorProtocol_Decoder_t decoder;
    MotorProtocol_DecoderInit(&decoder);

    uint8_t rx_buffer[TCP_SERVER_RX_BUFFER_SIZE];
    while (s_started) {
        int len = recv(fd, rx_buffer, sizeof(rx_buffer), 0);
        if (len == 0) {
            ESP_LOGI(TAG, "TCP client disconnected");
            break;
        }
        if (len < 0) {
            ESP_LOGW(TAG, "TCP recv error errno=%d", errno);
            break;
        }

        for (int i = 0; i < len; ++i) {
            MotorProtocol_Frame_t frame;
            MotorProtocol_Result_t result = MotorProtocol_DecodeByte(&decoder,
                                                                      rx_buffer[i],
                                                                      &frame);
            if (result == MOTOR_PROTOCOL_RESULT_FRAME_READY) {
                handle_frame(fd, &frame);
            } else if (result == MOTOR_PROTOCOL_RESULT_ERR_CRC ||
                       result == MOTOR_PROTOCOL_RESULT_ERR_PAYLOAD_TOO_LONG) {
                note_protocol_error();
                ESP_LOGW(TAG, "discarded invalid PC frame result=%d", result);
            }
        }
    }
}

static void close_fd(int fd)
{
    if (fd >= 0) {
        shutdown(fd, SHUT_RDWR);
        close(fd);
    }
}

static void server_task(void *arg)
{
    (void)arg;

    while (s_started) {
        int listen_fd = socket(AF_INET, SOCK_STREAM, IPPROTO_IP);
        if (listen_fd < 0) {
            ESP_LOGE(TAG, "socket create failed errno=%d", errno);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }
        set_listen_fd(listen_fd);

        int opt = 1;
        (void)setsockopt(listen_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

        struct sockaddr_in listen_addr = {
            .sin_family = AF_INET,
            .sin_port = htons(s_port),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };

        if (bind(listen_fd, (struct sockaddr *)&listen_addr, sizeof(listen_addr)) != 0) {
            ESP_LOGE(TAG, "bind port %u failed errno=%d", (unsigned int)s_port, errno);
            close_fd(listen_fd);
            set_listen_fd(-1);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }

        if (listen(listen_fd, 1) != 0) {
            ESP_LOGE(TAG, "listen failed errno=%d", errno);
            close_fd(listen_fd);
            set_listen_fd(-1);
            vTaskDelay(pdMS_TO_TICKS(1000));
            continue;
        }

        ESP_LOGI(TAG, "TCP server listening on port %u", (unsigned int)s_port);
        while (s_started) {
            struct sockaddr_storage source_addr;
            socklen_t addr_len = sizeof(source_addr);
            int client_fd = accept(listen_fd, (struct sockaddr *)&source_addr, &addr_len);
            if (client_fd < 0) {
                if (s_started) {
                    ESP_LOGW(TAG, "accept failed errno=%d", errno);
                }
                break;
            }

            set_client_fd(client_fd);
            ESP_LOGI(TAG, "TCP client connected");
            handle_client(client_fd);
            close_fd(client_fd);
            set_client_fd(-1);
        }

        close_fd(listen_fd);
        set_listen_fd(-1);
    }

    s_server_task_handle = NULL;
    vTaskDelete(NULL);
}

esp_err_t tcp_server_init(void)
{
    if (s_initialized) {
        return ESP_OK;
    }

    const board_config_t *board = board_config_get();
    if (board == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    s_port = board->tcp_port;
    s_initialized = true;
    ESP_LOGI(TAG, "TCP server initialized for port %u", (unsigned int)s_port);
    return ESP_OK;
}

esp_err_t tcp_server_start(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }
    if (s_started) {
        return ESP_OK;
    }

    s_started = true;
    BaseType_t task_ok = xTaskCreate(server_task,
                                     "tcp_server",
                                     TCP_SERVER_TASK_STACK_SIZE,
                                     NULL,
                                     TCP_SERVER_TASK_PRIORITY,
                                     &s_server_task_handle);
    if (task_ok != pdPASS) {
        s_started = false;
        return ESP_ERR_NO_MEM;
    }

    return ESP_OK;
}

esp_err_t tcp_server_stop(void)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    s_started = false;
    close_fd(get_listen_fd());
    close_fd(s_client_fd);
    set_client_fd(-1);
    set_listen_fd(-1);
    return ESP_OK;
}
