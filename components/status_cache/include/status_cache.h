#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    bool link_alive;
    TickType_t last_rx_tick;
    TickType_t last_tx_tick;
    uint8_t motor_mode;
    uint8_t motor_state;
    uint32_t fault_flags;
    int32_t target_rpm;
    int32_t current_rpm;
    int32_t target_position;
    int32_t current_position;
    uint16_t angle_raw;
    uint16_t bus_voltage_mv;
    int16_t temperature_cdeg;
} status_cache_snapshot_t;

esp_err_t status_cache_init(void);
esp_err_t status_cache_reset(void);
esp_err_t status_cache_get(status_cache_snapshot_t *out_snapshot);
esp_err_t status_cache_update(const status_cache_snapshot_t *snapshot);
esp_err_t status_cache_set_link_alive(bool link_alive);
esp_err_t status_cache_note_rx(void);
esp_err_t status_cache_note_tx(void);

#ifdef __cplusplus
}
#endif
