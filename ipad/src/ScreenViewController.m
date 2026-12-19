#import "ScreenViewController.h"

#import <QuartzCore/QuartzCore.h>

#import "FrameDecoder.h"
#include "gesture.h"
#include "proto.h"
#include "touchmap.h"

// The A5X has two cores; two decodes in flight roughly double the frames it can decode per second.
static const NSUInteger kDecodeWorkers = 2;

// usbmux forwards the PC to this loopback port, where Splashtop's XDisplay app also listens.
static const uint16_t kXDisplayPort = 6789;

@implementation ScreenViewController {
    UIView* _screen;
    UILabel* _status;
    HostListener* _listener;
    dispatch_queue_t _decodeQueue;
    NSData* _pendingFrame; // newest undecoded frame; guarded by @synchronized (self)
    NSUInteger _pendingSeq; // sequence number of _pendingFrame
    NSUInteger _nextSeq;
    NSUInteger _newestDecodedSeq; // frames older than this are discarded after decoding
    NSUInteger _workers; // running decode loops, at most kDecodeWorkers
    CGImageRef _readyImage; // newest decoded frame awaiting the main thread; guarded by @synchronized (self)
    BOOL _commitScheduled;
    CGSize _imageSize; // pixels of the frame on screen; main thread
    UITouch* _activeTouch; // the one finger that drives the pointer
    xd_gesture _gesture;
}

- (void)loadView
{
    UIView* root = [UIView new];
    root.backgroundColor = [UIColor blackColor];
    UIViewAutoresizing fill = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;

    _screen = [[UIView alloc] initWithFrame:root.bounds];
    _screen.autoresizingMask = fill;
    _screen.layer.contentsGravity = kCAGravityResizeAspect;
    [root addSubview:_screen];

    _status = [[UILabel alloc] initWithFrame:root.bounds];
    _status.autoresizingMask = fill;
    _status.textAlignment = NSTextAlignmentCenter;
    _status.textColor = [UIColor lightGrayColor];
    _status.font = [UIFont systemFontOfSize:28];
    _status.text = @"Waiting for the PC…";
    [root addSubview:_status];

    self.view = root;
}

- (void)viewDidLoad
{
    [super viewDidLoad];
    // Landscape only, so report the screen in pixels with the long side as the width.
    CGSize points = [UIScreen mainScreen].bounds.size;
    CGFloat scale = [UIScreen mainScreen].scale;
    uint32_t width = (uint32_t)(MAX(points.width, points.height) * scale);
    uint32_t height = (uint32_t)(MIN(points.width, points.height) * scale);

    _decodeQueue = dispatch_queue_create("ctml.screen.decode", DISPATCH_QUEUE_CONCURRENT);
    _listener = [[HostListener alloc] initWithPort:kXDisplayPort width:width height:height];
    _listener.delegate = self;
    [_listener start];
}

- (BOOL)prefersStatusBarHidden
{
    return YES;
}

- (UIInterfaceOrientationMask)supportedInterfaceOrientations
{
    return UIInterfaceOrientationMaskLandscape;
}

#pragma mark - HostListenerDelegate (listener thread)

- (void)hostListenerDidConnect:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [UIApplication sharedApplication].idleTimerDisabled = YES;
        self->_status.text = @"Connected";
    });
}

- (void)hostListenerDidDisconnect:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [UIApplication sharedApplication].idleTimerDisabled = NO;
        self->_screen.layer.contents = nil;
        self->_status.text = @"Waiting for the PC…";
        self->_status.hidden = NO;
    });
}

// Keep only the newest frame; start the decoder if it is idle.
- (void)hostListener:(HostListener*)listener didReceiveFrame:(NSData*)jpeg
{
    BOOL startDecoder;
    @synchronized(self) {
        _pendingFrame = jpeg;
        _pendingSeq = ++_nextSeq;
        startDecoder = _workers < kDecodeWorkers;
        if (startDecoder)
            _workers++;
    }
    if (startDecoder)
        dispatch_async(_decodeQueue, ^{ [self decodePendingFrames]; });
}

#pragma mark - Decode queue

- (void)decodePendingFrames
{
    for (;;) {
        @autoreleasepool {
            NSData* jpeg;
            NSUInteger seq;
            @synchronized(self) {
                jpeg = _pendingFrame;
                seq = _pendingSeq;
                _pendingFrame = nil;
                if (!jpeg) {
                    _workers--;
                    return;
                }
            }
            CGImageRef image = FrameDecoderCreateImage(jpeg);
            if (!image)
                continue;
            // Hand over without waiting, so the next frame decodes while the main thread commits
            // this one; a frame the main thread has not taken yet is replaced by the newer one.
            BOOL schedule;
            @synchronized(self) {
                if (seq < _newestDecodedSeq) { // the other worker finished a newer frame first
                    CGImageRelease(image);
                    continue;
                }
                _newestDecodedSeq = seq;
                CGImageRelease(_readyImage);
                _readyImage = image;
                schedule = !_commitScheduled;
                _commitScheduled = YES;
            }
            if (schedule)
                dispatch_async(dispatch_get_main_queue(), ^{ [self commitReadyImage]; });
        }
    }
}

#pragma mark - Main thread

- (void)commitReadyImage
{
    CGImageRef image;
    @synchronized(self) {
        image = _readyImage;
        _readyImage = NULL;
        _commitScheduled = NO;
    }
    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _screen.layer.contents = (__bridge id)image;
    _imageSize = CGSizeMake(CGImageGetWidth(image), CGImageGetHeight(image));
    [CATransaction commit];
    _status.hidden = YES;
    CGImageRelease(image);
}

#pragma mark - Touch (main thread)

// How long a finger must stay put to count as a right click.
static const NSTimeInterval kHoldSeconds = 0.5;

// One finger acts as the mouse; xd_gesture decides what it means.
- (void)sendActions:(const xd_pointer_action*)actions count:(int)count
{
    for (int i = 0; i < count; i++)
        [_listener sendPointerEvent:actions[i].event x:actions[i].x y:actions[i].y];
}

- (void)mapTouch:(UITouch*)touch toX:(int32_t*)x y:(int32_t*)y
{
    CGPoint p = [touch locationInView:_screen];
    CGSize view = _screen.bounds.size;
    xd_map_touch(view.width, view.height, _imageSize.width, _imageSize.height, p.x, p.y, x, y);
}

- (void)holdTimerFired
{
    xd_pointer_action out[XD_GESTURE_MAX_ACTIONS];
    [self sendActions:out count:xd_gesture_hold(&_gesture, out)];
}

- (void)touchesBegan:(NSSet*)touches withEvent:(UIEvent*)event
{
    if (_activeTouch)
        return;
    _activeTouch = [touches anyObject];
    int32_t x, y;
    [self mapTouch:_activeTouch toX:&x y:&y];
    xd_pointer_action out[XD_GESTURE_MAX_ACTIONS];
    xd_gesture_init(&_gesture);
    [self sendActions:out count:xd_gesture_begin(&_gesture, x, y, out)];
    [self performSelector:@selector(holdTimerFired) withObject:nil afterDelay:kHoldSeconds];
}

- (void)touchesMoved:(NSSet*)touches withEvent:(UIEvent*)event
{
    if (![touches containsObject:_activeTouch])
        return;
    int32_t x, y;
    [self mapTouch:_activeTouch toX:&x y:&y];
    xd_pointer_action out[XD_GESTURE_MAX_ACTIONS];
    [self sendActions:out count:xd_gesture_move(&_gesture, x, y, out)];
}

- (void)finishTouch:(NSSet*)touches cancelled:(BOOL)cancelled
{
    if (![touches containsObject:_activeTouch])
        return;
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(holdTimerFired) object:nil];
    int32_t x, y;
    [self mapTouch:_activeTouch toX:&x y:&y];
    xd_pointer_action out[XD_GESTURE_MAX_ACTIONS];
    int n = cancelled ? xd_gesture_cancel(&_gesture, x, y, out) : xd_gesture_end(&_gesture, x, y, out);
    [self sendActions:out count:n];
    _activeTouch = nil;
}

- (void)touchesEnded:(NSSet*)touches withEvent:(UIEvent*)event
{
    [self finishTouch:touches cancelled:NO];
}

- (void)touchesCancelled:(NSSet*)touches withEvent:(UIEvent*)event
{
    [self finishTouch:touches cancelled:YES];
}

@end
