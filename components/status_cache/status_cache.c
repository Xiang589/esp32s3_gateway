#include "status_cache.h"

#include <string.h>

#include "freertos/semphr.h"

static SemaphoreHandle_t s_mutex;
static status_cache_snapshot_t s_snapshot;

static esp_err_t lock_cache(void)
{
    if (s_mutex == NULL) {
        return ESP_ERR_INVALID_STATE;
    }

    if (xSemaphoreTake(s_mutex, portMAX_DELAY) != pdTRUE) {
        return ESP_FAIL;
    }

    return ESP_OK;
}

static void unlock_cache(void)
{
    (void)xSemaphoreGive(s_mutex);
}

esp_err_t status_cache_init(void)
{
    if (s_mutex == NULL) {
        s_mutex = xSemaphoreCreateMutex();
        if (s_mutex == NULL) {
            return ESP_ERR_NO_MEM;
        }
    }

    return status_cache_reset();
}

esp_err_t status_cache_reset(void)
{
    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    memset(&s_snapshot, 0, sizeof(s_snapshot));
    unlock_cache();
    return ESP_OK;
}

esp_err_t status_cache_get(status_cache_snapshot_t *out_snapshot)
{
    if (out_snapshot == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    *out_snapshot = s_snapshot;
    unlock_cache();
    return ESP_OK;
}

esp_err_t status_cache_update(const status_cache_snapshot_t *snapshot)
{
    if (snapshot == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    s_snapshot = *snapshot;
    unlock_cache();
    return ESP_OK;
}

esp_err_t status_cache_set_link_alive(bool link_alive)
{
    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    s_snapshot.link_alive = link_alive;
    unlock_cache();
    return ESP_OK;
}

esp_err_t status_cache_note_rx(void)
{
    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    s_snapshot.link_alive = true;
    s_snapshot.last_rx_tick = xTaskGetTickCount();
    unlock_cache();
    return ESP_OK;
}

esp_err_t status_cache_note_tx(void)
{
    esp_err_t err = lock_cache();
    if (err != ESP_OK) {
        return err;
    }

    s_snapshot.last_tx_tick = xTaskGetTickCount();
    unlock_cache();
    return ESP_OK;
}
