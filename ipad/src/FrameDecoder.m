#import "FrameDecoder.h"

#import <ImageIO/ImageIO.h>

CGImageRef FrameDecoderCreateImage(NSData* jpeg)
{
    CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)jpeg, NULL);
    if (!source)
        return NULL;
    CGImageRef lazy = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    CFRelease(source);
    if (!lazy)
        return NULL;

    // Drawing forces the decode here; left lazy, it would happen on the main thread at commit.
    size_t width = CGImageGetWidth(lazy);
    size_t height = CGImageGetHeight(lazy);
    CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
    CGContextRef context = CGBitmapContextCreate(NULL, width, height, 8, 0, rgb,
        kCGBitmapByteOrder32Little | (CGBitmapInfo)kCGImageAlphaNoneSkipFirst);
    CGColorSpaceRelease(rgb);
    CGImageRef decoded = NULL;
    if (context) {
        CGContextSetBlendMode(context, kCGBlendModeCopy);
        CGContextDrawImage(context, CGRectMake(0, 0, width, height), lazy);
        decoded = CGBitmapContextCreateImage(context);
        CGContextRelease(context);
    }
    CGImageRelease(lazy);
    return decoded;
}
