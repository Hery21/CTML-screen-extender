#import "FrameDecoder.h"

#import <ImageIO/ImageIO.h>

CGImageRef FrameDecoderCreateImage(NSData* jpeg)
{
    CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)jpeg, NULL);
    if (!source)
        return NULL;
    // Decode here, on the caller's queue, instead of lazily on the main thread at commit.
    CFDictionaryRef options = (__bridge CFDictionaryRef)
        @{(__bridge id)kCGImageSourceShouldCacheImmediately : @YES};
    CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, options);
    CFRelease(source);
    return image;
}
