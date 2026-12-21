#import <Foundation/Foundation.h>

@class HostListener;

// Called on the listener's own thread, never the main thread.
@protocol HostListenerDelegate <NSObject>
- (void)hostListenerDidListen:(HostListener*)listener;
- (void)hostListenerDidFailToListen:(HostListener*)listener; // the port is taken; retried every second
- (void)hostListenerDidConnect:(HostListener*)listener;
- (void)hostListener:(HostListener*)listener didReceiveFrame:(NSData*)jpeg;
- (void)hostListenerDidDisconnect:(HostListener*)listener;
@end

// Accepts one host at a time on 127.0.0.1:port (usbmux forwards the PC's connection there)
// and serves the XDisplay protocol, forever, on a background thread.
@interface HostListener : NSObject
- (instancetype)initWithPort:(uint16_t)port width:(uint32_t)width height:(uint32_t)height;
@property (nonatomic, weak) id<HostListenerDelegate> delegate;
- (void)start;
// The screen's size in pixels changed (the device was turned). Handshakes report it from now on, and a
// connected host is told straight away.
- (void)setWidth:(uint32_t)width height:(uint32_t)height;
// The screen's size in pixels changed (the device was turned). Handshakes report it from now on, and a
// connected host is told straight away.
- (void)setWidth:(uint32_t)width height:(uint32_t)height;
// Tells the host about the pointer: XD_POINTER_DOWN, _UP or _MOVE, at x, y pixels of the streamed
// screen. Safe from any thread; does nothing while no host is connected.
- (void)sendPointerEvent:(uint32_t)event x:(int32_t)x y:(int32_t)y;
@end
