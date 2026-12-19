#include "proto.h"

#include <stdlib.h>

/* Record header: type byte + 24-bit payload length. Types 1..4 are little-endian;
 * 5..7 are the same records with the length and every field big-endian. */
enum { T_HANDSHAKE = 1, T_FRAME = 2, T_CONTROL = 3, T_PROBE = 4, NET_OFFSET = 4 };
enum { HS_HELLO = 1, HS_HELLO_ACK = 2, HS_READY = 0xFE, HS_READY_ACK = 0xFF, HS_UNKNOWN = 0xFD };
enum { HANDSHAKE_PAYLOAD = 12, EVENT_PAYLOAD = 12 };

static uint32_t get32(const uint8_t* p, int big)
{
    return big ? (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]
               : (uint32_t)p[3] << 24 | (uint32_t)p[2] << 16 | (uint32_t)p[1] << 8 | p[0];
}

static void put32(uint8_t* p, uint32_t v, int big)
{
    for (int i = 0; i < 4; i++)
        p[big ? 3 - i : i] = (uint8_t)(v >> (8 * i));
}

/* Same rule as the original app: hello -> our size, ready -> ack, anything else
 * (such as the host's 0xFC capability request) -> "unknown", which hosts accept. */
static int reply_handshake(const xd_io* io, uint32_t code, int big, uint32_t width, uint32_t height)
{
    uint32_t ack = code == HS_HELLO ? HS_HELLO_ACK : code == HS_READY ? HS_READY_ACK : HS_UNKNOWN;
    uint8_t r[4 + HANDSHAKE_PAYLOAD] = { big ? T_HANDSHAKE + NET_OFFSET : T_HANDSHAKE };
    r[big ? 3 : 1] = HANDSHAKE_PAYLOAD;
    put32(r + 4, ack, big);
    put32(r + 8, ack == HS_HELLO_ACK ? width : 0, big);
    put32(r + 12, ack == HS_HELLO_ACK ? height : 0, big);
    return io->write_all(io->ctx, r, sizeof r);
}

int xd_send_event(xd_io* io, uint32_t event, int32_t x, int32_t y)
{
    int big = io->big_endian;
    uint8_t r[4 + EVENT_PAYLOAD] = { big ? T_CONTROL + NET_OFFSET : T_CONTROL };
    r[big ? 3 : 1] = EVENT_PAYLOAD;
    put32(r + 4, event, big);
    put32(r + 8, (uint32_t)x, big);
    put32(r + 12, (uint32_t)y, big);
    return io->write_all(io->ctx, r, sizeof r);
}

int xd_serve(xd_io* io, uint32_t width, uint32_t height, xd_frame_fn on_frame, void* frame_ctx)
{
    static const uint8_t pong[4] = { T_PROBE, 0, 0, 0 };
    uint8_t* buf = NULL;
    size_t cap = 0;
    for (;;) {
        uint8_t hdr[4];
        if (io->read_exact(io->ctx, hdr, sizeof hdr))
            break;
        int big = hdr[0] > T_PROBE;
        if (hdr[0] != T_PROBE)
            io->big_endian = big;
        int type = big ? hdr[0] - NET_OFFSET : hdr[0];
        size_t len = big ? (size_t)hdr[1] << 16 | (size_t)hdr[2] << 8 | hdr[3]
                         : (size_t)hdr[3] << 16 | (size_t)hdr[2] << 8 | hdr[1];
        if (len > cap) {
            uint8_t* grown = realloc(buf, len);
            if (!grown)
                break;
            buf = grown;
            cap = len;
        }
        if (len && io->read_exact(io->ctx, buf, len))
            break;

        int err = 0;
        if (hdr[0] == T_PROBE) /* byte-order probe and keepalive: echo a bare type-4 header */
            err = io->write_all(io->ctx, pong, sizeof pong);
        else if (type == T_HANDSHAKE && len >= 4)
            err = reply_handshake(io, get32(buf, big), big, width, height);
        else if (type == T_FRAME && len)
            on_frame(frame_ctx, buf, len);
        /* any other record is read and ignored, like the original app */
        if (err)
            break;
    }
    free(buf);
    return -1;
}
