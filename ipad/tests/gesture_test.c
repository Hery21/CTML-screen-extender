/* Checks the touch gesture state machine. Exits 0 if every case holds. */
#include <stdio.h>

#include "../src/gesture.h"

static int failures;

static void expect(const char* what, int n, const xd_pointer_action* got, int want_n, const xd_pointer_action* want)
{
    int ok = n == want_n;
    for (int i = 0; ok && i < n; i++)
        ok = got[i].event == want[i].event && got[i].x == want[i].x && got[i].y == want[i].y;
    if (!ok) {
        printf("%s: got %d actions:", what, n);
        for (int i = 0; i < n; i++)
            printf(" (%u %d,%d)", got[i].event, got[i].x, got[i].y);
        printf("\n");
        failures++;
    }
}

int main(void)
{
    xd_pointer_action out[XD_GESTURE_MAX_ACTIONS];
    xd_gesture g;
    int n;

    { /* a tap: nothing until the finger lifts, then a click where it went down */
        xd_gesture_init(&g);
        n = xd_gesture_begin(&g, 100, 200, out);
        expect("tap begin", n, out, 0, NULL);
        n = xd_gesture_move(&g, 103, 202, out); /* within the slop */
        expect("tap jitter", n, out, 0, NULL);
        n = xd_gesture_end(&g, 103, 202, out);
        xd_pointer_action want[] = { { XD_POINTER_DOWN, 100, 200 }, { XD_POINTER_UP, 100, 200 } };
        expect("tap end", n, out, 2, want);
    }
    { /* a drag: pressed where it started, then follows the finger, released where it ends */
        xd_gesture_init(&g);
        xd_gesture_begin(&g, 100, 200, out);
        n = xd_gesture_move(&g, 140, 200, out);
        xd_pointer_action first[] = { { XD_POINTER_DOWN, 100, 200 }, { XD_POINTER_MOVE, 140, 200 } };
        expect("drag start", n, out, 2, first);
        n = xd_gesture_move(&g, 150, 210, out);
        xd_pointer_action next[] = { { XD_POINTER_MOVE, 150, 210 } };
        expect("drag move", n, out, 1, next);
        n = xd_gesture_end(&g, 160, 220, out);
        xd_pointer_action last[] = { { XD_POINTER_UP, 160, 220 } };
        expect("drag end", n, out, 1, last);
    }
    { /* holding still becomes a right click, and lifting afterwards does nothing more */
        xd_gesture_init(&g);
        xd_gesture_begin(&g, 100, 200, out);
        n = xd_gesture_hold(&g, out);
        xd_pointer_action want[] = { { XD_RIGHT_DOWN, 100, 200 }, { XD_RIGHT_UP, 100, 200 } };
        expect("hold", n, out, 2, want);
        n = xd_gesture_move(&g, 300, 300, out);
        expect("move after hold", n, out, 0, NULL);
        n = xd_gesture_end(&g, 300, 300, out);
        expect("end after hold", n, out, 0, NULL);
    }
    { /* the hold timer firing after a drag began is ignored */
        xd_gesture_init(&g);
        xd_gesture_begin(&g, 100, 200, out);
        xd_gesture_move(&g, 140, 200, out);
        n = xd_gesture_hold(&g, out);
        expect("hold while dragging", n, out, 0, NULL);
    }
    { /* a cancelled drag releases the button; a cancelled tap does nothing */
        xd_gesture_init(&g);
        xd_gesture_begin(&g, 100, 200, out);
        xd_gesture_move(&g, 140, 200, out);
        n = xd_gesture_cancel(&g, 150, 200, out);
        xd_pointer_action want[] = { { XD_POINTER_UP, 150, 200 } };
        expect("cancel drag", n, out, 1, want);
        xd_gesture_begin(&g, 1, 1, out);
        n = xd_gesture_cancel(&g, 1, 1, out);
        expect("cancel tap", n, out, 0, NULL);
    }
    return failures ? 1 : 0;
}
