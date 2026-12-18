#import "HostListener.h"

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <unistd.h>

#include "proto.h"

// Hosts send a frame or a probe at least once a second; this much silence means the host is gone.
static const time_t kReceiveTimeoutSeconds = 10;

static int FdReadExact(void* ctx, void* buf, size_t n)
{
    int fd = *(int*)ctx;
    for (size_t got = 0; got < n;) {
        ssize_t r = recv(fd, (char*)buf + got, n - got, 0);
        if (r < 0 && errno == EINTR)
            continue;
        if (r <= 0)
            return -1;
        got += (size_t)r;
    }
    return 0;
}

static int FdWriteAll(void* ctx, const void* buf, size_t n)
{
    int fd = *(int*)ctx;
    for (size_t sent = 0; sent < n;) {
        ssize_t r = send(fd, (const char*)buf + sent, n - sent, 0);
        if (r < 0 && errno == EINTR)
            continue;
        if (r <= 0)
            return -1;
        sent += (size_t)r;
    }
    return 0;
}

@implementation HostListener {
    uint16_t _port;
    uint32_t _width;
    uint32_t _height;
}

static void OnFrame(void* ctx, const uint8_t* jpeg, size_t n)
{
    @autoreleasepool { // xd_serve runs for the whole connection, so drain per frame
        HostListener* listener = (__bridge HostListener*)ctx;
        [listener.delegate hostListener:listener didReceiveFrame:[NSData dataWithBytes:jpeg length:n]];
    }
}

- (instancetype)initWithPort:(uint16_t)port width:(uint32_t)width height:(uint32_t)height
{
    if ((self = [super init])) {
        _port = port;
        _width = width;
        _height = height;
    }
    return self;
}

- (void)start
{
    [NSThread detachNewThreadSelector:@selector(run) toTarget:self withObject:nil];
}

// iOS can invalidate the listening socket while the app is in the background; accept() then
// fails and the listener is recreated.
- (void)run
{
    for (;;) {
        @autoreleasepool {
            int listenFd = [self openListener];
            if (listenFd < 0) {
                sleep(1);
                continue;
            }
            for (int fd; (fd = accept(listenFd, NULL, NULL)) >= 0;) {
                [self serveConnection:fd];
                close(fd);
            }
            close(listenFd);
            sleep(1);
        }
    }
}

- (int)openListener
{
    int one = 1;
    struct sockaddr_in addr = { 0 };
    addr.sin_len = sizeof addr;
    addr.sin_family = AF_INET;
    addr.sin_port = htons(_port);
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0)
        return -1;
    if (setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one) || bind(fd, (struct sockaddr*)&addr, sizeof addr)
        || listen(fd, 4)) {
        close(fd);
        return -1;
    }
    return fd;
}

- (void)serveConnection:(int)fd
{
    int one = 1;
    struct timeval timeout = { kReceiveTimeoutSeconds, 0 };
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);

    [self.delegate hostListenerDidConnect:self];
    xd_io io = { FdReadExact, FdWriteAll, &fd };
    xd_serve(&io, _width, _height, OnFrame, (__bridge void*)self);
    [self.delegate hostListenerDidDisconnect:self];
}

@end
