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
} xd_io;

/* Called once per received JPEG; the bytes are only valid during the call. */
typedef void (*xd_frame_fn)(void* ctx, const uint8_t* jpeg, size_t n);

/* Serves one host connection until it fails. width, height: this screen in pixels.
 * Always returns -1: it only returns once the connection has ended. */
int xd_serve(const xd_io* io, uint32_t width, uint32_t height, xd_frame_fn on_frame, void* frame_ctx);

#endif
