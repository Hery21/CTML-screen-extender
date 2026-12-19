#include "gesture.h"

enum { IDLE, PENDING, DRAGGING, HELD };

static int put(xd_pointer_action* out, int n, uint32_t event, int32_t x, int32_t y)
{
    out[n] = (xd_pointer_action) { event, x, y };
    return n + 1;
}

void xd_gesture_init(xd_gesture* g)
{
    g->state = IDLE;
}

int xd_gesture_begin(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out)
{
    (void)out;
    g->state = PENDING;
    g->x0 = x;
    g->y0 = y;
    return 0;
}

int xd_gesture_move(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out)
{
    int n = 0;
    if (g->state == PENDING) {
        int64_t dx = x - g->x0, dy = y - g->y0;
        if (dx * dx + dy * dy <= (int64_t)XD_GESTURE_SLOP * XD_GESTURE_SLOP)
            return 0;
        g->state = DRAGGING;
        n = put(out, n, XD_POINTER_DOWN, g->x0, g->y0);
    }
    return g->state == DRAGGING ? put(out, n, XD_POINTER_MOVE, x, y) : 0;
}

int xd_gesture_hold(xd_gesture* g, xd_pointer_action* out)
{
    if (g->state != PENDING)
        return 0;
    g->state = HELD;
    return put(out, put(out, 0, XD_RIGHT_DOWN, g->x0, g->y0), XD_RIGHT_UP, g->x0, g->y0);
}

int xd_gesture_end(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out)
{
    int state = g->state;
    g->state = IDLE;
    if (state == PENDING)
        return put(out, put(out, 0, XD_POINTER_DOWN, g->x0, g->y0), XD_POINTER_UP, g->x0, g->y0);
    return state == DRAGGING ? put(out, 0, XD_POINTER_UP, x, y) : 0;
}

int xd_gesture_cancel(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out)
{
    int dragging = g->state == DRAGGING;
    g->state = IDLE;
    return dragging ? put(out, 0, XD_POINTER_UP, x, y) : 0;
}
