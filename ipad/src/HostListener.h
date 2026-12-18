#import <Foundation/Foundation.h>

@class HostListener;

// Called on the listener's own thread, never the main thread.
@protocol HostListenerDelegate <NSObject>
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
@end
