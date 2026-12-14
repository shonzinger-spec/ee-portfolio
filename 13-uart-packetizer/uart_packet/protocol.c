#include "protocol.h"

#include <string.h>

/*
 * Table-driven CRC-32/ISO-HDLC. Entry n is the remainder after processing
 * byte n with the reflected polynomial 0xEDB88320.
 */
static const uint32_t uart_crc32_table[256] = {
    0x00000000u, 0x77073096u, 0xEE0E612Cu, 0x990951BAu,
    0x076DC419u, 0x706AF48Fu, 0xE963A535u, 0x9E6495A3u,
    0x0EDB8832u, 0x79DCB8A4u, 0xE0D5E91Eu, 0x97D2D988u,
    0x09B64C2Bu, 0x7EB17CBDu, 0xE7B82D07u, 0x90BF1D91u,
    0x1DB71064u, 0x6AB020F2u, 0xF3B97148u, 0x84BE41DEu,
    0x1ADAD47Du, 0x6DDDE4EBu, 0xF4D4B551u, 0x83D385C7u,
    0x136C9856u, 0x646BA8C0u, 0xFD62F97Au, 0x8A65C9ECu,
    0x14015C4Fu, 0x63066CD9u, 0xFA0F3D63u, 0x8D080DF5u,
    0x3B6E20C8u, 0x4C69105Eu, 0xD56041E4u, 0xA2677172u,
    0x3C03E4D1u, 0x4B04D447u, 0xD20D85FDu, 0xA50AB56Bu,
    0x35B5A8FAu, 0x42B2986Cu, 0xDBBBC9D6u, 0xACBCF940u,
    0x32D86CE3u, 0x45DF5C75u, 0xDCD60DCFu, 0xABD13D59u,
    0x26D930ACu, 0x51DE003Au, 0xC8D75180u, 0xBFD06116u,
    0x21B4F4B5u, 0x56B3C423u, 0xCFBA9599u, 0xB8BDA50Fu,
    0x2802B89Eu, 0x5F058808u, 0xC60CD9B2u, 0xB10BE924u,
    0x2F6F7C87u, 0x58684C11u, 0xC1611DABu, 0xB6662D3Du,
    0x76DC4190u, 0x01DB7106u, 0x98D220BCu, 0xEFD5102Au,
    0x71B18589u, 0x06B6B51Fu, 0x9FBFE4A5u, 0xE8B8D433u,
    0x7807C9A2u, 0x0F00F934u, 0x9609A88Eu, 0xE10E9818u,
    0x7F6A0DBBu, 0x086D3D2Du, 0x91646C97u, 0xE6635C01u,
    0x6B6B51F4u, 0x1C6C6162u, 0x856530D8u, 0xF262004Eu,
    0x6C0695EDu, 0x1B01A57Bu, 0x8208F4C1u, 0xF50FC457u,
    0x65B0D9C6u, 0x12B7E950u, 0x8BBEB8EAu, 0xFCB9887Cu,
    0x62DD1DDFu, 0x15DA2D49u, 0x8CD37CF3u, 0xFBD44C65u,
    0x4DB26158u, 0x3AB551CEu, 0xA3BC0074u, 0xD4BB30E2u,
    0x4ADFA541u, 0x3DD895D7u, 0xA4D1C46Du, 0xD3D6F4FBu,
    0x4369E96Au, 0x346ED9FCu, 0xAD678846u, 0xDA60B8D0u,
    0x44042D73u, 0x33031DE5u, 0xAA0A4C5Fu, 0xDD0D7CC9u,
    0x5005713Cu, 0x270241AAu, 0xBE0B1010u, 0xC90C2086u,
    0x5768B525u, 0x206F85B3u, 0xB966D409u, 0xCE61E49Fu,
    0x5EDEF90Eu, 0x29D9C998u, 0xB0D09822u, 0xC7D7A8B4u,
    0x59B33D17u, 0x2EB40D81u, 0xB7BD5C3Bu, 0xC0BA6CADu,
    0xEDB88320u, 0x9ABFB3B6u, 0x03B6E20Cu, 0x74B1D29Au,
    0xEAD54739u, 0x9DD277AFu, 0x04DB2615u, 0x73DC1683u,
    0xE3630B12u, 0x94643B84u, 0x0D6D6A3Eu, 0x7A6A5AA8u,
    0xE40ECF0Bu, 0x9309FF9Du, 0x0A00AE27u, 0x7D079EB1u,
    0xF00F9344u, 0x8708A3D2u, 0x1E01F268u, 0x6906C2FEu,
    0xF762575Du, 0x806567CBu, 0x196C3671u, 0x6E6B06E7u,
    0xFED41B76u, 0x89D32BE0u, 0x10DA7A5Au, 0x67DD4ACCu,
    0xF9B9DF6Fu, 0x8EBEEFF9u, 0x17B7BE43u, 0x60B08ED5u,
    0xD6D6A3E8u, 0xA1D1937Eu, 0x38D8C2C4u, 0x4FDFF252u,
    0xD1BB67F1u, 0xA6BC5767u, 0x3FB506DDu, 0x48B2364Bu,
    0xD80D2BDAu, 0xAF0A1B4Cu, 0x36034AF6u, 0x41047A60u,
    0xDF60EFC3u, 0xA867DF55u, 0x316E8EEFu, 0x4669BE79u,
    0xCB61B38Cu, 0xBC66831Au, 0x256FD2A0u, 0x5268E236u,
    0xCC0C7795u, 0xBB0B4703u, 0x220216B9u, 0x5505262Fu,
    0xC5BA3BBEu, 0xB2BD0B28u, 0x2BB45A92u, 0x5CB36A04u,
    0xC2D7FFA7u, 0xB5D0CF31u, 0x2CD99E8Bu, 0x5BDEAE1Du,
    0x9B64C2B0u, 0xEC63F226u, 0x756AA39Cu, 0x026D930Au,
    0x9C0906A9u, 0xEB0E363Fu, 0x72076785u, 0x05005713u,
    0x95BF4A82u, 0xE2B87A14u, 0x7BB12BAEu, 0x0CB61B38u,
    0x92D28E9Bu, 0xE5D5BE0Du, 0x7CDCEFB7u, 0x0BDBDF21u,
    0x86D3D2D4u, 0xF1D4E242u, 0x68DDB3F8u, 0x1FDA836Eu,
    0x81BE16CDu, 0xF6B9265Bu, 0x6FB077E1u, 0x18B74777u,
    0x88085AE6u, 0xFF0F6A70u, 0x66063BCAu, 0x11010B5Cu,
    0x8F659EFFu, 0xF862AE69u, 0x616BFFD3u, 0x166CCF45u,
    0xA00AE278u, 0xD70DD2EEu, 0x4E048354u, 0x3903B3C2u,
    0xA7672661u, 0xD06016F7u, 0x4969474Du, 0x3E6E77DBu,
    0xAED16A4Au, 0xD9D65ADCu, 0x40DF0B66u, 0x37D83BF0u,
    0xA9BCAE53u, 0xDEBB9EC5u, 0x47B2CF7Fu, 0x30B5FFE9u,
    0xBDBDF21Cu, 0xCABAC28Au, 0x53B39330u, 0x24B4A3A6u,
    0xBAD03605u, 0xCDD70693u, 0x54DE5729u, 0x23D967BFu,
    0xB3667A2Eu, 0xC4614AB8u, 0x5D681B02u, 0x2A6F2B94u,
    0xB40BBE37u, 0xC30C8EA1u, 0x5A05DF1Bu, 0x2D02EF8Du
};

uint32_t uart_crc32_update(uint32_t state, const uint8_t *data, size_t length)
{
    size_t index;

    if (data == NULL && length != 0u) {
        return state;
    }

    for (index = 0u; index < length; ++index) {
        const uint8_t table_index = (uint8_t)((state ^ data[index]) & 0xFFu);
        state = (state >> 8u) ^ uart_crc32_table[table_index];
    }
    return state;
}

uint32_t uart_crc32_finalize(uint32_t state)
{
    return state ^ 0xFFFFFFFFu;
}

uint32_t uart_crc32(const uint8_t *data, size_t length)
{
    return uart_crc32_finalize(uart_crc32_update(0xFFFFFFFFu, data, length));
}

static bool body_byte_needs_escape(uint8_t body_byte)
{
    return body_byte == UART_SOF || body_byte == UART_EOF ||
           body_byte == UART_ESC;
}

uart_status_t uart_encode_packet(const uart_packet_t *packet,
                                  uint8_t *output,
                                  size_t output_capacity,
                                  size_t *output_length)
{
    uint8_t body[UART_MAX_BODY_SIZE];
    size_t body_length;
    size_t required_capacity = UART_MAX_WIRE_SIZE;
    size_t body_index;
    size_t output_index = 0u;

    if (packet == NULL || output == NULL || output_length == NULL) {
        return UART_STATUS_INVALID_ARGUMENT;
    }
    if (packet->payload_length > UART_MAX_PAYLOAD) {
        return UART_STATUS_PAYLOAD_TOO_LARGE;
    }
    if (output_capacity < required_capacity) {
        return UART_STATUS_BUFFER_TOO_SMALL;
    }

    body[0] = (uint8_t)(packet->sequence & 0xFFu);
    body[1] = (uint8_t)(packet->sequence >> 8u);
    body[2] = (uint8_t)(packet->payload_length & 0xFFu);
    body[3] = (uint8_t)(packet->payload_length >> 8u);
    if (packet->payload_length != 0u) {
        memcpy(&body[4], packet->payload, packet->payload_length);
    }
    body_length = 4u + (size_t)packet->payload_length;
    {
        const uint32_t packet_crc = uart_crc32(body, body_length);
        body[body_length + 0u] = (uint8_t)(packet_crc & 0xFFu);
        body[body_length + 1u] = (uint8_t)((packet_crc >> 8u) & 0xFFu);
        body[body_length + 2u] = (uint8_t)((packet_crc >> 16u) & 0xFFu);
        body[body_length + 3u] = (uint8_t)((packet_crc >> 24u) & 0xFFu);
        body_length += 4u;
    }

    output[output_index++] = UART_SOF;
    for (body_index = 0u; body_index < body_length; ++body_index) {
        const uint8_t body_byte = body[body_index];
        if (body_byte_needs_escape(body_byte)) {
            output[output_index++] = UART_ESC;
            output[output_index++] = (uint8_t)(body_byte ^ UART_ESC_XOR);
        } else {
            output[output_index++] = body_byte;
        }
    }
    output[output_index++] = UART_EOF;
    *output_length = output_index;
    return UART_STATUS_OK;
}

void uart_parser_init(uart_parser_t *parser)
{
    if (parser == NULL) {
        return;
    }
    memset(parser, 0, sizeof(*parser));
}

static void parser_reset_frame(uart_parser_t *parser)
{
    parser->decoded_length = 0u;
    parser->active = false;
    parser->escaped = false;
}

static void parser_start_frame(uart_parser_t *parser)
{
    parser->decoded_length = 0u;
    parser->active = true;
    parser->escaped = false;
}

static bool parser_append_decoded(uart_parser_t *parser, uint8_t decoded_byte)
{
    if (parser->decoded_length >= sizeof(parser->decoded_body)) {
        parser->length_errors++;
        parser->oversize_errors++;
        parser_reset_frame(parser);
        parser->discard_until_sof = true;
        return false;
    }
    parser->decoded_body[parser->decoded_length++] = decoded_byte;
    if (parser->decoded_length > parser->max_buffer_used) {
        parser->max_buffer_used = parser->decoded_length;
    }
    return true;
}

static void parser_emit_decoded(uart_parser_t *parser,
                                uart_packet_handler_t handler,
                                void *context)
{
    const size_t decoded_length = parser->decoded_length;
    uint16_t payload_length;
    size_t expected_length;
    uint32_t received_crc;

    if (decoded_length < 8u) {
        parser->length_errors++;
        return;
    }

    payload_length = (uint16_t)parser->decoded_body[2] |
                     ((uint16_t)parser->decoded_body[3] << 8u);
    if (payload_length > UART_MAX_PAYLOAD) {
        parser->length_errors++;
        return;
    }

    expected_length = 4u + (size_t)payload_length + 4u;
    if (decoded_length != expected_length) {
        parser->length_errors++;
        return;
    }

    received_crc = (uint32_t)parser->decoded_body[decoded_length - 4u] |
                   ((uint32_t)parser->decoded_body[decoded_length - 3u] << 8u) |
                   ((uint32_t)parser->decoded_body[decoded_length - 2u] << 16u) |
                   ((uint32_t)parser->decoded_body[decoded_length - 1u] << 24u);
    if (uart_crc32(parser->decoded_body, decoded_length - 4u) != received_crc) {
        parser->crc_errors++;
        return;
    }

    {
        uart_packet_t packet;
        packet.sequence = (uint16_t)parser->decoded_body[0] |
                          ((uint16_t)parser->decoded_body[1] << 8u);
        packet.payload_length = payload_length;
        if (payload_length != 0u) {
            memcpy(packet.payload, &parser->decoded_body[4], payload_length);
        }
        parser->packets_emitted++;
        if (handler != NULL) {
            handler(&packet, context);
        }
    }
}

void uart_parser_feed(uart_parser_t *parser,
                      const uint8_t *data,
                      size_t length,
                      uart_packet_handler_t handler,
                      void *context)
{
    size_t index;

    if (parser == NULL || (data == NULL && length != 0u)) {
        return;
    }

    for (index = 0u; index < length; ++index) {
        const uint8_t byte = data[index];

        if (parser->discard_until_sof) {
            if (byte == UART_SOF) {
                parser->discard_until_sof = false;
                parser_start_frame(parser);
            }
            continue;
        }

        if (!parser->active) {
            if (byte == UART_SOF) {
                parser_start_frame(parser);
            }
            continue;
        }

        if (parser->escaped) {
            const uint8_t decoded_byte = (uint8_t)(byte ^ UART_ESC_XOR);
            const bool canonical_continuation =
                decoded_byte == UART_ESC || decoded_byte == UART_SOF ||
                decoded_byte == UART_EOF;
            if (byte == UART_EOF || byte == UART_SOF || !canonical_continuation) {
                parser->escape_errors++;
                parser->framing_errors++;
                parser_reset_frame(parser);
                if (byte == UART_SOF) {
                    parser_start_frame(parser);
                } else if (byte != UART_EOF) {
                    parser->discard_until_sof = true;
                }
            } else {
                parser->escaped = false;
                (void)parser_append_decoded(parser, decoded_byte);
            }
            continue;
        }

        if (byte == UART_SOF) {
            parser->framing_errors++;
            parser_start_frame(parser);
            continue;
        }
        if (byte == UART_ESC) {
            parser->escaped = true;
            continue;
        }
        if (byte == UART_EOF) {
            parser_emit_decoded(parser, handler, context);
            parser_reset_frame(parser);
            continue;
        }
        (void)parser_append_decoded(parser, byte);
    }
}

void uart_parser_finish(uart_parser_t *parser)
{
    if (parser == NULL) {
        return;
    }
    if (parser->active) {
        if (parser->escaped) {
            parser->escape_errors++;
        }
        parser->framing_errors++;
        parser_reset_frame(parser);
    }
}
