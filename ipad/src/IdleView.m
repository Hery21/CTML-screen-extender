#import "IdleView.h"

#import "SpriteLayer.h"

static const NSTimeInterval kHelpDelaySeconds = 20;
static NSString* const kDownloadURL = @"https://github.com/Hery21/CTML-screen-extender/releases/latest";

static UIColor* Plum(void) { return [UIColor colorWithRed:0.227 green:0.165 blue:0.282 alpha:1]; }
static UIColor* Soft(void) { return [UIColor colorWithRed:0.42 green:0.357 blue:0.482 alpha:1]; }

static UILabel* Label(CGFloat size, BOOL bold, UIColor* color)
{
    UILabel* label = [UILabel new];
    label.font = bold ? [UIFont boldSystemFontOfSize:size] : [UIFont systemFontOfSize:size];
    label.textColor = color;
    label.numberOfLines = 0;
    label.backgroundColor = [UIColor clearColor];
    return label;
}

// The URL as a QR code, enlarged without smoothing so the squares stay sharp.
static UIImage* QRCode(NSString* text)
{
    CIFilter* filter = [CIFilter filterWithName:@"CIQRCodeGenerator"];
    [filter setValue:[text dataUsingEncoding:NSUTF8StringEncoding] forKey:@"inputMessage"];
    [filter setValue:@"M" forKey:@"inputCorrectionLevel"];
    CIImage* small = filter.outputImage;
    if (!small)
        return nil;
    CIImage* big = [small imageByApplyingTransform:CGAffineTransformMakeScale(8, 8)];
    CIContext* context = [CIContext contextWithOptions:nil];
    CGImageRef cg = [context createCGImage:big fromRect:big.extent];
    UIImage* image = [UIImage imageWithCGImage:cg];
    CGImageRelease(cg);
    return image;
}

@implementation IdleView {
    SpriteLayer* _mascot;
    UILabel* _title;
    UILabel* _subtitle;
    NSArray* _steps; // three UILabels
    UILabel* _help;
    UIView* _canvas; // laid out at the iPad's size, then scaled to fit smaller screens such as an iPhone
    UIImageView* _wordmark;
    UIImageView* _qr;
    UILabel* _qrCaption;
    UILabel* _version;
    BOOL _cablePlugged;
    xd_screen_state _state;
}

- (instancetype)initWithFrame:(CGRect)frame
{
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = [UIColor colorWithRed:0.933 green:0.910 blue:0.980 alpha:1];
        self.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        _canvas = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 1024, 768)];
        [self addSubview:_canvas];

        NSString* path = [[NSBundle mainBundle] pathForResource:@"wordmark" ofType:@"png" inDirectory:@"art"];
        _wordmark = [[UIImageView alloc] initWithImage:[UIImage imageWithContentsOfFile:path]];
        _wordmark.layer.magnificationFilter = kCAFilterNearest;
        _wordmark.frame = CGRectMake(48, 36, 612 / 2.0, 116 / 2.0);
        [_canvas addSubview:_wordmark];

        _mascot = [SpriteLayer layer];
        [_canvas.layer addSublayer:_mascot];

        _title = Label(40, YES, Plum());
        _subtitle = Label(24, NO, Soft());
        _help = Label(19, NO, Soft());
        NSMutableArray* steps = [NSMutableArray array];
        for (int i = 0; i < 3; i++) {
            UILabel* step = Label(24, NO, Plum());
            [steps addObject:step];
            [_canvas addSubview:step];
        }
        _steps = steps;
        for (UIView* v in @[ _title, _subtitle, _help ])
            [_canvas addSubview:v];

        _qr = [[UIImageView alloc] initWithImage:QRCode(kDownloadURL)];
        _qr.layer.magnificationFilter = kCAFilterNearest;
        [_canvas addSubview:_qr];
        _qrCaption = Label(18, NO, Soft());
        _qrCaption.text
            = @"No CTML on your PC yet?\nScan this code, or open\ngithub.com/Hery21/CTML-screen-extender";
        [_canvas addSubview:_qrCaption];

        _version = Label(14, NO, Soft());
        _version.textAlignment = NSTextAlignmentRight;
        _version.text =
            [NSString stringWithFormat:@"CTML %@",
                      [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleShortVersionString"]];
        [_canvas addSubview:_version];

        _state = (xd_screen_state)-1;
        [self showState:XD_SCREEN_WAITING];
    }
    return self;
}

// Landscape puts the mascot on the left and the words on the right; portrait stacks them.
- (void)layoutSubviews
{
    [super layoutSubviews];
    CGSize screen = self.bounds.size;
    BOOL landscape = screen.width > screen.height;
    CGSize size = landscape ? CGSizeMake(1024, 768) : CGSizeMake(768, 1024); // the canvas
    CGFloat scale = MIN(1, MIN(screen.width / size.width, screen.height / size.height));
    _canvas.transform = CGAffineTransformIdentity;
    _canvas.bounds = CGRectMake(0, 0, size.width, size.height);
    _canvas.center = CGPointMake(screen.width / 2, screen.height / 2);
    _canvas.transform = CGAffineTransformMakeScale(scale, scale);
    CGFloat x = landscape ? 540 : 48, width = size.width - x - 48;
    CGFloat top = landscape ? 190 : 420;

    [CATransaction begin];
    [CATransaction setDisableActions:YES];
    _mascot.position = landscape ? CGPointMake(260, 380) : CGPointMake(size.width / 2, 290);
    [CATransaction commit];

    _title.frame = CGRectMake(x, top, width, 100);
    [_title sizeToFit];
    _title.frame = CGRectMake(x, top, width, MAX(_title.frame.size.height, 50));
    CGFloat y = CGRectGetMaxY(_title.frame) + 8;
    _subtitle.frame = CGRectMake(x, y, width, 70);
    [_subtitle sizeToFit];
    y = MAX(CGRectGetMaxY(_subtitle.frame), top + 110) + 28;
    for (UILabel* step in _steps) {
        step.frame = CGRectMake(x, y, width, 60);
        [step sizeToFit];
        y = CGRectGetMaxY(step.frame) + 18;
    }
    _help.frame = CGRectMake(x, y + 10, width, 90); // below the last step, wherever that ended up
    [_help sizeToFit];

    _qr.frame = CGRectMake(48, size.height - 180, 128, 128);
    _qrCaption.frame = CGRectMake(192, size.height - 172, size.width - 240, 112);
    _version.frame = CGRectMake(size.width - 324, size.height - 42, 276, 20);
}

- (void)showState:(xd_screen_state)state
{
    if (state == _state)
        return;
    _state = state;
    [NSObject cancelPreviousPerformRequestsWithTarget:self selector:@selector(showHelp) object:nil];
    _help.hidden = YES;
    BOOL steps = state == XD_SCREEN_WAITING;
    for (UILabel* step in _steps)
        step.hidden = !steps;
    switch (state) {
    case XD_SCREEN_WAITING:
        [_mascot playPrefix:@"mascot-idle" count:4 fps:2 loop:YES pixelScale:3];
        _title.text = @"Waiting for your PC";
        _subtitle.text = @"Follow these steps:";
        [self updateSteps];
        [self performSelector:@selector(showHelp) withObject:nil afterDelay:kHelpDelaySeconds];
        break;
    case XD_SCREEN_CONNECTED:
    case XD_SCREEN_STREAMING:
        [_mascot playPrefix:@"mascot-ok" count:2 fps:1.5 loop:YES pixelScale:3];
        _title.text = @"Connected";
        _subtitle.text = @"Getting the picture…";
        break;
    case XD_SCREEN_LOST:
        [_mascot playPrefix:@"mascot-lost" count:2 fps:1.5 loop:YES pixelScale:3];
        _title.text = @"Lost the PC";
        _subtitle.text = @"Waiting for it to come back…";
        break;
    case XD_SCREEN_PORT_BUSY:
        [_mascot playPrefix:@"mascot-busy" count:1 fps:1 loop:NO pixelScale:3];
        _title.text = @"Another app is using the connection";
        _subtitle.text = @"Close the other screen app, then open CTML again.";
        break;
    }
    [self setNeedsLayout];
}

- (void)setCablePlugged:(BOOL)plugged
{
    _cablePlugged = plugged;
    [self updateSteps];
}

- (void)updateSteps
{
    NSArray* text = @[
        @"Plug this iPad into your PC with a data cable.", @"Start CTML on the PC. If asked, tap Trust here.",
        @"Your extra screen appears here by itself."
    ];
    for (NSUInteger i = 0; i < _steps.count; i++) {
        NSString* mark
            = (i == 0 && _cablePlugged) ? @"✓" : [NSString stringWithFormat:@"%lu", (unsigned long)i + 1];
        ((UILabel*)_steps[i]).text = [NSString stringWithFormat:@"%@   %@", mark, text[i]];
    }
    [self setNeedsLayout];
}

- (void)showHelp
{
    _help.text = @"Still nothing? Use a data cable, not a charge-only one, and unlock this iPad.";
    _help.hidden = NO;
    [self setNeedsLayout];
}

@end
