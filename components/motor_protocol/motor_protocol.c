#include "motor_protocol.h"

#include <string.h>

uint16_t MotorProtocol_Crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFF;

    if (data == NULL && len > 0) {
        return 0;
    }

    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; ++bit) {
            if ((crc & 0x8000U) != 0U) {
                crc = (uint16_t)((crc << 1) ^ 0x1021U);
            } else {
                crc <<= 1;
            }
        }
    }

    return crc;
}

MotorProtocol_Result_t MotorProtocol_EncodeFrame(const MotorProtocol_Frame_t *frame,
                                                  uint8_t *out_buffer,
                                                  size_t out_buffer_len,
                                                  size_t *out_frame_len)
{
    if (frame == NULL || out_buffer == NULL || out_frame_len == NULL) {
        return MOTOR_PROTOCOL_RESULT_ERR_NULL;
    }

    if (frame->length > MOTOR_PROTOCOL_MAX_PAYLOAD_LEN) {
        return MOTOR_PROTOCOL_RESULT_ERR_PAYLOAD_TOO_LONG;
    }

    const size_t encoded_len = MOTOR_PROTOCOL_HEADER_LEN + frame->length + MOTOR_PROTOCOL_CRC_LEN;
    if (out_buffer_len < encoded_len) {
        return MOTOR_PROTOCOL_RESULT_ERR_BUFFER_TOO_SMALL;
    }

    const uint8_t version = frame->version == 0U ? MOTOR_PROTOCOL_VERSION : frame->version;

    out_buffer[0] = MOTOR_PROTOCOL_SOF0;
    out_buffer[1] = MOTOR_PROTOCOL_SOF1;
    out_buffer[2] = version;
    out_buffer[3] = frame->type;
    out_buffer[4] = frame->sequence;
    out_buffer[5] = frame->length;

    if (frame->length > 0U) {
        memcpy(&out_buffer[MOTOR_PROTOCOL_HEADER_LEN], frame->payload, frame->length);
    }

    const uint16_t crc = MotorProtocol_Crc16(&out_buffer[2], 4U + frame->length);
    out_buffer[MOTOR_PROTOCOL_HEADER_LEN + frame->length] = (uint8_t)(crc & 0xFFU);
    out_buffer[MOTOR_PROTOCOL_HEADER_LEN + frame->length + 1U] = (uint8_t)(crc >> 8);
    *out_frame_len = encoded_len;

    return MOTOR_PROTOCOL_RESULT_OK;
}

static void decoder_reset(MotorProtocol_Decoder_t *decoder)
{
    decoder->state = MOTOR_PROTOCOL_DECODER_WAIT_SOF0;
    decoder->payload_index = 0;
    decoder->received_crc = 0;
    memset(&decoder->frame, 0, sizeof(decoder->frame));
}

void MotorProtocol_DecoderInit(MotorProtocol_Decoder_t *decoder)
{
    if (decoder != NULL) {
        decoder_reset(decoder);
    }
}

static uint16_t frame_crc(const MotorProtocol_Frame_t *frame)
{
    uint8_t crc_input[4U + MOTOR_PROTOCOL_MAX_PAYLOAD_LEN];

    crc_input[0] = frame->version;
    crc_input[1] = frame->type;
    crc_input[2] = frame->sequence;
    crc_input[3] = frame->length;

    if (frame->length > 0U) {
        memcpy(&crc_input[4], frame->payload, frame->length);
    }

    return MotorProtocol_Crc16(crc_input, 4U + frame->length);
}

MotorProtocol_Result_t MotorProtocol_DecodeByte(MotorProtocol_Decoder_t *decoder,
                                                 uint8_t byte,
                                                 MotorProtocol_Frame_t *out_frame)
{
    if (decoder == NULL || out_frame == NULL) {
        return MOTOR_PROTOCOL_RESULT_ERR_NULL;
    }

    switch (decoder->state) {
    case MOTOR_PROTOCOL_DECODER_WAIT_SOF0:
        if (byte == MOTOR_PROTOCOL_SOF0) {
            decoder->state = MOTOR_PROTOCOL_DECODER_WAIT_SOF1;
        }
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_WAIT_SOF1:
        if (byte == MOTOR_PROTOCOL_SOF1) {
            decoder->state = MOTOR_PROTOCOL_DECODER_VERSION;
        } else if (byte != MOTOR_PROTOCOL_SOF0) {
            decoder_reset(decoder);
        }
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_VERSION:
        decoder->frame.version = byte;
        decoder->state = MOTOR_PROTOCOL_DECODER_TYPE;
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_TYPE:
        decoder->frame.type = byte;
        decoder->state = MOTOR_PROTOCOL_DECODER_SEQUENCE;
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_SEQUENCE:
        decoder->frame.sequence = byte;
        decoder->state = MOTOR_PROTOCOL_DECODER_LENGTH;
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_LENGTH:
        if (byte > MOTOR_PROTOCOL_MAX_PAYLOAD_LEN) {
            decoder_reset(decoder);
            if (byte == MOTOR_PROTOCOL_SOF0) {
                decoder->state = MOTOR_PROTOCOL_DECODER_WAIT_SOF1;
            }
            return MOTOR_PROTOCOL_RESULT_ERR_PAYLOAD_TOO_LONG;
        }

        decoder->frame.length = byte;
        decoder->payload_index = 0;
        decoder->state = byte == 0U ? MOTOR_PROTOCOL_DECODER_CRC_LOW : MOTOR_PROTOCOL_DECODER_PAYLOAD;
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_PAYLOAD:
        decoder->frame.payload[decoder->payload_index++] = byte;
        if (decoder->payload_index >= decoder->frame.length) {
            decoder->state = MOTOR_PROTOCOL_DECODER_CRC_LOW;
        }
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_CRC_LOW:
        decoder->received_crc = byte;
        decoder->state = MOTOR_PROTOCOL_DECODER_CRC_HIGH;
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;

    case MOTOR_PROTOCOL_DECODER_CRC_HIGH:
        decoder->received_crc |= (uint16_t)byte << 8;
        if (decoder->received_crc != frame_crc(&decoder->frame)) {
            decoder_reset(decoder);
            return MOTOR_PROTOCOL_RESULT_ERR_CRC;
        }

        *out_frame = decoder->frame;
        decoder_reset(decoder);
        return MOTOR_PROTOCOL_RESULT_FRAME_READY;

    default:
        decoder_reset(decoder);
        return MOTOR_PROTOCOL_RESULT_IN_PROGRESS;
    }
}
