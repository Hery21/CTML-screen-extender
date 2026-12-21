#import "SpriteLayer.h"

#import <UIKit/UIKit.h>

@implementation SpriteLayer {
    NSArray* _frames; // keeps the images alive while the animation refers to their CGImages
}

- (void)playPrefix:(NSString*)prefix
             count:(NSUInteger)count
               fps:(double)fps
              loop:(BOOL)loop
        pixelScale:(CGFloat)pixelScale
{
    NSMutableArray* images = [NSMutableArray array];
    NSMutableArray* cgImages = [NSMutableArray array];
    for (NSUInteger i = 0; i < count; i++) {
        NSString* name = [NSString stringWithFormat:@"%@-%lu", prefix, (unsigned long)i];
        NSString* path = [[NSBundle mainBundle] pathForResource:name ofType:@"png" inDirectory:@"art"];
        UIImage* image = path ? [UIImage imageWithContentsOfFile:path] : nil;
        if (!image)
            continue;
        [images addObject:image];
        [cgImages addObject:(__bridge id)image.CGImage];
    }
    [self removeAllAnimations];
    _frames = images;
    if (!images.count)
        return;
    CGImageRef first = (__bridge CGImageRef)cgImages[0];
    CGFloat screenScale = [UIScreen mainScreen].scale;
    self.bounds = CGRectMake(0, 0, CGImageGetWidth(first) * pixelScale / screenScale,
        CGImageGetHeight(first) * pixelScale / screenScale);
    self.magnificationFilter = kCAFilterNearest;
    self.minificationFilter = kCAFilterNearest;
    self.contents = cgImages[loop ? 0 : cgImages.count - 1]; // a one-shot ends on its last frame
    if (cgImages.count < 2)
        return;
    CAKeyframeAnimation* play = [CAKeyframeAnimation animationWithKeyPath:@"contents"];
    play.values = cgImages;
    play.calculationMode = kCAAnimationDiscrete;
    play.duration = cgImages.count / fps;
    play.repeatCount = loop ? HUGE_VALF : 1;
    [self addAnimation:play forKey:@"sprite"];
}

@end
