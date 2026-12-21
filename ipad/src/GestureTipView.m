#import "GestureTipView.h"

#import "SpriteLayer.h"

@implementation GestureTipView

- (instancetype)initWithFrame:(CGRect)frame
{
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = [UIColor colorWithRed:0.227 green:0.165 blue:0.282 alpha:0.94]; // plum
        self.layer.cornerRadius = 16;
        NSArray* tips = @[
            @[ @"gesture-tap", @"Tap", @"click" ], @[ @"gesture-drag", @"Drag", @"move or select" ],
            @[ @"gesture-hold", @"Hold", @"right-click" ]
        ];
        CGFloat column = frame.size.width / tips.count;
        for (NSUInteger i = 0; i < tips.count; i++) {
            SpriteLayer* sprite = [SpriteLayer layer];
            [sprite playPrefix:tips[i][0] count:4 fps:2.5 loop:YES pixelScale:1];
            // Draw the hands light-on-dark: the art has a plum outline, so sit it on a pale card.
            UIView* card = [[UIView alloc]
                initWithFrame:CGRectMake(i * column + 14, 14, column - 28, frame.size.height - 78)];
            card.backgroundColor = [UIColor colorWithRed:0.933 green:0.910 blue:0.980 alpha:1];
            card.layer.cornerRadius = 12;
            sprite.position = CGPointMake(card.bounds.size.width / 2, card.bounds.size.height / 2);
            [card.layer addSublayer:sprite];
            [self addSubview:card];

            UILabel* caption =
                [[UILabel alloc] initWithFrame:CGRectMake(i * column, frame.size.height - 58, column, 50)];
            caption.textAlignment = NSTextAlignmentCenter;
            caption.textColor = [UIColor whiteColor];
            caption.numberOfLines = 2;
            caption.font = [UIFont systemFontOfSize:20];
            caption.text = [NSString stringWithFormat:@"%@\n%@", tips[i][1], tips[i][2]];
            [self addSubview:caption];
        }
    }
    return self;
}

@end
