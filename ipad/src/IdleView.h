#import <UIKit/UIKit.h>

#include "screenstate.h"

// The screen shown until a picture arrives: the mascot, what is happening, and how to get connected.
@interface IdleView : UIView
- (void)showState:(xd_screen_state)state;
// The iPad is charging, so a cable is in: ticks the first step.
- (void)setCablePlugged:(BOOL)plugged;
@end
