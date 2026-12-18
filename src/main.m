// CTML Screen: shows a CTML host's desktop on an iPad 3 (armv7, iOS 9) over USB, in place of
// Splashtop's XDisplay app. See AGENTS.md and docs/protocol.md.
#import <UIKit/UIKit.h>

#import "AppDelegate.h"

int main(int argc, char* argv[])
{
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}
