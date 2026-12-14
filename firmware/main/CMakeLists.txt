idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES nvs_flash esp_netif esp_event esp_app_format driver log
             nvs_config wifi_manager webserver ota_manager ekran ha_link przycisk
)
