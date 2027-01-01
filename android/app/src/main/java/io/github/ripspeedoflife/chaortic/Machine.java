package io.github.ripspeedoflife.chaortic;

import android.app.ActivityManager;
import android.content.Context;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** Prepara o Java que vem no app (ou o baixado) e o liga neste processo: no jogo e no instalador do Forge. */
final class Machine {
    private static final String PIECES = "23";           // muda quando o Java ou o LWJGL do app mudarem

    /** "arm64", "arm", "x86_64" ou "x86" */
    static String cpu(Context c) {
        return new File(c.getApplicationInfo().nativeLibraryDir).getName();
    }

    static String natives(Context c) {
        return c.getApplicationInfo().nativeLibraryDir;
    }

    static long memoryMb(Context c) {
        ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
        c.getSystemService(ActivityManager.class).getMemoryInfo(m);
        return m.totalMem >> 20;
    }

    /** Dois processos do app podem pedir ao mesmo tempo: um espera o outro. */
    static void unpack(Context c) throws IOException {
        File files = c.getFilesDir(), mark = new File(files, "pecas.txt");
        String stamp = PIECES + " " + cpu(c);
        try (FileOutputStream lock = new FileOutputStream(new File(files, "pecas.trava"));
             java.nio.channels.FileLock held = lock.getChannel().lock()) {
            if (mark.isFile() && Installer.read(mark).equals(stamp)) return;
            if (mark.isFile() && !Installer.read(mark).endsWith(" " + cpu(c)))     // trocou o app de 32 pelo de 64 bits
                for (int n : new int[]{21, 25}) Jre.wipe(Jre.dir(files, n));
            mark.delete();
            for (String d : new String[]{"jre8", "lwjgl", "lwjgl2", "lwjgl34"}) {
                Jre.wipe(new File(files, d));
                unzip(c, "pecas/" + d + ".zip.xz", new File(files, d));
            }
            font(new File(files, "jre8/lib/fonts"));
            Worlds.write(mark, stamp);
        }
    }

    /** O Java 8 vem sem letras, e até a 1.5.2 o jogo não abre sem ao menos uma: empresta a do Android. */
    private static void font(File to) throws IOException {
        File from = new File("/system/fonts/Roboto-Regular.ttf");
        if (!from.isFile()) {
            File[] l = new File("/system/fonts").listFiles((d, n) -> n.endsWith(".ttf"));
            if (l == null || l.length == 0) return;
            from = l[0];
        }
        Worlds.copy(from, new File(to, "letra.ttf"));
    }

    private static void unzip(Context c, String asset, File to) throws IOException {
        try (InputStream in = c.getAssets().open(asset);
             ZipInputStream z = new ZipInputStream(new org.tukaani.xz.XZInputStream(in))) {
            for (ZipEntry e; (e = z.getNextEntry()) != null; ) {
                if (e.isDirectory()) continue;
                Mojang.safe(e.getName());
                File f = new File(to, e.getName());
                Worlds.mkdirs(f.getParentFile());
                try (OutputStream o = new FileOutputStream(f)) {
                    Worlds.pour(z, o);
                }
            }
        }
    }

    static File tmp(Context c) throws IOException {
        File t = new File(c.getCacheDir(), "jogo");
        Worlds.mkdirs(t);
        return t;
    }

    /** Liga o Java. Só dá uma vez por processo, que termina junto com o programa. */
    static int start(Context c, int major, File home, File log, File exit, List<String> options, String main,
                     List<String> args) throws IOException {
        File files = c.getFilesDir(), jre = Jre.dir(files, major), libs = Jre.libs(jre), mg = new File(files, "mobileglues");
        String vm = new File(libs, "server/libjvm.so").isFile() ? "server/libjvm" : "client/libjvm";
        String[] load = {major > 8 ? "libjli" : "jli/libjli", vm, "libverify", "libjava", "libzip", "libnet", "libnio"};
        for (int i = 0; i < load.length; i++) load[i] = new File(libs, load[i] + ".so").getPath();
        Worlds.mkdirs(mg);
        String gl = natives(c) + "/libmobileglues.so";
        String[] env = {"HOME", home.getPath(), "TMPDIR", tmp(c).getPath(), "JAVA_HOME", jre.getPath(),
                "MG_DIR_PATH", mg.getPath(), "CHAOS_GL", gl, "LIBGL_ES", "3", "SFPEW_EGL", gl};
        Worlds.write(exit, "?");                               // continua assim se o processo cair de repente
        return Game.start(log.getPath(), exit.getPath(), env, load, options.toArray(new String[0]), main,
                args.toArray(new String[0]));
    }

    private Machine() {
    }
}
