/* ESP-IDF v5.4.4; ESP32 / ESP32-S3. Never log network credentials. */
#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_event.h"
#include "esp_wifi.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include "ping/ping_sock.h"
#include "lwip/ip_addr.h"
#if !CONFIG_IDF_TARGET_ESP32 && !CONFIG_IDF_TARGET_ESP32S3
#error "This firmware is validated for API compatibility only on ESP32 and ESP32-S3"
#endif

typedef struct {
    uint32_t seq;
    int64_t timestamp_us;
    int8_t rssi;
    uint8_t channel;
    bool first_word_invalid;
    int8_t iq[128];
} frame_t;
static QueueHandle_t frames;
static uint8_t authorized_bssid[6];
static bool associated;
static uint32_t sequence;
static esp_ping_handle_t ping_session;

/* Wi-Fi task: copy quickly to bounded queue, never printf or allocate here. */
static void csi_rx(void *ctx, wifi_csi_info_t *info) {
    (void)ctx;
    if (!associated || !info || !info->buf || info->len != 128 ||
        info->rx_ctrl.sig_mode != 0 || info->rx_ctrl.cwb != 0 ||
        info->rx_ctrl.secondary_channel != 0 ||
        memcmp(info->mac, authorized_bssid, 6) != 0) return;
    frame_t frame = {
        .seq = sequence++, .timestamp_us = esp_timer_get_time(),
        .rssi = info->rx_ctrl.rssi, .channel = info->rx_ctrl.channel,
        .first_word_invalid = info->first_word_invalid,
    };
    memcpy(frame.iq, info->buf, sizeof(frame.iq));
    /* Sequence gaps expose queue overflow in backend health statistics. */
    xQueueSend(frames, &frame, 0);
}
static void serial_writer(void *arg) {
    (void)arg;
    frame_t f;
    char line[1400];
    while (true) {
        if (xQueueReceive(frames, &f, portMAX_DELAY) != pdTRUE) continue;
        int n = snprintf(line, sizeof(line),
            "{\"type\":\"csi\",\"version\":1,\"layout\":\"lltf-64\","
            "\"seq\":%" PRIu32 ",\"timestamp_us\":%" PRId64 ",\"rssi\":%d,"
            "\"sig_mode\":0,\"cwb\":0,\"secondary_channel\":0,\"channel\":%u,"
            "\"first_word_invalid\":%s,\"iq\":[",
            f.seq, f.timestamp_us, f.rssi, f.channel,
            f.first_word_invalid ? "true" : "false");
        for (int i=0; i<128; i++) n += snprintf(line+n, sizeof(line)-n, "%s%d", i ? "," : "", f.iq[i]);
        snprintf(line+n, sizeof(line)-n, "]}\n");
        fputs(line, stdout);
        fflush(stdout);
    }
}
static void on_event(void *arg, esp_event_base_t base, int32_t id, void *data) {
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) ESP_ERROR_CHECK(esp_wifi_connect());
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_CONNECTED) {
        wifi_event_sta_connected_t *event = data;
        memcpy(authorized_bssid, event->bssid, 6);
        associated = true;
    }
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        associated = false;
        if (ping_session) esp_ping_stop(ping_session);
        esp_wifi_connect();
    }
    if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        if (ping_session) {
            esp_ping_stop(ping_session);
            esp_ping_delete_session(ping_session);
            ping_session = NULL;
        }
        ip_event_got_ip_t *event = data;
        esp_ping_config_t config = ESP_PING_DEFAULT_CONFIG();
        config.target_addr.type = IPADDR_TYPE_V4;
        config.target_addr.u_addr.ip4.addr = event->ip_info.gw.addr;
        config.count = ESP_PING_COUNT_INFINITE;
        config.interval_ms = 50;
        config.timeout_ms = 100;
        config.data_size = 32;
        esp_ping_callbacks_t callbacks = {0};
        ESP_ERROR_CHECK(esp_ping_new_session(&config, &callbacks, &ping_session));
        ESP_ERROR_CHECK(esp_ping_start(ping_session));
    }
}
void app_main(void) {
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    frames = xQueueCreate(32, sizeof(frame_t));
    configASSERT(frames);
    configASSERT(xTaskCreate(serial_writer, "csi_serial", 4096, NULL, 4, NULL) == pdPASS);
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_event, NULL));
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    wifi_config_t wifi = {0};
    strlcpy((char*)wifi.sta.ssid, CONFIG_FIELD_WIFI_SSID, sizeof(wifi.sta.ssid));
    strlcpy((char*)wifi.sta.password, CONFIG_FIELD_WIFI_PASSWORD, sizeof(wifi.sta.password));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi));
    /* Avoid mixed HT layouts. AP must allow legacy 802.11g/OFDM traffic. */
    ESP_ERROR_CHECK(esp_wifi_set_protocol(WIFI_IF_STA, WIFI_PROTOCOL_11B | WIFI_PROTOCOL_11G));
    ESP_ERROR_CHECK(esp_wifi_set_bandwidth(WIFI_IF_STA, WIFI_BW_HT20));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    wifi_csi_config_t csi = {
        .lltf_en = true, .htltf_en = false, .stbc_htltf2_en = false,
        .ltf_merge_en = false, .channel_filter_en = false,
        .manu_scale = false, .shift = 0,
    };
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(csi_rx, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}
