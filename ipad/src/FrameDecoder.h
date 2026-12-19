#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>

// Wraps a JPEG as an image without decoding it; Core Animation decodes it when it is drawn.
// Returns NULL if the data is not an image. The caller releases the result with CGImageRelease.
CGImageRef FrameDecoderCreateImage(NSData* jpeg) CF_RETURNS_RETAINED;
