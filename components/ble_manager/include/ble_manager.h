#pragma once

#include <stdbool.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t ble_manager_init(void);
esp_err_t ble_manager_start(void);
esp_err_t ble_manager_stop(void);
bool ble_manager_is_connected(void);

#ifdef __cplusplus
}
#endif
