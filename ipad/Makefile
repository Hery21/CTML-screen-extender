# `make IPHONE=1` builds the 64-bit iPhone version (see build-ipa.sh --iphone).
ifeq ($(IPHONE),1)
TARGET := iphone:clang:16.5:14.0
ARCHS := arm64
else
TARGET := iphone:clang:9.3:9.0
ARCHS := armv7
endif

include $(THEOS)/makefiles/common.mk

APPLICATION_NAME = CTMLScreen
CTMLScreen_FILES = $(wildcard src/*.m) src/proto.c src/touchmap.c src/gesture.c src/screenstate.c
CTMLScreen_FRAMEWORKS = UIKit QuartzCore CoreGraphics ImageIO CoreImage
CTMLScreen_CFLAGS = -fobjc-arc -Wall -Werror

include $(THEOS_MAKE_PATH)/application.mk

# Jailbreak install: refresh SpringBoard's app list so the new icon appears.
after-install::
	install.exec "uicache"
