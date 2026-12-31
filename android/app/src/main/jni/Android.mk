LOCAL_PATH := $(call my-dir)
include $(CLEAR_VARS)
LOCAL_MODULE := chaos
LOCAL_SRC_FILES := glfw.c jvm.c
LOCAL_CFLAGS := -std=gnu11 -O2 -Wall -Wextra -Wno-unused-parameter
LOCAL_LDLIBS := -landroid -llog -ldl
LOCAL_LDFLAGS := -Wl,-z,max-page-size=16384
include $(BUILD_SHARED_LIBRARY)
