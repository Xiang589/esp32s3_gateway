#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

esp_err_t tcp_server_init(void);
esp_err_t tcp_server_start(void);
esp_err_t tcp_server_stop(void);
bool tcp_server_is_client_connected(void);
uint32_t tcp_server_get_protocol_error_count(void);

#ifdef __cplusplus
}
#endif
