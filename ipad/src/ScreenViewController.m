#import "ScreenViewController.h"

#import <QuartzCore/QuartzCore.h>

#import "FrameDecoder.h"
#import "GestureTipView.h"
#import "IdleView.h"
#include "gesture.h"
#include "proto.h"
#include "screenstate.h"
#include "touchmap.h"

// The A5X has two cores; two decodes in flight roughly double the frames it can decode per second.
static const NSUInteger kDecodeWorkers = 2;

// usbmux forwards the PC to this loopback port, where Splashtop's XDisplay app also listens.
static const uint16_t kXDisplayPort = 6789;

@implementation ScreenViewController {
    UIView* _screen;
    IdleView* _idle;
    GestureTipView* _tip;
    BOOL _tipShown; // once per launch
    xd_screen _state;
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

    _idle = [[IdleView alloc] initWithFrame:root.bounds];
    [root addSubview:_idle];
    xd_screen_init(&_state);

    self.view = root;
}

- (void)viewDidLoad
{
    [super viewDidLoad];
    CGSize points = [UIScreen mainScreen].bounds.size; // follows the way the iPad is held
    CGFloat scale = [UIScreen mainScreen].scale;
    uint32_t width = (uint32_t)(points.width * scale);
    uint32_t height = (uint32_t)(points.height * scale);

    // Stay awake while open: a sleeping iPad cannot take the PC's connection.
    [UIApplication sharedApplication].idleTimerDisabled = YES;
    UIDevice* device = [UIDevice currentDevice];
    device.batteryMonitoringEnabled = YES; // charging means a cable is in
    [[NSNotificationCenter defaultCenter] addObserver:self
                                             selector:@selector(batteryChanged)
                                                 name:UIDeviceBatteryStateDidChangeNotification
                                               object:nil];
    [self batteryChanged];

    _decodeQueue = dispatch_queue_create("ctml.screen.decode", DISPATCH_QUEUE_CONCURRENT);
    _listener = [[HostListener alloc] initWithPort:kXDisplayPort width:width height:height];
    _listener.delegate = self;
    [_listener start];
}

// iPhones with a home indicator: keep it out of the picture.
- (BOOL)prefersHomeIndicatorAutoHidden
{
    return YES;
}

- (BOOL)prefersStatusBarHidden
{
    return YES;
}

- (UIInterfaceOrientationMask)supportedInterfaceOrientations
{
    return UIInterfaceOrientationMaskAll;
}

// Turned: tell the PC the new size, so it turns its screen for this iPad too.
- (void)viewWillTransitionToSize:(CGSize)size
       withTransitionCoordinator:(id<UIViewControllerTransitionCoordinator>)coordinator
{
    [super viewWillTransitionToSize:size withTransitionCoordinator:coordinator];
    CGFloat scale = [UIScreen mainScreen].scale;
    [_listener setWidth:(uint32_t)(size.width * scale) height:(uint32_t)(size.height * scale)];
}

#pragma mark - HostListenerDelegate (listener thread)

- (void)hostListenerDidListen:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{ [self applyEvent:XD_EV_BOUND]; });
}

- (void)hostListenerDidFailToListen:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{ [self applyEvent:XD_EV_BIND_FAILED]; });
}

- (void)hostListenerDidConnect:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{ [self applyEvent:XD_EV_CONNECT]; });
}

- (void)hostListenerDidDisconnect:(HostListener*)listener
{
    dispatch_async(dispatch_get_main_queue(), ^{
        self->_screen.layer.contents = nil;
        [self applyEvent:XD_EV_DISCONNECT];
    });
}

#pragma mark - Screen state (main thread)

static const NSTimeInterval kLostSeconds = 6;
static const NSTimeInterval kTipSeconds = 7;

- (void)applyEvent:(xd_screen_event_type)event
{
    xd_screen_state before = _state.state;
    if (xd_screen_event(&_state, event) == before)
        return;
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(lostTimeout) object:nil];
    if (_state.state == XD_SCREEN_STREAMING) {
        [UIView animateWithDuration:0.3
            animations:^{ self->_idle.alpha = 0; }
            completion:^(BOOL done) { self->_idle.hidden = self->_state.state == XD_SCREEN_STREAMING; }];
        [self showTipOnce];
        return;
    }
    _idle.hidden = NO;
    _idle.alpha = 1;
    [_idle showState:_state.state];
    if (_state.state == XD_SCREEN_LOST)
        [self performSelector:@selector(lostTimeout) withObject:nil afterDelay:kLostSeconds];
}

- (void)lostTimeout
{
    [self applyEvent:XD_EV_LOST_TIMEOUT];
}

- (void)batteryChanged
{
    UIDeviceBatteryState state = [UIDevice currentDevice].batteryState;
    [_idle setCablePlugged:state == UIDeviceBatteryStateCharging || state == UIDeviceBatteryStateFull];
}

- (void)showTipOnce
{
    if (_tipShown)
        return;
    _tipShown = YES;
    CGSize view = self.view.bounds.size;
    CGFloat scale = MIN(1, (view.width - 32) / 760); // smaller on a phone
    _tip = [[GestureTipView alloc] initWithFrame:CGRectMake(0, 0, 760, 250)];
    _tip.transform = CGAffineTransformMakeScale(scale, scale);
    _tip.center = CGPointMake(view.width / 2, view.height - 40 - 125 * scale);
    [self.view addSubview:_tip];
    [self performSelector:@selector(hideTip) withObject:nil afterDelay:kTipSeconds];
}

- (void)hideTip
{
    GestureTipView* tip = _tip;
    _tip = nil;
    [UIView animateWithDuration:0.3
        animations:^{ tip.alpha = 0; }
        completion:^(BOOL done) { [tip removeFromSuperview]; }];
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
    CGImageRelease(image);
    [self applyEvent:XD_EV_FRAME];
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
    if (_tip) {
        [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(hideTip) object:nil];
        [self hideTip];
    }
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
