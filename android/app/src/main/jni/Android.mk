LOCAL_PATH := $(call my-dir)

# a liblwjgl da 3.4.1 com outro nome (preparar_pecas.py), completada pelas pontes que a 3.4.3 usa
include $(CLEAR_VARS)
LOCAL_MODULE := chaoslwjgl
LOCAL_SRC_FILES := pontes.c
LOCAL_CFLAGS := -std=gnu11 -O2 -Wall
LOCAL_LDFLAGS := -Wl,-z,max-page-size=16384 -Wl,--no-as-needed \
        -L$(LOCAL_PATH)/../../../pecas/$(TARGET_ARCH_ABI)/lib/$(TARGET_ARCH_ABI) -llwjgm
include $(BUILD_SHARED_LIBRARY)

# a libshaderc e o que falta nela para a 26.4
include $(CLEAR_VARS)
LOCAL_MODULE := chaosspv
LOCAL_SRC_FILES := spv.c
LOCAL_CFLAGS := -std=gnu11 -O2 -Wall
LOCAL_LDFLAGS := -Wl,-z,max-page-size=16384 -Wl,--no-as-needed \
        -L$(LOCAL_PATH)/../../../pecas/$(TARGET_ARCH_ABI)/lib/$(TARGET_ARCH_ABI) -lshaderc_shared
include $(BUILD_SHARED_LIBRARY)

include $(CLEAR_VARS)
LOCAL_MODULE := chaos
LOCAL_SRC_FILES := glfw.c jvm.c pilha.c sdl_vazio.c
LOCAL_CFLAGS := -std=gnu11 -O2 -Wall -Wextra -Wno-unused-parameter
LOCAL_LDLIBS := -landroid -llog -ldl
LOCAL_LDFLAGS := -Wl,-z,max-page-size=16384
include $(BUILD_SHARED_LIBRARY)

# a LWJGL 2 imitada só confere se esta biblioteca existe
include $(CLEAR_VARS)
LOCAL_MODULE := pojavexec
LOCAL_SRC_FILES := vazio.c
LOCAL_LDFLAGS := -Wl,-z,max-page-size=16384
include $(BUILD_SHARED_LIBRARY)
