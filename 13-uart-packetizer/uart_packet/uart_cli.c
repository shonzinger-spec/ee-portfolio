#include "protocol.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CLI_READ_BUFFER_SIZE 4096u

static void print_hex(const uint8_t *data, size_t length)
{
    size_t index;
    for (index = 0u; index < length; ++index) {
        (void)printf("%02x", data[index]);
    }
}

static void packet_callback(const uart_packet_t *packet, void *context)
{
    (void)context;
    (void)printf("PACKET seq=%u length=%u payload=",
                 (unsigned int)packet->sequence,
                 (unsigned int)packet->payload_length);
    print_hex(packet->payload, packet->payload_length);
    (void)printf("\n");
}

static int run_crc_command(void)
{
    uint8_t buffer[CLI_READ_BUFFER_SIZE];
    uint32_t state = 0xFFFFFFFFu;
    size_t bytes_read;

    for (;;) {
        bytes_read = fread(buffer, 1u, sizeof(buffer), stdin);
        if (bytes_read != 0u) {
            state = uart_crc32_update(state, buffer, bytes_read);
        }
        if (bytes_read == 0u || feof(stdin) != 0 || ferror(stdin) != 0) {
            break;
        }
    }

    if (ferror(stdin) != 0) {
        (void)fprintf(stderr, "failed to read stdin\n");
        return 2;
    }
    (void)printf("CRC32=0x%08X\n", uart_crc32_finalize(state));
    return 0;
}

static int run_encode_command(const char *sequence_text)
{
    uart_packet_t packet;
    uint8_t payload[UART_MAX_PAYLOAD];
    uint8_t wire[UART_MAX_WIRE_SIZE];
    size_t payload_length;
    size_t wire_length;
    unsigned long sequence;
    char *end_pointer = NULL;
    int extra_byte;

    errno = 0;
    sequence = strtoul(sequence_text, &end_pointer, 10);
    if (errno != 0 || end_pointer == sequence_text || *end_pointer != '\0' ||
        sequence > 0xFFFFu) {
        (void)fprintf(stderr, "sequence must be an integer from 0 to 65535\n");
        return 2;
    }

    payload_length = fread(payload, 1u, sizeof(payload), stdin);
    extra_byte = fgetc(stdin);
    if (ferror(stdin) != 0 || extra_byte != EOF) {
        (void)fprintf(stderr, "payload exceeds %u bytes\n",
                      (unsigned int)UART_MAX_PAYLOAD);
        return 2;
    }

    memset(&packet, 0, sizeof(packet));
    packet.sequence = (uint16_t)sequence;
    packet.payload_length = (uint16_t)payload_length;
    if (payload_length != 0u) {
        memcpy(packet.payload, payload, payload_length);
    }

    if (uart_encode_packet(&packet, wire, sizeof(wire), &wire_length) != UART_STATUS_OK) {
        (void)fprintf(stderr, "packet encoding failed\n");
        return 2;
    }
    if (fwrite(wire, 1u, wire_length, stdout) != wire_length) {
        (void)fprintf(stderr, "failed to write encoded packet\n");
        return 2;
    }
    return 0;
}

static int run_parse_command(const char *chunk_text)
{
    uint8_t buffer[CLI_READ_BUFFER_SIZE];
    uart_parser_t parser;
    size_t chunk_size = sizeof(buffer);
    size_t bytes_read;

    if (chunk_text != NULL) {
        char *end_pointer = NULL;
        unsigned long requested;
        errno = 0;
        requested = strtoul(chunk_text, &end_pointer, 10);
        if (errno != 0 || end_pointer == chunk_text || *end_pointer != '\0' ||
            requested == 0u || requested > CLI_READ_BUFFER_SIZE) {
            (void)fprintf(stderr, "chunk size must be from 1 to %u\n",
                          (unsigned int)CLI_READ_BUFFER_SIZE);
            return 2;
        }
        chunk_size = (size_t)requested;
    }

    uart_parser_init(&parser);
    for (;;) {
        bytes_read = fread(buffer, 1u, chunk_size, stdin);
        if (bytes_read != 0u) {
            uart_parser_feed(&parser, buffer, bytes_read, packet_callback, NULL);
        }
        if (bytes_read == 0u || feof(stdin) != 0 || ferror(stdin) != 0) {
            break;
        }
    }
    if (ferror(stdin) != 0) {
        (void)fprintf(stderr, "failed to read stdin\n");
        return 2;
    }
    uart_parser_finish(&parser);

    (void)printf("STATS crc_errors=%u length_errors=%u framing_errors=%u "
                 "escape_errors=%u oversize_errors=%u packets_emitted=%u "
                 "max_buffer_used=%u\n",
                 (unsigned int)parser.crc_errors,
                 (unsigned int)parser.length_errors,
                 (unsigned int)parser.framing_errors,
                 (unsigned int)parser.escape_errors,
                 (unsigned int)parser.oversize_errors,
                 (unsigned int)parser.packets_emitted,
                 (unsigned int)parser.max_buffer_used);
    return 0;
}

static void print_usage(const char *program_name)
{
    (void)printf("usage:\n");
    (void)printf("  %s crc                 read bytes, print CRC-32\n", program_name);
    (void)printf("  %s encode SEQ          read payload bytes, print raw frame\n", program_name);
    (void)printf("  %s parse [CHUNK_SIZE]  read stream bytes, parse and print stats\n",
                 program_name);
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "crc") == 0) {
        return run_crc_command();
    }
    if (argc == 2 && (strcmp(argv[1], "--help") == 0 ||
                      strcmp(argv[1], "help") == 0)) {
        print_usage(argv[0]);
        return 0;
    }
    if (argc == 3 && strcmp(argv[1], "encode") == 0) {
        return run_encode_command(argv[2]);
    }
    if ((argc == 2 && strcmp(argv[1], "parse") == 0) ||
        (argc == 3 && strcmp(argv[1], "parse") == 0)) {
        return run_parse_command(argc == 3 ? argv[2] : NULL);
    }

    print_usage(argc > 0 ? argv[0] : "uart_cli");
    return 2;
}
