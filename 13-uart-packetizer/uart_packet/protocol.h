#ifndef UART_PACKET_PROTOCOL_H
#define UART_PACKET_PROTOCOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Wire constants for the framed telemetry protocol. */
#define UART_SOF 0x7Eu
#define UART_EOF 0x7Fu
#define UART_ESC 0x7Du
#define UART_ESC_XOR 0x20u
#define UART_MAX_PAYLOAD 512u
#define UART_MAX_BODY_SIZE (UART_MAX_PAYLOAD + 8u)
#define UART_MAX_WIRE_SIZE (UART_MAX_BODY_SIZE * 2u + 2u)

typedef enum {
    UART_STATUS_OK = 0,
    UART_STATUS_INVALID_ARGUMENT,
    UART_STATUS_PAYLOAD_TOO_LARGE,
    UART_STATUS_BUFFER_TOO_SMALL
} uart_status_t;

typedef struct {
    uint16_t sequence;
    uint16_t payload_length;
    uint8_t payload[UART_MAX_PAYLOAD];
} uart_packet_t;

typedef void (*uart_packet_handler_t)(const uart_packet_t *packet, void *context);

typedef struct {
    uint8_t decoded_body[UART_MAX_BODY_SIZE];
    size_t decoded_length;
    size_t max_buffer_used;
    bool active;
    bool escaped;
    bool discard_until_sof;
    uint32_t crc_errors;
    uint32_t length_errors;
    uint32_t framing_errors;
    uint32_t escape_errors;
    uint32_t oversize_errors;
    uint32_t packets_emitted;
} uart_parser_t;

/*
 * CRC-32/ISO-HDLC: normal polynomial 0x04C11DB7, reversed/reflected table
 * form 0xEDB88320, and initial/final XOR 0xFFFFFFFF.
 */
uint32_t uart_crc32(const uint8_t *data, size_t length);
uint32_t uart_crc32_update(uint32_t state, const uint8_t *data, size_t length);
uint32_t uart_crc32_finalize(uint32_t state);

/* Encode a complete packet. The output buffer receives the raw wire bytes. */
uart_status_t uart_encode_packet(const uart_packet_t *packet,
                                  uint8_t *output,
                                  size_t output_capacity,
                                  size_t *output_length);

/* Initialize a bounded incremental receiver state machine. */
void uart_parser_init(uart_parser_t *parser);

/*
 * Feed an arbitrary byte chunk. Every callback packet has passed the length
 * and CRC checks. The callback may be NULL; when non-NULL it is called
 * synchronously from this function.
 */
void uart_parser_feed(uart_parser_t *parser,
                      const uint8_t *data,
                      size_t length,
                      uart_packet_handler_t handler,
                      void *context);

/* Mark end-of-stream and account for a frame that never reached EOF. */
void uart_parser_finish(uart_parser_t *parser);

#ifdef __cplusplus
}
#endif

#endif /* UART_PACKET_PROTOCOL_H */
