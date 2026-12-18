// CTML Screen: shows a CTML host's desktop on an iPad 3 (armv7, iOS 9) over USB.
// The host reaches this app through usbmux on 127.0.0.1:6789, like Splashtop's XDisplay app.
// Faster than the original: JPEGs are decoded off the main thread and stale frames are dropped.
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import <ImageIO/ImageIO.h>
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <unistd.h>
#include "proto.h"

static const uint16_t kPort = 6789;

static int FdReadExact(void *ctx, void *buf, size_t n)
{
    int fd = *(int *)ctx;
    for (size_t got = 0; got < n;) {
        ssize_t r = recv(fd, (char *)buf + got, n - got, 0);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) return -1;  // closed, error, or the 10 s receive timeout
        got += (size_t)r;
    }
    return 0;
}

static int FdWriteAll(void *ctx, const void *buf, size_t n)
{
    int fd = *(int *)ctx;
    for (size_t sent = 0; sent < n;) {
        ssize_t r = send(fd, (const char *)buf + sent, n - sent, 0);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) return -1;
        sent += (size_t)r;
    }
    return 0;
}

// Decodes fully here, on the caller's thread, so the main thread only swaps a layer's contents.
static CGImageRef CreateDecodedImage(NSData *jpeg)
{
    CGImageSourceRef src = CGImageSourceCreateWithData((__bridge CFDataRef)jpeg, NULL);
    if (!src) return NULL;
    CGImageRef lazy = CGImageSourceCreateImageAtIndex(src, 0, NULL);
    CFRelease(src);
    if (!lazy) return NULL;
    size_t w = CGImageGetWidth(lazy), h = CGImageGetHeight(lazy);
    CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
    // BGRA premultiplied: the layout Core Animation uploads without converting.
    CGContextRef ctx = CGBitmapContextCreate(NULL, w, h, 8, 0, rgb,
        kCGBitmapByteOrder32Little | (CGBitmapInfo)kCGImageAlphaNoneSkipFirst);
    CGColorSpaceRelease(rgb);
    CGImageRef decoded = NULL;
    if (ctx) {
        CGContextSetBlendMode(ctx, kCGBlendModeCopy);
        CGContextDrawImage(ctx, CGRectMake(0, 0, w, h), lazy);
        decoded = CGBitmapContextCreateImage(ctx);
        CGContextRelease(ctx);
    }
    CGImageRelease(lazy);
    return decoded;
}

@interface ScreenController : UIViewController
@end

@implementation ScreenController {
    UIView *_screen;
    UILabel *_status;
    dispatch_queue_t _decodeQueue;
    NSData *_pending;  // newest undecoded frame; guarded by @synchronized(self)
    BOOL _decoding;
    uint32_t _width, _height;
}

static void OnFrame(void *ctx, const uint8_t *jpeg, size_t n)
{
    @autoreleasepool {  // xd_serve runs for the whole connection; drain per frame
        [(__bridge ScreenController *)ctx gotFrame:[NSData dataWithBytes:jpeg length:n]];
    }
}

- (void)loadView
{
    UIView *root = [UIView new];
    root.backgroundColor = [UIColor blackColor];
    _screen = [[UIView alloc] initWithFrame:root.bounds];
    _screen.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _screen.layer.contentsGravity = kCAGravityResizeAspect;
    [root addSubview:_screen];
    _status = [[UILabel alloc] initWithFrame:root.bounds];
    _status.autoresizingMask = _screen.autoresizingMask;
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
    // The app is landscape only; report the screen in pixels, long side first.
    CGRect b = [UIScreen mainScreen].bounds;
    CGFloat s = [UIScreen mainScreen].scale;
    _width = (uint32_t)(MAX(b.size.width, b.size.height) * s);
    _height = (uint32_t)(MIN(b.size.width, b.size.height) * s);
    _decodeQueue = dispatch_queue_create("ctml.decode", DISPATCH_QUEUE_SERIAL);
    [NSThread detachNewThreadSelector:@selector(serve) toTarget:self withObject:nil];
}

- (BOOL)prefersStatusBarHidden { return YES; }
- (UIInterfaceOrientationMask)supportedInterfaceOrientations { return UIInterfaceOrientationMaskLandscape; }

- (void)setConnected:(BOOL)connected
{
    dispatch_async(dispatch_get_main_queue(), ^{
        [UIApplication sharedApplication].idleTimerDisabled = connected;
        if (!connected) {
            self->_screen.layer.contents = nil;
            self->_status.text = @"Waiting for the PC…";
            self->_status.hidden = NO;
        } else {
            self->_status.text = @"Connected";
        }
    });
}

// Network thread: keep only the newest frame; start the decoder if it is idle.
- (void)gotFrame:(NSData *)jpeg
{
    BOOL start;
    @synchronized (self) {
        _pending = jpeg;
        start = !_decoding;
        _decoding = YES;
    }
    if (start) dispatch_async(_decodeQueue, ^{ [self decodeLoop]; });
}

- (void)decodeLoop
{
    for (;;) @autoreleasepool {
        NSData *jpeg;
        @synchronized (self) {
            jpeg = _pending;
            _pending = nil;
            if (!jpeg) { _decoding = NO; return; }
        }
        CGImageRef img = CreateDecodedImage(jpeg);
        if (!img) continue;
        // sync: at most one frame waits for the main thread, so a slow screen drops frames instead of lagging
        dispatch_sync(dispatch_get_main_queue(), ^{
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            self->_screen.layer.contents = (__bridge id)img;
            [CATransaction commit];
            self->_status.hidden = YES;
        });
        CGImageRelease(img);
    }
}

// Listens forever. iOS can invalidate the listening socket while the app is in the
// background; accept() then fails and the listener is recreated.
- (void)serve
{
    for (;;) {
        @autoreleasepool {
            int one = 1;
            int ls = socket(AF_INET, SOCK_STREAM, 0);
            struct sockaddr_in a = { 0 };
            a.sin_len = sizeof a;
            a.sin_family = AF_INET;
            a.sin_port = htons(kPort);
            a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            if (ls < 0 || setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one) ||
                bind(ls, (struct sockaddr *)&a, sizeof a) || listen(ls, 4)) {
                if (ls >= 0) close(ls);
                sleep(1);
                continue;
            }
            for (;;) {
                int fd = accept(ls, NULL, NULL);
                if (fd < 0) break;
                struct timeval tv = { 10, 0 };  // hosts send at least one frame or probe per second
                setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
                setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
                setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
                [self setConnected:YES];
                xd_io io = { FdReadExact, FdWriteAll, &fd };
                xd_serve(&io, _width, _height, OnFrame, (__bridge void *)self);
                close(fd);
                [self setConnected:NO];
            }
            close(ls);
            sleep(1);
        }
    }
}
@end

@interface AppDelegate : UIResponder <UIApplicationDelegate>
@property (nonatomic, strong) UIWindow *window;
@end

@implementation AppDelegate
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)opts
{
    self.window = [[UIWindow alloc] initWithFrame:[UIScreen mainScreen].bounds];
    self.window.rootViewController = [ScreenController new];
    [self.window makeKeyAndVisible];
    return YES;
}
@end

int main(int argc, char *argv[])
{
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}
