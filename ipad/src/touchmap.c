#include "touchmap.h"

static int32_t clamped(double v, double max)
{
    return (int32_t)((v < 0 ? 0 : v > max ? max : v) + 0.5);
}

void xd_map_touch(double view_w, double view_h, double img_w, double img_h, double px, double py,
    int32_t* x, int32_t* y)
{
    *x = *y = 0;
    if (img_w <= 0 || img_h <= 0 || view_w <= 0 || view_h <= 0)
        return;
    double sx = view_w / img_w, sy = view_h / img_h;
    double scale = sx < sy ? sx : sy;
    *x = clamped((px - (view_w - img_w * scale) / 2) / scale, img_w);
    *y = clamped((py - (view_h - img_h * scale) / 2) / scale, img_h);
}
