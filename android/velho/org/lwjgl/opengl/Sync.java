package org.lwjgl.opengl;

import java.util.concurrent.locks.LockSupport;

/** Limite de FPS sem gastar processador: dorme até a hora do próximo quadro. */
class Sync {
    private static long next;

    public static void sync(int fps) {
        if (fps <= 0) return;
        long now = System.nanoTime(), step = 1000000000L / fps;
        next = next == 0 || now - next > step ? now : next;         // atrasou: não corre atrás do tempo perdido
        while (next - now > 0) {
            LockSupport.parkNanos(next - now);
            now = System.nanoTime();
        }
        next += step;
    }
}
