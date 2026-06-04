#pragma once

#include <stdbool.h>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "motor_protocol.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t stm32_uart_init(void);
esp_err_t stm32_uart_start(void);
esp_err_t stm32_uart_stop(void);
esp_err_t stm32_uart_send_frame(const MotorProtocol_Frame_t *frame, TickType_t ticks_to_wait);
esp_err_t stm32_uart_send_keepalive(void);
bool stm32_uart_is_started(void);

#ifdef __cplusplus
}
#endif
