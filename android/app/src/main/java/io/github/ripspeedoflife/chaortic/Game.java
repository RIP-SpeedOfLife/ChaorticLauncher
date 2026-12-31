package io.github.ripspeedoflife.chaortic;

import android.view.Surface;

/** As funções da biblioteca nativa (jni/glfw.c e jni/jvm.c). */
final class Game {
    static {
        System.loadLibrary("chaos");
    }

    static final int UP = 0, DOWN = 1;

    static native int start(String log, String exitFile, String[] env, String[] libs, String[] opts,
                            String mainClass, String[] args);

    static native void surface(Surface s, int w, int h, float hz);

    static native void focus(boolean on);

    static native void key(int key, int action, int mods);

    static native void chr(int codePoint);

    static native void mouse(int button, int action);

    static native void cursor(float x, float y);

    static native void look(float x, float y);

    static native void scroll(float y);

    static native boolean grabbed();

    private Game() {
    }
}
