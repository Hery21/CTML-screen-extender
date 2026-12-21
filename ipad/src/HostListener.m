#import "HostListener.h"

#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <sys/socket.h>
#include <unistd.h>

#include "proto.h"

// Hosts send a frame or a probe at least once a second; this much silence means the host is gone.
static const time_t kReceiveTimeoutSeconds = 10;

// xd_serve replies on its thread while touches are sent from the main thread, so writes are serialised.
typedef struct {
    int fd;
    pthread_mutex_t writeLock;
} Connection;

static int FdReadExact(void* ctx, void* buf, size_t n)
{
    int fd = ((Connection*)ctx)->fd;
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
    Connection* c = ctx;
    int result = 0;
    pthread_mutex_lock(&c->writeLock);
    for (size_t sent = 0; sent < n && !result;) {
        ssize_t r = send(c->fd, (const char*)buf + sent, n - sent, 0);
        if (r < 0 && errno == EINTR)
            continue;
        if (r <= 0)
            result = -1;
        else
            sent += (size_t)r;
    }
    pthread_mutex_unlock(&c->writeLock);
    return result;
}

@implementation HostListener {
    uint16_t _port;
    uint32_t _width;
    uint32_t _height;
    xd_io* _io; // the live connection, or NULL; guarded by @synchronized (self)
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
                [self.delegate hostListenerDidFailToListen:self];
                sleep(1);
                continue;
            }
            [self.delegate hostListenerDidListen:self];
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
    if (setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one)
        || bind(fd, (struct sockaddr*)&addr, sizeof addr) || listen(fd, 4)) {
        close(fd);
        return -1;
    }
    return fd;
}

- (void)serveConnection:(int)fd
{
    int one = 1;
    struct timeval timeout = { kReceiveTimeoutSeconds, 0 };
    struct timeval sendTimeout = { 2, 0 }; // a touch is sent from the main thread: never block it long
    setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &sendTimeout, sizeof sendTimeout);
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);

    [self.delegate hostListenerDidConnect:self];
    Connection connection = { .fd = fd };
    pthread_mutex_init(&connection.writeLock, NULL);
    xd_io io = { .read_exact = FdReadExact, .write_all = FdWriteAll, .ctx = &connection };
    @synchronized(self) {
        io.width = _width;
        io.height = _height;
        _io = &io;
    }
    xd_serve(&io, OnFrame, (__bridge void*)self);
    @synchronized(self) {
        _io = NULL;
    }
    pthread_mutex_destroy(&connection.writeLock);
    [self.delegate hostListenerDidDisconnect:self];
}

- (void)setWidth:(uint32_t)width height:(uint32_t)height
{
    @synchronized(self) {
        _width = width;
        _height = height;
        if (_io) {
            _io->width = width;
            _io->height = height;
            xd_send_event(_io, XD_RESOLUTION, (int32_t)width, (int32_t)height);
        }
    }
}

- (void)sendPointerEvent:(uint32_t)event x:(int32_t)x y:(int32_t)y
{
    @synchronized(self) {
        if (_io)
            xd_send_event(_io, event, x, y);
    }
}

@end
