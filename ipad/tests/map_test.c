/* Checks xd_map_touch (view point -> pixel of the aspect-fit image). Exits 0 if all hold. */
#include <stdio.h>

#include "../src/touchmap.h"

static int failures;

static void expect(double vw, double vh, double iw, double ih, double px, double py, int ex, int ey)
{
    int32_t x, y;
    xd_map_touch(vw, vh, iw, ih, px, py, &x, &y);
    if (x != ex || y != ey) {
        printf("view %gx%g image %gx%g point %g,%g: got %d,%d want %d,%d\n", vw, vh, iw, ih, px, py, x, y, ex, ey);
        failures++;
    }
}

int main(void)
{
    expect(1024, 768, 1024, 768, 512, 384, 512, 384); /* same size */
    expect(1024, 768, 2048, 1536, 512, 384, 1024, 768); /* the image is larger than the view */
    expect(1000, 500, 1000, 1000, 250, 0, 0, 0); /* pillarbox: image is 500 wide, offset 250 */
    expect(1000, 500, 1000, 1000, 750, 500, 1000, 1000);
    expect(1000, 500, 1000, 1000, 0, 250, 0, 500); /* in the bar: clamped to the nearest edge */
    expect(1000, 500, 1000, 1000, 1000, 600, 1000, 1000);
    expect(500, 1000, 1000, 1000, 250, 0, 500, 0); /* letterbox: image is 500 high, offset 250 */
    expect(1024, 768, 0, 0, 5, 5, 0, 0); /* no image yet */
    return failures ? 1 : 0;
}
