#import "FrameDecoder.h"

#import <ImageIO/ImageIO.h>

CGImageRef FrameDecoderCreateImage(NSData* jpeg)
{
    CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)jpeg, NULL);
    if (!source)
        return NULL;
    // Left undecoded on purpose: Core Animation decodes at commit, which was far faster on the A5X
    // than forcing a software decode here (103 ms against much less a frame at 2048x1536).
    CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    CFRelease(source);
    return image;
}
