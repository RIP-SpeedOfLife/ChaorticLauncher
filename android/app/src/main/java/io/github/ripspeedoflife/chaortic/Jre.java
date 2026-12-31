package io.github.ripspeedoflife.chaortic;

import org.json.JSONObject;
import org.tukaani.xz.XZInputStream;

import java.io.File;
import java.io.FileOutputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.util.HashMap;
import java.util.Map;

/** O Java de cada versão do jogo: o 8 vem no app; o 21 e o 25 são baixados na primeira vez que precisar. */
final class Jre {
    static String source = "https://github.com/AngelAuraMC/angelauramc-openjdk-build/releases/download/";
    private static final Map<String, String> SHA = new HashMap<>(Map.of(
            "21-arm64", "8d41ec401ee59f7722df60ed991f81ad146e130452804bfdd8a05d3436f7bbfe",
            "21-x86_64", "cb88723961f5f9ad63afa1f212eb199816c27cabfd7dc66567bde1d8fb69713b",
            "25-arm64", "d3eb7afe2240c26728a1bb440502c5f18ac3883e932d202dd7f0c9bcbbce4c37",
            "25-x86_64", "7fca862ee1b2d5fe23cd9c9c3d9b7ad3c241947ad1a6cc9464ef2e674867105d",
            "21-arm", "96c297487def64666e379a9a363d9955c05b1a0b091b0cf24af88359a66f394a",
            "21-x86", "9b8c7d10c5f751acb3b33506593da44ece52a0fd03e0b3c283ba08a7f285a40f",
            "25-arm", "9ae13aee9cba7b2d2d8f40965061667e876d7380d866f37a992db3eff296ffb5"));

    /** 8, 21 (serve da 1.17 à 1.21) ou 25; 0 = versão que pede um Java ainda mais novo. */
    static int need(JSONObject v) {
        JSONObject j = v.optJSONObject("javaVersion");
        int n = j == null ? 8 : j.optInt("majorVersion", 8);
        return n <= 8 ? 8 : n <= 21 ? 21 : n <= 25 ? 25 : 0;
    }

    static boolean exists(int major, String cpu) {
        return major == 8 || SHA.containsKey(major + "-" + cpu);
    }

    /** Onde ficam as bibliotecas .so: no Java 8 a pasta tem o nome do processador. */
    static File libs(File jre) throws IOException {
        File lib = new File(jre, "lib");
        if (new File(lib, "libjava.so").isFile()) return lib;
        File[] l = lib.listFiles();
        if (l != null) for (File d : l) if (new File(d, "libjava.so").isFile()) return d;
        throw new IOException(lib.getPath());
    }

    static File dir(File files, int major) {
        return new File(files, "jre" + major);
    }

    static boolean ready(File files, int major) {
        return major == 8 || new File(dir(files, major), "pronto").isFile();
    }

    static void install(Installer job, File files, int major, String cpu) throws Exception {
        install(job, files, major, cpu, SHA.get(major + "-" + cpu));
    }

    /** Baixa, abre e confere; só passa a valer se a soma do arquivo inteiro bater. */
    static void install(Installer job, File files, int major, String cpu, String sha) throws Exception {
        if (ready(files, major)) return;
        if (sha == null) throw new IOException("Java " + major + " " + cpu);
        if (files.getUsableSpace() < 300L << 20) throw new Installer.NoSpace(300);
        File part = new File(files, "jre" + major + ".part"), to = dir(files, major);
        for (int n = 1; ; n++) {
            wipe(part);
            wipe(to);
            try {
                HttpURLConnection c = Installer.open(source + "download_jre" + major + "/jre" + major + "-android-" + cpu + ".tar.xz");
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                long total = Math.max(1, c.getContentLength());
                try (InputStream in = new DigestInputStream(new Count(c.getInputStream(), job, total), md)) {
                    untar(new XZInputStream(in), part);
                    byte[] b = new byte[8192];
                    while (in.read(b) > 0) ;                // a soma é do arquivo inteiro
                } finally {
                    c.disconnect();
                }
                if (!Installer.hex(md.digest()).equals(sha)) throw new IOException("sha256 (Java " + major + ")");
                if (!new File(part, "pronto").createNewFile() || !part.renameTo(to)) throw new IOException(to.getPath());
                return;
            } catch (Installer.Canceled e) {
                wipe(part);
                throw e;
            } catch (IOException e) {
                wipe(part);
                if (n == 3) throw e;
                Thread.sleep(1000L * n);
            }
        }
    }

    private static final class Count extends FilterInputStream {
        private final Installer job;
        private final long total;
        private long done;

        Count(InputStream in, Installer job, long total) {
            super(in);
            this.job = job;
            this.total = total;
        }

        @Override
        public int read() throws IOException {
            byte[] b = new byte[1];
            return read(b, 0, 1) < 0 ? -1 : b[0] & 255;
        }

        @Override
        public int read(byte[] b, int off, int len) throws IOException {
            job.check();
            int r = in.read(b, off, len);
            if (r > 0) job.progress.at(done += r, total);
            return r;
        }
    }

    /** Só arquivos comuns (os atalhos do pacote são textos de licença repetidos). */
    static void untar(InputStream in, File to) throws IOException {
        byte[] h = new byte[512], b = new byte[65536];
        while (full(in, h) && h[0] != 0) {
            String name = text(h, 0, 100);
            if (text(h, 257, 5).equals("ustar") && h[345] != 0 && h[262] == 0) name = text(h, 345, 155) + "/" + name;
            if (name.startsWith("./")) name = name.substring(2);
            long size = Long.parseLong(text(h, 124, 12).trim(), 8), left = size;
            boolean keep = (h[156] == '0' || h[156] == 0) && !name.equals("lib/ct.sym") && !name.startsWith("bin/");
            FileOutputStream o = null;
            if (keep) {
                Mojang.safe(name);
                File f = new File(to, name), d = f.getParentFile();
                if (!d.isDirectory() && !d.mkdirs()) throw new IOException(d.getPath());
                o = new FileOutputStream(f);
            }
            try {
                while (left > 0) {
                    int r = in.read(b, 0, (int) Math.min(b.length, left));
                    if (r < 0) throw new IOException("tar");
                    if (o != null) o.write(b, 0, r);
                    left -= r;
                }
            } finally {
                if (o != null) o.close();
            }
            for (long pad = (512 - size % 512) % 512; pad > 0; pad--) if (in.read() < 0) throw new IOException("tar");
        }
    }

    private static boolean full(InputStream in, byte[] b) throws IOException {
        for (int n = 0; n < b.length; ) {
            int r = in.read(b, n, b.length - n);
            if (r < 0) return false;
            n += r;
        }
        return true;
    }

    private static String text(byte[] b, int from, int len) {
        int n = from;
        while (n < from + len && b[n] != 0) n++;
        return new String(b, from, n - from, StandardCharsets.UTF_8);
    }

    static void wipe(File f) {
        File[] l = f.listFiles();
        if (l != null) for (File x : l) wipe(x);
        f.delete();
    }
}
