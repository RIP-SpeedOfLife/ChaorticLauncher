package io.github.ripspeedoflife.chaortic;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.InputType;
import android.util.SparseArray;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.inputmethod.BaseInputConnection;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputMethodManager;

import java.util.List;

/**
 * Controles de toque. Nos menus, o dedo é o mouse (dois dedos rolam a lista). No jogo: alavanca à esquerda,
 * arrastar olha, toque rápido usa ou coloca, segurar bate e quebra.
 */
final class Controls extends View {
    private static final int GAME = 1, MENU = 2, HOLD = 0, TOGGLE = 1, TAP = 2;
    private static final int LEFT = -1, RIGHT = -2, NEXT = -3, PREV = -4, TEXT = -5;

    private static final class Pad {
        final String label;
        final int code, kind, where;
        final RectF box = new RectF();
        boolean on;

        Pad(String label, int code, int kind, int where) {
            this.label = label;
            this.code = code;
            this.kind = kind;
            this.where = where;
        }
    }

    /** O que cada dedo está fazendo. */
    private static final class Finger {
        Pad pad;
        boolean stick, look, moved, hitting, mouse, wheel;
        float x0, y0, x, y;
        Runnable hold;
    }

    private final Pad jump = new Pad("⤒", Keys.SPACE, HOLD, GAME), sneak = new Pad("⇓", Keys.SHIFT, TOGGLE, GAME | MENU),
            hit = new Pad("⛏", LEFT, HOLD, GAME), use = new Pad("✋", RIGHT, HOLD, GAME),
            pause = new Pad("Esc", Keys.ESC, TAP, GAME | MENU), bag = new Pad("E", 'E', TAP, GAME | MENU),
            chat = new Pad("T", 'T', TAP, GAME), drop = new Pad("Q", 'Q', TAP, GAME),
            view = new Pad("F5", Keys.F5, TAP, GAME), prev = new Pad("◀", PREV, TAP, GAME),
            next = new Pad("▶", NEXT, TAP, GAME), text = new Pad("⌨", TEXT, TAP, MENU),
            right = new Pad("2º", RIGHT, TOGGLE, MENU);
    private final List<Pad> pads = List.of(jump, sneak, hit, use, pause, bag, chat, drop, view, prev, next, text, right);
    private final SparseArray<Finger> fingers = new SparseArray<>();
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF stick = new RectF();
    private final boolean[] walk = new boolean[5];              // W A S D e correr
    private static final int[] WALK = {'W', 'A', 'S', 'D', Keys.CTRL};
    private final float scale, dp;
    private float sx, sy;
    private boolean inGame;
    private int menuButton;

    Controls(Context c, float scale) {
        super(c);
        this.scale = scale;
        dp = getResources().getDisplayMetrics().density;
        setFocusable(true);
        setFocusableInTouchMode(true);
        paint.setTextAlign(Paint.Align.CENTER);
        post(this::watch);
    }

    /** Descobre se o jogo prendeu o mouse (jogando) ou soltou (menu). */
    private void watch() {
        boolean g = Game.grabbed();
        if (g != inGame) {
            releaseAll();
            inGame = g;
            if (g) keyboard(false);
            invalidate();
        }
        postDelayed(this::watch, 60);
    }

    @Override
    protected void onSizeChanged(int w, int h, int ow, int oh) {
        float u = Math.min(64 * dp, h / 7f), g = u * .15f;       // tamanho do botão e espaço
        put(jump, w - 1.3f * u, h - 2.4f * u, u * 1.15f);
        put(use, w - 2.7f * u, h - 1.8f * u, u);
        put(hit, w - 2.7f * u, h - 3f * u, u);
        put(sneak, w - 1.3f * u, h - 1.15f * u, u);
        float t = u * .85f;
        put(pause, g, g, t);
        put(bag, g + (t + g), g, t);
        put(chat, g + 2 * (t + g), g, t);
        put(view, g + 3 * (t + g), g, t);
        put(drop, w - (t + g), g, t);
        put(next, w - 2 * (t + g), g, t);
        put(prev, w - 3 * (t + g), g, t);
        put(text, w - (t + g), g, t);
        put(right, w - 2 * (t + g), g, t);
        float s = u * 2.8f;
        stick.set(g * 2, h - s - g * 2, g * 2 + s, h - g * 2);
    }

    private static void put(Pad p, float x, float y, float size) {
        p.box.set(x, y, x + size, y + size);
    }

    private boolean here(Pad p) {
        return (p.where & (inGame ? GAME : MENU)) != 0;
    }

    @Override
    protected void onDraw(Canvas c) {
        for (Pad p : pads) {
            if (!here(p)) continue;
            paint.setColor(p.on ? 0xA0F5BE14 : 0x60200A05);
            c.drawRoundRect(p.box, 12 * dp, 12 * dp, paint);
            paint.setColor(p.on ? 0xFF2A1500 : 0xD0FFF4C8);
            paint.setTextSize(p.box.height() * (p.label.length() > 2 ? .3f : .42f));
            c.drawText(p.label, p.box.centerX(), p.box.centerY() - (paint.ascent() + paint.descent()) / 2, paint);
        }
        if (inGame) {
            paint.setColor(0x50200A05);
            c.drawCircle(stick.centerX(), stick.centerY(), stick.width() / 2, paint);
            paint.setColor(0x90FFF4C8);
            c.drawCircle(stick.centerX() + sx * stick.width() * .3f, stick.centerY() + sy * stick.width() * .3f,
                    stick.width() * .2f, paint);
        }
    }

    // ---------- toque ----------
    @Override
    public boolean onTouchEvent(MotionEvent e) {
        int i = e.getActionIndex(), id = e.getPointerId(i);
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> down(id, e.getX(i), e.getY(i));
            case MotionEvent.ACTION_MOVE -> {
                for (int n = 0; n < e.getPointerCount(); n++) move(e.getPointerId(n), e.getX(n), e.getY(n));
            }
            case MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> up(id);
            case MotionEvent.ACTION_CANCEL -> releaseAll();
        }
        return true;
    }

    private void down(int id, float x, float y) {
        Finger f = new Finger();
        f.x0 = f.x = x;
        f.y0 = f.y = y;
        fingers.put(id, f);
        for (Pad p : pads) if (here(p) && p.box.contains(x, y)) {
            f.pad = p;
            press(p);
            return;
        }
        if (inGame) {
            int slot = slot(x * scale, y * scale, Math.round(getWidth() * scale), Math.round(getHeight() * scale));
            if (slot >= 0) {
                tap('1' + slot);
                return;
            }
            if (stick.contains(x, y)) {
                f.stick = true;
                steer(x, y);
            } else {
                f.look = true;
                f.hold = () -> {
                    f.hitting = true;
                    Game.mouse(0, Game.DOWN);
                };
                postDelayed(f.hold, 350);
            }
            return;
        }
        Finger first = null;
        for (int n = 0; n < fingers.size(); n++) if (fingers.valueAt(n).mouse) first = fingers.valueAt(n);
        if (first != null) {                        // segundo dedo: rolar, sem arrastar o item
            f.wheel = true;
            return;
        }
        f.mouse = true;
        menuButton = right.on ? 1 : 0;
        Game.cursor(x * scale, y * scale);
        Game.mouse(menuButton, Game.DOWN);
    }

    /** Item da barra (0 a 8) nesse ponto da tela do jogo, com a interface no tamanho automático; -1 = fora dela. */
    static int slot(float x, float y, int w, int h) {
        int s = Math.max(1, Math.min(w / 320, h / 240));
        float left = w / 2f - 90 * s;
        if (y < h - 22 * s || x < left || x >= left + 180 * s) return -1;
        return (int) ((x - left) / (20 * s));
    }

    private void move(int id, float x, float y) {
        Finger f = fingers.get(id);
        if (f == null) return;
        float dx = x - f.x, dy = y - f.y;
        if (dx == 0 && dy == 0) return;
        if (f.stick) steer(x, y);
        else if (f.look) {
            if (!f.moved && Math.hypot(x - f.x0, y - f.y0) < 8 * dp) return;
            if (!f.moved) {
                f.moved = true;
                if (!f.hitting) removeCallbacks(f.hold);
            }
            Game.look(dx / dp * 1.6f, dy / dp * 1.6f);
        } else if (f.mouse) Game.cursor(x * scale, y * scale);
        else if (f.wheel) {
            if (Math.abs(dy) < 14 * dp) return;
            Game.scroll(dy > 0 ? 1 : -1);
        }
        f.x = x;
        f.y = y;
    }

    private void up(int id) {
        Finger f = fingers.get(id);
        if (f == null) return;
        fingers.remove(id);
        if (f.pad != null) {
            if (f.pad.kind == HOLD) set(f.pad, false);
            else if (f.pad.kind == TAP) f.pad.on = false;
        } else if (f.stick) steer(stick.centerX(), stick.centerY());
        else if (f.look) {
            removeCallbacks(f.hold);
            if (f.hitting) Game.mouse(0, Game.UP);
            else if (!f.moved) {
                Game.mouse(1, Game.DOWN);
                postDelayed(() -> Game.mouse(1, Game.UP), 60);
            }
        } else if (f.mouse) Game.mouse(menuButton, Game.UP);
        invalidate();
    }

    private void press(Pad p) {
        switch (p.kind) {
            case HOLD -> set(p, true);
            case TOGGLE -> set(p, !p.on);
            default -> {
                p.on = true;
                if (p.code == NEXT) Game.scroll(-1);
                else if (p.code == PREV) Game.scroll(1);
                else if (p.code == TEXT) keyboard(true);
                else {
                    Game.key(p.code, Game.DOWN, 0);
                    postDelayed(() -> Game.key(p.code, Game.UP, 0), 60);
                }
            }
        }
        invalidate();
    }

    private void set(Pad p, boolean on) {
        if (p.on == on) return;
        p.on = on;
        if (p == right) return;                     // só troca o botão do próximo toque
        if (p.code == LEFT) Game.mouse(0, on ? Game.DOWN : Game.UP);
        else if (p.code == RIGHT) Game.mouse(1, on ? Game.DOWN : Game.UP);
        else Game.key(p.code, on ? Game.DOWN : Game.UP, 0);
    }

    private void steer(float x, float y) {
        float r = stick.width() / 2;
        sx = (x - stick.centerX()) / r;
        sy = (y - stick.centerY()) / r;
        float d = (float) Math.hypot(sx, sy);
        boolean run = d > 1.05f && sy < -.6f;        // empurrar além da borda para a frente corre
        if (d > 1) {
            sx /= d;
            sy /= d;
        }
        boolean live = d > .25f;
        boolean[] now = {live && sy < -.38f, live && sx < -.38f, live && sy > .38f, live && sx > .38f, run};
        for (int i = 0; i < 5; i++) if (now[i] != walk[i]) {
            walk[i] = now[i];
            Game.key(WALK[i], now[i] ? Game.DOWN : Game.UP, 0);
        }
        invalidate();
    }

    void releaseAll() {
        for (int i = 0; i < fingers.size(); i++) {
            Finger f = fingers.valueAt(i);
            if (f.hold != null) removeCallbacks(f.hold);
            if (f.hitting) Game.mouse(0, Game.UP);
            if (f.mouse) Game.mouse(menuButton, Game.UP);
        }
        fingers.clear();
        for (Pad p : pads) {
            if (p.kind != TAP) set(p, false);
            p.on = false;
        }
        steer(stick.centerX(), stick.centerY());
        invalidate();
    }

    // ---------- teclado na tela ----------
    private void keyboard(boolean on) {
        InputMethodManager m = getContext().getSystemService(InputMethodManager.class);
        if (on) {
            requestFocus();
            m.showSoftInput(this, 0);
        } else m.hideSoftInputFromWindow(getWindowToken(), 0);
    }

    @Override
    public boolean onCheckIsTextEditor() {
        return true;
    }

    @Override
    public InputConnection onCreateInputConnection(EditorInfo o) {
        // "senha visível" faz o teclado mandar letra por letra, sem corretor
        o.inputType = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD;
        o.imeOptions = EditorInfo.IME_FLAG_NO_FULLSCREEN | EditorInfo.IME_FLAG_NO_EXTRACT_UI | EditorInfo.IME_ACTION_DONE;
        return new BaseInputConnection(this, false) {
            @Override
            public boolean commitText(CharSequence s, int pos) {
                s.toString().codePoints().forEach(cp -> {
                    if (cp == '\n') tap(Keys.ENTER);
                    else Game.chr(cp);
                });
                return true;
            }

            @Override
            public boolean deleteSurroundingText(int before, int after) {
                for (int i = 0; i < before; i++) tap(Keys.BACKSPACE);
                return true;
            }

            @Override
            public boolean performEditorAction(int a) {
                tap(Keys.ENTER);
                keyboard(false);
                return true;
            }

            @Override
            public boolean sendKeyEvent(KeyEvent e) {
                int k = Keys.glfw(e.getKeyCode());
                if (k != 0) Game.key(k, e.getAction() == KeyEvent.ACTION_DOWN ? Game.DOWN : Game.UP, 0);
                return true;
            }
        };
    }

    private static void tap(int key) {
        Game.key(key, Game.DOWN, 0);
        Game.key(key, Game.UP, 0);
    }
}
