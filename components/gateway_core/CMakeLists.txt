idf_component_register(
    SRCS "gateway_core.c"
    INCLUDE_DIRS "include"
    REQUIRES freertos motor_protocol
)
