/* What the app's main screen is showing: the waiting guide, or the PC's picture. Plain C, unit tested. */
#ifndef XD_SCREENSTATE_H
#define XD_SCREENSTATE_H

typedef enum {
    XD_SCREEN_WAITING, /* nothing connected yet */
    XD_SCREEN_CONNECTED, /* a host is here, no picture yet */
    XD_SCREEN_STREAMING, /* showing the PC's picture */
    XD_SCREEN_LOST, /* the host went away; shown briefly, then waiting again */
    XD_SCREEN_PORT_BUSY /* another app holds the port */
} xd_screen_state;

typedef enum {
    XD_EV_BOUND, /* the listening socket is up */
    XD_EV_BIND_FAILED, /* it could not be opened */
    XD_EV_CONNECT,
    XD_EV_FRAME,
    XD_EV_DISCONNECT,
    XD_EV_LOST_TIMEOUT /* "lost" has been shown long enough */
} xd_screen_event_type;

typedef struct {
    xd_screen_state state;
} xd_screen;

void xd_screen_init(xd_screen* s);
/* Applies the event and returns the new state. */
xd_screen_state xd_screen_event(xd_screen* s, xd_screen_event_type ev);

#endif
