/* Runs xd_serve over a recorded host stream: reads argv[1], writes the replies to argv[2],
 * and prints "<length> <first two bytes in hex>" for every frame it receives.
 * Exits 0 only if the whole stream was consumed. Driven by check_proto.py. */
#include <stdio.h>
#include <string.h>

#include "../src/proto.h"

typedef struct {
    const unsigned char* data;
    size_t len;
    size_t pos;
    FILE* out;
} mem_io;

static int mem_read(void* ctx, void* buf, size_t n)
{
    mem_io* m = ctx;
    if (m->len - m->pos < n)
        return -1;
    memcpy(buf, m->data + m->pos, n);
    m->pos += n;
    return 0;
}

static int mem_write(void* ctx, const void* buf, size_t n)
{
    return fwrite(buf, 1, n, ((mem_io*)ctx)->out) == n ? 0 : -1;
}

/* Each frame is answered with a pointer event, in the byte order of the record that carried it. */
static void print_frame(void* ctx, const uint8_t* jpeg, size_t n)
{
    static int frames;
    xd_io* io = ctx;
    printf("%zu %02x%02x\n", n, jpeg[0], jpeg[1]);
    xd_send_event(io, frames++ ? XD_POINTER_UP : XD_POINTER_DOWN, 1000, 700);
    if (frames == 2) { /* the iPad was turned to portrait: later handshakes must report the new size */
        io->width = 1536;
        io->height = 2048;
    }
}

int main(int argc, char** argv)
{
    static unsigned char data[1 << 24];
    if (argc != 3)
        return 2;
    FILE* in = fopen(argv[1], "rb");
    if (!in)
        return 2;
    size_t len = fread(data, 1, sizeof data, in);
    fclose(in);

    mem_io m = { data, len, 0, fopen(argv[2], "wb") };
    if (!m.out)
        return 2;
    xd_io io = { .read_exact = mem_read, .write_all = mem_write, .ctx = &m, .width = 2048, .height = 1536 };
    xd_serve(&io, print_frame, &io);
    xd_send_event(&io, XD_POINTER_MOVE, 3, 2); /* the last record was little-endian */
    fclose(m.out);
    return m.pos == len ? 0 : 1;
}
