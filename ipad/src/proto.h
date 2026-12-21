/* Device side of the XDisplay wire protocol, as CTML (and Splashtop's agent) speak it.
 * Plain C with no Apple APIs, so it can be tested on any machine. See docs/protocol.md. */
#ifndef XD_PROTO_H
#define XD_PROTO_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    int (*read_exact)(void* ctx, void* buf, size_t n); /* 0 on success, -1 on error or EOF */
    int (*write_all)(void* ctx, const void* buf, size_t n); /* 0 on success, -1 on error */
    void* ctx;
    volatile uint32_t width, height; /* this screen in pixels; answers every handshake, so it may change */
    volatile int big_endian; /* set by xd_serve: the byte order of the host's latest record */
} xd_io;

/* Pointer events sent to the host; x, y are pixels of the streamed screen. */
enum {
    XD_POINTER_DOWN = 5,
    XD_POINTER_UP = 6,
    XD_RIGHT_DOWN = 8,
    XD_RIGHT_UP = 9,
    XD_POINTER_MOVE = 10,
    XD_RESOLUTION = 0x70 /* x, y: the screen is now this many pixels, e.g. after turning the device */
};

/* Sends one event in the byte order the host uses. Call after xd_serve has read a record;
 * the caller serialises write_all against xd_serve's own replies. 0 on success, -1 on error. */
int xd_send_event(xd_io* io, uint32_t event, int32_t x, int32_t y);

/* Called once per received JPEG; the bytes are only valid during the call. */
typedef void (*xd_frame_fn)(void* ctx, const uint8_t* jpeg, size_t n);

/* Serves one host connection until it fails. Always returns -1: it only returns once the
 * connection has ended. */
int xd_serve(xd_io* io, xd_frame_fn on_frame, void* frame_ctx);

#endif
