#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>

// Decodes a JPEG completely, on the calling thread, into a BGRA bitmap that Core Animation
// uploads without converting. Returns NULL if the data is not a decodable image.
// The caller releases the result with CGImageRelease.
CGImageRef FrameDecoderCreateImage(NSData* jpeg) CF_RETURNS_RETAINED;
