/* Checks the waiting-screen state machine. Exits 0 if every case holds. */
#include <stdio.h>

#include "../src/screenstate.h"

static int failures;

static void expect(const char* what, int got, int want)
{
    if (got != want) {
        printf("%s: got state %d, want %d\n", what, got, want);
        failures++;
    }
}

int main(void)
{
    xd_screen s;
    xd_screen_init(&s);
    expect("starts waiting", s.state, XD_SCREEN_WAITING);

    expect("connect", xd_screen_event(&s, XD_EV_CONNECT), XD_SCREEN_CONNECTED);
    expect("first frame", xd_screen_event(&s, XD_EV_FRAME), XD_SCREEN_STREAMING);
    expect("more frames", xd_screen_event(&s, XD_EV_FRAME), XD_SCREEN_STREAMING);
    expect("host leaves", xd_screen_event(&s, XD_EV_DISCONNECT), XD_SCREEN_LOST);
    expect("lost for a while", xd_screen_event(&s, XD_EV_LOST_TIMEOUT), XD_SCREEN_WAITING);

    xd_screen_event(&s, XD_EV_CONNECT);
    expect("dropped before any picture", xd_screen_event(&s, XD_EV_DISCONNECT), XD_SCREEN_LOST);
    expect("reconnect while lost", xd_screen_event(&s, XD_EV_CONNECT), XD_SCREEN_CONNECTED);
    expect("a timeout is not a disconnect", xd_screen_event(&s, XD_EV_LOST_TIMEOUT), XD_SCREEN_CONNECTED);

    xd_screen_init(&s);
    expect("port taken", xd_screen_event(&s, XD_EV_BIND_FAILED), XD_SCREEN_PORT_BUSY);
    expect("still taken", xd_screen_event(&s, XD_EV_BIND_FAILED), XD_SCREEN_PORT_BUSY);
    expect("port free again", xd_screen_event(&s, XD_EV_BOUND), XD_SCREEN_WAITING);
    expect("bound while waiting", xd_screen_event(&s, XD_EV_BOUND), XD_SCREEN_WAITING);

    xd_screen_event(&s, XD_EV_CONNECT);
    xd_screen_event(&s, XD_EV_FRAME);
    expect("a rebind never interrupts a picture", xd_screen_event(&s, XD_EV_BIND_FAILED), XD_SCREEN_STREAMING);
    expect("nor does a bound", xd_screen_event(&s, XD_EV_BOUND), XD_SCREEN_STREAMING);

    xd_screen_init(&s);
    expect("a frame without a connect is ignored", xd_screen_event(&s, XD_EV_FRAME), XD_SCREEN_WAITING);
    return failures ? 1 : 0;
}
