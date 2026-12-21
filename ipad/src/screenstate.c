#include "screenstate.h"

void xd_screen_init(xd_screen* s)
{
    s->state = XD_SCREEN_WAITING;
}

xd_screen_state xd_screen_event(xd_screen* s, xd_screen_event_type ev)
{
    int connected = s->state == XD_SCREEN_CONNECTED || s->state == XD_SCREEN_STREAMING;
    switch (ev) {
    case XD_EV_BIND_FAILED:
        if (!connected)
            s->state = XD_SCREEN_PORT_BUSY;
        break;
    case XD_EV_BOUND:
        if (s->state == XD_SCREEN_PORT_BUSY)
            s->state = XD_SCREEN_WAITING;
        break;
    case XD_EV_CONNECT:
        s->state = XD_SCREEN_CONNECTED;
        break;
    case XD_EV_FRAME:
        if (connected)
            s->state = XD_SCREEN_STREAMING;
        break;
    case XD_EV_DISCONNECT:
        if (connected)
            s->state = XD_SCREEN_LOST;
        break;
    case XD_EV_LOST_TIMEOUT:
        if (s->state == XD_SCREEN_LOST)
            s->state = XD_SCREEN_WAITING;
        break;
    }
    return s->state;
}
