package chaos;

import java.applet.Applet;
import java.applet.AppletContext;
import java.applet.AppletStub;
import org.lwjgl.opengl.Display;
import org.lwjgl.opengl.DisplayMode;

import java.awt.Canvas;
import java.awt.Component;
import java.io.File;
import java.lang.reflect.Field;
import java.lang.reflect.Modifier;
import java.net.MalformedURLException;
import java.net.URL;

/**
 * Abre as versões até a 1.5.2, que eram páginas de internet (applet) dentro de uma janela do Java.
 * Uso: Old [nome] [pasta]
 */
public final class Old {
    public static void main(final String[] a) throws Throwable {
        Class<?> c = null;
        for (String n : new String[]{"net.minecraft.client.MinecraftApplet", "com.mojang.minecraft.MinecraftApplet"})
            try {
                c = Class.forName(n);
                break;
            } catch (ClassNotFoundException e) { /* tenta o outro nome */ }
        Applet applet = (Applet) c.getDeclaredConstructor().newInstance();
        DisplayMode screen = Display.getDesktopDisplayMode();       // estas versões não acompanham a janela depois
        applet.setSize(screen.getWidth(), screen.getHeight());
        applet.setStub(new AppletStub() {
            public boolean isActive() { return true; }
            public URL getDocumentBase() { return url(); }
            public URL getCodeBase() { return url(); }
            public AppletContext getAppletContext() { return null; }
            public void appletResize(int w, int h) { }
            public String getParameter(String n) {
                return n.equals("username") ? a[0] : n.equals("sessionid") ? "0" : n.equals("stand-alone") ? "true"
                        : n.equals("haspaid") ? "true" : null;
            }
        });
        // a pasta do jogo precisa valer antes de ele abrir
        for (Field f : c.getDeclaredFields()) if (game(f.getType())) folder(f.getType(), new File(a[1]));
        applet.init();
        for (Field f : c.getDeclaredFields()) {
            if (!game(f.getType())) continue;
            f.setAccessible(true);
            Object mc = f.get(applet);
            for (Class<?> k = f.getType(); k != Object.class; k = k.getSuperclass())
                for (Field g : k.getDeclaredFields())
                    if (g.getType() == Canvas.class && !Modifier.isStatic(g.getModifiers())) {
                        g.setAccessible(true);
                        g.set(mc, null);                // sem ela, o jogo abre a própria janela
                    }
            Thread.currentThread().setName("Minecraft main thread");
            ((Runnable) mc).run();
            System.exit(0);
        }
        throw new IllegalStateException("Minecraft");
    }

    private static boolean game(Class<?> t) {
        return Runnable.class.isAssignableFrom(t) && !Thread.class.isAssignableFrom(t) && !Component.class.isAssignableFrom(t);
    }

    private static void folder(Class<?> mc, File dir) throws Exception {
        for (Field f : mc.getDeclaredFields())
            if (f.getType() == File.class && Modifier.isStatic(f.getModifiers())) {
                f.setAccessible(true);
                f.set(null, dir);
            }
    }

    private static URL url() {
        try {
            return new URL("http://www.minecraft.net/game/");
        } catch (MalformedURLException e) {
            throw new IllegalStateException(e);
        }
    }
}
