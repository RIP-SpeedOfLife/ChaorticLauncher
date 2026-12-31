package io.github.ripspeedoflife.chaortic;

import android.view.KeyEvent;

/** Teclas do Android para os números do GLFW. */
final class Keys {
    static final int SPACE = 32, ESC = 256, ENTER = 257, BACKSPACE = 259, SHIFT = 340, CTRL = 341, F5 = 294;

    static int glfw(int k) {
        if (k >= KeyEvent.KEYCODE_A && k <= KeyEvent.KEYCODE_Z) return 'A' + k - KeyEvent.KEYCODE_A;
        if (k >= KeyEvent.KEYCODE_0 && k <= KeyEvent.KEYCODE_9) return '0' + k - KeyEvent.KEYCODE_0;
        if (k >= KeyEvent.KEYCODE_F1 && k <= KeyEvent.KEYCODE_F12) return 290 + k - KeyEvent.KEYCODE_F1;
        return switch (k) {
            case KeyEvent.KEYCODE_BACK, KeyEvent.KEYCODE_ESCAPE -> ESC;
            case KeyEvent.KEYCODE_SPACE -> SPACE;
            case KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_NUMPAD_ENTER -> ENTER;
            case KeyEvent.KEYCODE_TAB -> 258;
            case KeyEvent.KEYCODE_DEL -> BACKSPACE;
            case KeyEvent.KEYCODE_FORWARD_DEL -> 261;
            case KeyEvent.KEYCODE_DPAD_RIGHT -> 262;
            case KeyEvent.KEYCODE_DPAD_LEFT -> 263;
            case KeyEvent.KEYCODE_DPAD_DOWN -> 264;
            case KeyEvent.KEYCODE_DPAD_UP -> 265;
            case KeyEvent.KEYCODE_MOVE_HOME -> 268;
            case KeyEvent.KEYCODE_MOVE_END -> 269;
            case KeyEvent.KEYCODE_SHIFT_LEFT -> SHIFT;
            case KeyEvent.KEYCODE_SHIFT_RIGHT -> 344;
            case KeyEvent.KEYCODE_CTRL_LEFT -> CTRL;
            case KeyEvent.KEYCODE_CTRL_RIGHT -> 345;
            case KeyEvent.KEYCODE_ALT_LEFT -> 342;
            case KeyEvent.KEYCODE_ALT_RIGHT -> 346;
            case KeyEvent.KEYCODE_COMMA -> ',';
            case KeyEvent.KEYCODE_PERIOD -> '.';
            case KeyEvent.KEYCODE_MINUS -> '-';
            case KeyEvent.KEYCODE_EQUALS -> '=';
            case KeyEvent.KEYCODE_SLASH -> '/';
            case KeyEvent.KEYCODE_BACKSLASH -> '\\';
            case KeyEvent.KEYCODE_SEMICOLON -> ';';
            case KeyEvent.KEYCODE_APOSTROPHE -> '\'';
            case KeyEvent.KEYCODE_LEFT_BRACKET -> '[';
            case KeyEvent.KEYCODE_RIGHT_BRACKET -> ']';
            case KeyEvent.KEYCODE_GRAVE -> '`';
            default -> 0;
        };
    }

    static int mods(KeyEvent e) {
        return (e.isShiftPressed() ? 1 : 0) | (e.isCtrlPressed() ? 2 : 0) | (e.isAltPressed() ? 4 : 0);
    }

    private Keys() {
    }
}
