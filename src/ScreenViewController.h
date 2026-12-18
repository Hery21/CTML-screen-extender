#import <UIKit/UIKit.h>

#import "HostListener.h"

// Shows the host's newest frame full screen, or a status line while no host is connected.
@interface ScreenViewController : UIViewController <HostListenerDelegate>
@end
