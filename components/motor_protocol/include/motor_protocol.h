#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define MOTOR_PROTOCOL_SOF0 0xA5
#define MOTOR_PROTOCOL_SOF1 0x5A
#define MOTOR_PROTOCOL_VERSION 0x01
#define MOTOR_PROTOCOL_MAX_PAYLOAD_LEN 64
#define MOTOR_PROTOCOL_HEADER_LEN 6
#define MOTOR_PROTOCOL_CRC_LEN 2
#define MOTOR_PROTOCOL_MAX_FRAME_LEN \
    (MOTOR_PROTOCOL_HEADER_LEN + MOTOR_PROTOCOL_MAX_PAYLOAD_LEN + MOTOR_PROTOCOL_CRC_LEN)
#define MOTOR_PROTOCOL_STATUS_PAYLOAD_VERSION 0x02
#define MOTOR_PROTOCOL_STATUS_PAYLOAD_V2_LEN 45
#define MOTOR_PROTOCOL_FAULT_ESTOP 0x00000001U
#define MOTOR_PROTOCOL_FAULT_STM32_OFFLINE 0x00000002U

typedef enum {
    MOTOR_PROTOCOL_RESULT_OK = 0,
    MOTOR_PROTOCOL_RESULT_IN_PROGRESS,
    MOTOR_PROTOCOL_RESULT_FRAME_READY,
    MOTOR_PROTOCOL_RESULT_ERR_NULL,
    MOTOR_PROTOCOL_RESULT_ERR_PAYLOAD_TOO_LONG,
    MOTOR_PROTOCOL_RESULT_ERR_BUFFER_TOO_SMALL,
    MOTOR_PROTOCOL_RESULT_ERR_CRC,
} MotorProtocol_Result_t;

typedef enum {
    MOTOR_PROTOCOL_CMD_PING = 0x01,
    MOTOR_PROTOCOL_CMD_PONG = 0x02,
    MOTOR_PROTOCOL_CMD_START = 0x03,
    MOTOR_PROTOCOL_CMD_STOP = 0x04,
    MOTOR_PROTOCOL_CMD_ESTOP = 0x05,
    MOTOR_PROTOCOL_CMD_CLEAR_FAULT = 0x06,
    MOTOR_PROTOCOL_CMD_SET_MODE = 0x07,
    MOTOR_PROTOCOL_CMD_SET_DUTY = 0x08,
    MOTOR_PROTOCOL_CMD_SET_TARGET_RPM = 0x09,
    MOTOR_PROTOCOL_CMD_SET_TARGET_POSITION = 0x0A,
    MOTOR_PROTOCOL_CMD_GET_STATUS = 0x0B,
    MOTOR_PROTOCOL_CMD_STATUS_REPORT = 0x0C,
    MOTOR_PROTOCOL_CMD_ACK = 0x0D,
    MOTOR_PROTOCOL_CMD_NACK = 0x0E,
    MOTOR_PROTOCOL_CMD_SET_FOC_VOLTAGE = 0x0F,
} MotorProtocol_CommandType_t;

typedef enum {
    MOTOR_PROTOCOL_NACK_REASON_FAULT_LATCHED = 1,
    MOTOR_PROTOCOL_NACK_REASON_STM32_OFFLINE = 2,
    MOTOR_PROTOCOL_NACK_REASON_UNSUPPORTED_COMMAND = 3,
    MOTOR_PROTOCOL_NACK_REASON_INVALID_PAYLOAD = 4,
    MOTOR_PROTOCOL_NACK_REASON_UART_QUEUE_FULL = 5,
} MotorProtocol_NackReason_t;

typedef struct {
    uint8_t version;
    uint8_t type;
    uint8_t sequence;
    uint8_t length;
    uint8_t payload[MOTOR_PROTOCOL_MAX_PAYLOAD_LEN];
} MotorProtocol_Frame_t;

typedef enum {
    MOTOR_PROTOCOL_DECODER_WAIT_SOF0 = 0,
    MOTOR_PROTOCOL_DECODER_WAIT_SOF1,
    MOTOR_PROTOCOL_DECODER_VERSION,
    MOTOR_PROTOCOL_DECODER_TYPE,
    MOTOR_PROTOCOL_DECODER_SEQUENCE,
    MOTOR_PROTOCOL_DECODER_LENGTH,
    MOTOR_PROTOCOL_DECODER_PAYLOAD,
    MOTOR_PROTOCOL_DECODER_CRC_LOW,
    MOTOR_PROTOCOL_DECODER_CRC_HIGH,
} MotorProtocol_DecoderState_t;

typedef struct {
    MotorProtocol_DecoderState_t state;
    MotorProtocol_Frame_t frame;
    uint8_t payload_index;
    uint16_t received_crc;
} MotorProtocol_Decoder_t;

MotorProtocol_Result_t MotorProtocol_EncodeFrame(const MotorProtocol_Frame_t *frame,
                                                  uint8_t *out_buffer,
                                                  size_t out_buffer_len,
                                                  size_t *out_frame_len);
void MotorProtocol_DecoderInit(MotorProtocol_Decoder_t *decoder);
MotorProtocol_Result_t MotorProtocol_DecodeByte(MotorProtocol_Decoder_t *decoder,
                                                 uint8_t byte,
                                                 MotorProtocol_Frame_t *out_frame);
uint16_t MotorProtocol_Crc16(const uint8_t *data, size_t len);

#ifdef __cplusplus
}
#endif
