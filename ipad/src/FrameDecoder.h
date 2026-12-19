#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>

// Decodes a JPEG completely, on the calling thread, into a bitmap Core Animation can use. Returns NULL if the
// data is not a decodable image. The caller releases the result with CGImageRelease.
CGImageRef FrameDecoderCreateImage(NSData* jpeg) CF_RETURNS_RETAINED;
