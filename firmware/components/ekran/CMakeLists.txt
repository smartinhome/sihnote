idf_component_register(
    SRCS "epd.c" "ekran.c" "plotno.c" "czcionki.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_timer log
)
