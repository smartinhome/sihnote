idf_component_register(
    SRCS "ha_link.c"
    INCLUDE_DIRS "."
    REQUIRES esp_http_server esp_timer esp_app_format json log nvs_config wifi_manager ekran
)
