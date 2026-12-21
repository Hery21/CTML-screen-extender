#import <QuartzCore/QuartzCore.h>

// A layer that plays a frame-by-frame pixel-art animation from art/<prefix>-0.png, -1.png, ...
// Frames are scaled up by whole numbers with nearest-neighbour, so the pixels stay square.
@interface SpriteLayer : CALayer
// pixelScale: device pixels per source pixel. Sizes the layer from the first frame.
- (void)playPrefix:(NSString*)prefix
             count:(NSUInteger)count
               fps:(double)fps
              loop:(BOOL)loop
        pixelScale:(CGFloat)pixelScale;
@end
