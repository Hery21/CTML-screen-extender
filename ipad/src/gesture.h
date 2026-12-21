/* Turns one finger into mouse actions: a tap clicks, a drag drags, a hold right-clicks.
 * Plain C, so it is unit tested. Coordinates are pixels of the streamed screen. */
#ifndef XD_GESTURE_H
#define XD_GESTURE_H

#include <stdint.h>

#include "proto.h"

enum { XD_GESTURE_MAX_ACTIONS = 2, XD_GESTURE_SLOP = 10 /* pixels a finger may stray and still be a tap */ };

typedef struct {
    uint32_t event; /* XD_POINTER_* or XD_RIGHT_* */
    int32_t x, y;
} xd_pointer_action;

typedef struct {
    int state;
    int32_t x0, y0; /* where the finger went down */
} xd_gesture;

/* Each call writes up to XD_GESTURE_MAX_ACTIONS actions to out and returns how many. The button
 * is not pressed until the finger moves or lifts, so a hold can still become a right click.
 * Call xd_gesture_hold when the finger has been down, without moving, for the hold time. */
void xd_gesture_init(xd_gesture* g);
int xd_gesture_begin(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out);
int xd_gesture_move(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out);
int xd_gesture_hold(xd_gesture* g, xd_pointer_action* out);
int xd_gesture_end(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out);
int xd_gesture_cancel(xd_gesture* g, int32_t x, int32_t y, xd_pointer_action* out);

#endif
