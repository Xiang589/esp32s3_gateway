#include "app_storage.h"

#include <stdio.h>
#include <string.h>

#include "board_config.h"
#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "app_storage";
static const char *NAMESPACE = "gateway";
static const char *KEY_WIFI_SSID = "wifi_ssid";
static const char *KEY_WIFI_PASS = "wifi_pass";
static const char *KEY_DEVICE_NAME = "device_name";
static const char *KEY_UART_BAUD = "uart_baud";
static const char *KEY_MQTT_HOST = "mqtt_host";
static const char *KEY_MQTT_PORT = "mqtt_port";
static const char *KEY_MQTT_DEVICE = "mqtt_device";

static bool s_initialized;

static esp_err_t open_storage(nvs_open_mode_t mode, nvs_handle_t *handle)
{
    if (!s_initialized) {
        return ESP_ERR_INVALID_STATE;
    }

    return nvs_open(NAMESPACE, mode, handle);
}

esp_err_t app_storage_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS needs erase before initialization: %s", esp_err_to_name(err));
        err = nvs_flash_erase();
        if (err != ESP_OK) {
            return err;
        }
        err = nvs_flash_init();
    }

    if (err != ESP_OK) {
        return err;
    }

    s_initialized = true;
    ESP_LOGI(TAG, "NVS storage initialized");
    return ESP_OK;
}

esp_err_t app_storage_get_wifi_config(app_storage_wifi_config_t *config)
{
    if (config == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    memset(config, 0, sizeof(*config));

    const board_config_t *board = board_config_get();
    if (board != NULL && board->wifi_sta_ssid != NULL && board->wifi_sta_ssid[0] != '\0') {
        if (strlen(board->wifi_sta_ssid) > APP_STORAGE_WIFI_SSID_MAX_LEN ||
            strlen(board->wifi_sta_password) > APP_STORAGE_WIFI_PASSWORD_MAX_LEN) {
            return ESP_ERR_INVALID_SIZE;
        }
        snprintf(config->ssid, sizeof(config->ssid), "%s", board->wifi_sta_ssid);
        snprintf(config->password, sizeof(config->password), "%s", board->wifi_sta_password);
        config->configured = true;
    }

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READONLY, &handle);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    if (err != ESP_OK) {
        return err;
    }

    size_t ssid_len = sizeof(config->ssid);
    err = nvs_get_str(handle, KEY_WIFI_SSID, config->ssid, &ssid_len);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        nvs_close(handle);
        return ESP_OK;
    }
    if (err != ESP_OK) {
        nvs_close(handle);
        return err;
    }

    size_t pass_len = sizeof(config->password);
    err = nvs_get_str(handle, KEY_WIFI_PASS, config->password, &pass_len);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        config->password[0] = '\0';
        err = ESP_OK;
    }

    nvs_close(handle);
    if (err != ESP_OK) {
        return err;
    }

    config->configured = config->ssid[0] != '\0';
    return ESP_OK;
}

esp_err_t app_storage_set_wifi_config(const app_storage_wifi_config_t *config)
{
    if (config == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    if (strlen(config->ssid) > APP_STORAGE_WIFI_SSID_MAX_LEN ||
        strlen(config->password) > APP_STORAGE_WIFI_PASSWORD_MAX_LEN) {
        return ESP_ERR_INVALID_SIZE;
    }

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    if (!config->configured || config->ssid[0] == '\0') {
        (void)nvs_erase_key(handle, KEY_WIFI_SSID);
        (void)nvs_erase_key(handle, KEY_WIFI_PASS);
    } else {
        err = nvs_set_str(handle, KEY_WIFI_SSID, config->ssid);
        if (err == ESP_OK) {
            err = nvs_set_str(handle, KEY_WIFI_PASS, config->password);
        }
    }

    if (err == ESP_OK) {
        err = nvs_commit(handle);
    }

    nvs_close(handle);
    return err;
}

esp_err_t app_storage_get_uart_config(app_storage_uart_config_t *config)
{
    if (config == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    const board_config_t *board = board_config_get();
    config->port = board->stm32_uart_port;
    config->baudrate = board->stm32_uart_baudrate;
    config->tx_gpio = board->stm32_uart_tx_gpio;
    config->rx_gpio = board->stm32_uart_rx_gpio;
    config->rts_gpio = board->stm32_uart_rts_gpio;
    config->cts_gpio = board->stm32_uart_cts_gpio;
    config->hw_flow_control = board->stm32_uart_hw_flow_control;
    config->rx_buffer_size = board->stm32_uart_rx_buffer_size;
    config->tx_buffer_size = board->stm32_uart_tx_buffer_size;

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READONLY, &handle);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    if (err != ESP_OK) {
        return err;
    }

    int32_t baudrate = 0;
    err = nvs_get_i32(handle, KEY_UART_BAUD, &baudrate);
    nvs_close(handle);

    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    if (err != ESP_OK) {
        return err;
    }

    if (baudrate > 0) {
        config->baudrate = (int)baudrate;
    }

    return ESP_OK;
}

esp_err_t app_storage_set_uart_config(const app_storage_uart_config_t *config)
{
    if (config == NULL || config->baudrate <= 0) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_i32(handle, KEY_UART_BAUD, (int32_t)config->baudrate);
    if (err == ESP_OK) {
        err = nvs_commit(handle);
    }

    nvs_close(handle);
    return err;
}

esp_err_t app_storage_get_mqtt_config(app_storage_mqtt_config_t *config)
{
    if (config == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    const board_config_t *board = board_config_get();
    memset(config, 0, sizeof(*config));
    if (strlen(board->mqtt_broker_host) > APP_STORAGE_MQTT_HOST_MAX_LEN ||
        strlen(board->mqtt_device_id) > APP_STORAGE_MQTT_DEVICE_ID_MAX_LEN) {
        return ESP_ERR_INVALID_SIZE;
    }
    snprintf(config->broker_host, sizeof(config->broker_host), "%s", board->mqtt_broker_host);
    snprintf(config->device_id, sizeof(config->device_id), "%s", board->mqtt_device_id);
    config->broker_port = board->mqtt_broker_port;

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READONLY, &handle);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    if (err != ESP_OK) {
        return err;
    }

    size_t host_len = sizeof(config->broker_host);
    err = nvs_get_str(handle, KEY_MQTT_HOST, config->broker_host, &host_len);
    if (err == ESP_OK) {
        config->configured = true;
    } else if (err != ESP_ERR_NVS_NOT_FOUND) {
        nvs_close(handle);
        return err;
    }

    int32_t port = 0;
    err = nvs_get_i32(handle, KEY_MQTT_PORT, &port);
    if (err == ESP_OK && port > 0 && port <= 65535) {
        config->broker_port = (uint16_t)port;
        config->configured = true;
    } else if (err != ESP_ERR_NVS_NOT_FOUND) {
        nvs_close(handle);
        return err;
    }

    size_t device_len = sizeof(config->device_id);
    err = nvs_get_str(handle, KEY_MQTT_DEVICE, config->device_id, &device_len);
    if (err == ESP_OK) {
        config->configured = true;
    } else if (err != ESP_ERR_NVS_NOT_FOUND) {
        nvs_close(handle);
        return err;
    }

    nvs_close(handle);
    return ESP_OK;
}

esp_err_t app_storage_set_mqtt_config(const app_storage_mqtt_config_t *config)
{
    if (config == NULL || config->broker_port == 0 ||
        strlen(config->broker_host) > APP_STORAGE_MQTT_HOST_MAX_LEN ||
        strlen(config->device_id) > APP_STORAGE_MQTT_DEVICE_ID_MAX_LEN) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    if (!config->configured) {
        (void)nvs_erase_key(handle, KEY_MQTT_HOST);
        (void)nvs_erase_key(handle, KEY_MQTT_PORT);
        (void)nvs_erase_key(handle, KEY_MQTT_DEVICE);
    } else {
        err = nvs_set_str(handle, KEY_MQTT_HOST, config->broker_host);
        if (err == ESP_OK) {
            err = nvs_set_i32(handle, KEY_MQTT_PORT, (int32_t)config->broker_port);
        }
        if (err == ESP_OK) {
            err = nvs_set_str(handle, KEY_MQTT_DEVICE, config->device_id);
        }
    }

    if (err == ESP_OK) {
        err = nvs_commit(handle);
    }

    nvs_close(handle);
    return err;
}

esp_err_t app_storage_get_device_name(char *buffer, size_t buffer_len)
{
    if (buffer == NULL || buffer_len == 0U) {
        return ESP_ERR_INVALID_ARG;
    }

    const board_config_t *board = board_config_get();
    snprintf(buffer, buffer_len, "%s", board->device_name);

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READONLY, &handle);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    if (err != ESP_OK) {
        return err;
    }

    size_t name_len = buffer_len;
    err = nvs_get_str(handle, KEY_DEVICE_NAME, buffer, &name_len);
    nvs_close(handle);

    if (err == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }

    return err;
}

esp_err_t app_storage_set_device_name(const char *device_name)
{
    if (device_name == NULL || device_name[0] == '\0' ||
        strlen(device_name) > APP_STORAGE_DEVICE_NAME_MAX_LEN) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t handle;
    esp_err_t err = open_storage(NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_str(handle, KEY_DEVICE_NAME, device_name);
    if (err == ESP_OK) {
        err = nvs_commit(handle);
    }

    nvs_close(handle);
    return err;
}
