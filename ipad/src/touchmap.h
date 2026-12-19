/* Maps a touch in the view onto the streamed screen. Plain C, so it is unit tested. */
#ifndef XD_TOUCHMAP_H
#define XD_TOUCHMAP_H

#include <stdint.h>

/* The image is drawn aspect-fit and centred in a view of view_w x view_h. Writes the point
 * (px, py) of the view as a pixel of the image (img_w x img_h), clamped to its edges, so a
 * drag that strays into the bars keeps working. Writes 0, 0 if there is no image yet. */
void xd_map_touch(
    double view_w, double view_h, double img_w, double img_h, double px, double py, int32_t* x, int32_t* y);

#endif
