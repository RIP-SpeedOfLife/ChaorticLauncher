package io.github.ripspeedoflife.chaortic;

import static org.junit.Assert.*;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

public class InstallerTest {
    @Rule public TemporaryFolder tmp = new TemporaryFolder();
    private ServerSocket web;
    private String base;
    private final Map<String, byte[]> pages = new ConcurrentHashMap<>();
    private final Map<String, Integer> fails = new ConcurrentHashMap<>();
    private final AtomicInteger hits = new AtomicInteger();

    @Before public void up() throws Exception {
        web = new ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"));
        var pool = Executors.newCachedThreadPool();
        pool.submit(() -> {
            while (true) {
                Socket c = web.accept();
                pool.submit(() -> answer(c));
            }
        });
        base = "http://127.0.0.1:" + web.getLocalPort() + "/";
        Mojang.resources = base + "r/";
    }

    @After public void down() throws IOException {
        web.close();
    }

    private Void answer(Socket c) throws IOException {
        try (c) {
            var in = new java.io.BufferedReader(new java.io.InputStreamReader(c.getInputStream()));
            String p = in.readLine().split(" ")[1];
            while (!in.readLine().isEmpty()) ;
            hits.incrementAndGet();
            byte[] b = pages.get(p);
            boolean bad = b == null || fails.merge(p, -1, Integer::sum) >= 0;
            var out = c.getOutputStream();
            out.write(("HTTP/1.1 " + (bad ? "500 X" : "200 OK") + "\r\nConnection: close\r\nContent-Length: "
                    + (bad ? 0 : b.length) + "\r\n\r\n").getBytes());
            if (!bad) out.write(b);
            out.flush();
        }
        return null;
    }

    private static String sha(byte[] b) throws Exception {
        StringBuilder s = new StringBuilder();
        for (byte x : MessageDigest.getInstance("SHA-1").digest(b)) s.append(String.format("%02x", x));
        return s.toString();
    }

    private JSONObject file(String name, byte[] b) throws Exception {
        pages.put("/" + name, b);
        return new JSONObject().put("url", base + name).put("sha1", sha(b)).put("size", b.length);
    }

    private Mojang.Version version(String id, String own) throws Exception {
        byte[] sound = "som comum".getBytes(), mine = own.getBytes();
        JSONObject objects = new JSONObject();
        for (byte[] s : new byte[][]{sound, mine}) {
            objects.put(sha(s), new JSONObject().put("hash", sha(s)).put("size", s.length));
            pages.put("/r/" + sha(s).substring(0, 2) + "/" + sha(s), s);
        }
        byte[] index = new JSONObject().put("objects", objects).toString().getBytes();
        JSONArray libs = new JSONArray()
                .put(new JSONObject().put("name", "a:b:1").put("downloads", new JSONObject()
                        .put("artifact", file("lib.jar", new byte[200000]).put("path", "a/b.jar"))))
                .put(new JSONObject().put("name", "a:b:1:natives-windows").put("downloads", new JSONObject()
                        .put("artifact", file("n.jar", new byte[5]).put("path", "a/n.jar"))))
                .put(new JSONObject().put("name", "a:mac:1").put("rules", new JSONArray(
                        "[{\"action\":\"allow\",\"os\":{\"name\":\"osx\"}}]")).put("downloads", new JSONObject()
                        .put("artifact", file("m.jar", new byte[5]).put("path", "a/m.jar"))));
        JSONObject v = new JSONObject().put("id", id).put("libraries", libs)
                .put("downloads", new JSONObject().put("client", file(id + ".jar", ("jar" + id).getBytes())))
                .put("assetIndex", file(id + "-i.json", index).put("id", "i" + id));
        byte[] j = v.toString().getBytes(StandardCharsets.UTF_8);
        pages.put("/" + id + ".json", j);
        return new Mojang.Version(id, "release", base + id + ".json", sha(j), "");
    }

    @Test public void baixaConfereERepara() throws Exception {
        File root = tmp.getRoot();
        Mojang.Version v = version("1.0", "x");
        fails.put("/lib.jar", 2);                                    // falha duas vezes e volta
        long[] last = new long[2];
        new Installer(root, (d, t) -> { synchronized (last) { last[0] = Math.max(last[0], d); last[1] = t; } }).install(v);
        assertEquals(last[1], last[0]);
        assertEquals(List.of("1.0"), Installer.installed(root));
        assertTrue(new File(root, "libraries/a/b.jar").isFile());
        assertFalse(new File(root, "libraries/a/n.jar").exists());
        assertFalse(new File(root, "libraries/a/m.jar").exists());
        hits.set(0);
        new Installer(root, (d, t) -> { }).install(v);
        assertEquals("nada deveria ser baixado de novo", 0, hits.get());
        java.nio.file.Files.write(new File(root, "libraries/a/b.jar").toPath(), new byte[]{1});
        new Installer(root, (d, t) -> { }).install(v);
        assertEquals(1, hits.get());
        assertEquals(200000, new File(root, "libraries/a/b.jar").length());
    }

    @Test public void arquivoErradoNaoPassa() throws Exception {
        Mojang.Version v = version("1.0", "x");
        pages.put("/lib.jar", new byte[]{9});
        assertThrows(IOException.class, () -> new Installer(tmp.getRoot(), (d, t) -> { }).install(v));
        assertTrue(Installer.installed(tmp.getRoot()).isEmpty());
        assertFalse(new File(tmp.getRoot(), "libraries/a/b.jar").exists());
        assertFalse(new File(tmp.getRoot(), "libraries/a/b.jar.part").exists());
    }

    @Test public void cancelar() throws Exception {
        Mojang.Version v = version("1.0", "x");
        Installer[] i = new Installer[1];
        i[0] = new Installer(tmp.getRoot(), (d, t) -> i[0].cancel());
        assertThrows(Installer.Canceled.class, () -> i[0].install(v));
        assertTrue(Installer.installed(tmp.getRoot()).isEmpty());
    }

    @Test public void apagarNaoTocaNaOutra() throws Exception {
        File root = tmp.getRoot();
        Mojang.Version a = version("1.0", "x"), b = version("2.0", "y");
        new Installer(root, (d, t) -> { }).install(a);
        new Installer(root, (d, t) -> { }).install(b);
        Installer.delete(root, "1.0");
        assertEquals(List.of("2.0"), Installer.installed(root));
        String x = sha("x".getBytes());
        assertFalse(new File(root, "assets/objects/" + x.substring(0, 2) + "/" + x).exists());
        hits.set(0);
        new Installer(root, (d, t) -> { }).install(b);
        assertEquals(0, hits.get());
        assertThrows(IOException.class, () -> Installer.delete(root, "../2.0"));
    }

    @Test public void caminhosPerigosos() {
        for (String p : new String[]{"../a", "a/../b", "/a", "a\\b", "C:/a", "a//b", ""})
            assertThrows(p, IOException.class, () -> Mojang.safe(p));
    }

    @Test public void oQueCadaCelularAguenta() {
        Device a11 = new Device(false, 1, 1, 2900);
        assertEquals(R.string.r_32, a11.verdict(Device.VULKAN));
        assertEquals(R.string.r_32, a11.verdict(Device.MODERN));
        assertEquals(R.string.r_try, a11.verdict(Device.OLD));
        Device good = new Device(true, 1, 3, 7600);
        assertEquals(R.string.r_ok, good.verdict(Device.VULKAN));
        assertEquals(R.string.r_gl, new Device(true, 1, 1, 7600).verdict(Device.VULKAN));
        assertEquals(R.string.r_gl, new Device(true, 1, 1, 3700).verdict(Device.VULKAN));
        assertEquals(R.string.r_heavy, new Device(true, 1, 1, 3700).verdict(Device.MODERN));
        assertEquals(R.string.r_ram, new Device(true, 1, 3, 1900).verdict(Device.MODERN));
    }

    /** Lista de verdade da Mojang: só lê os textos, não baixa o jogo. */
    @Test public void versoesReais() throws Exception {
        List<Mojang.Version> l = Mojang.parseVersions(Installer.get(Mojang.manifest));
        assertTrue(l.size() > 500);
        for (String id : new String[]{"1.8.9", "1.16.5", "26.2"}) {
            Mojang.Version v = l.stream().filter(x -> x.id().equals(id)).findFirst().orElseThrow();
            List<Mojang.Item> f = Mojang.gameFiles(new JSONObject(Installer.get(v.url())));
            System.out.println(id + ": " + f.size() + " arquivos, "
                    + f.stream().mapToLong(Mojang.Item::size).sum() / 1048576 + " MB");
            assertTrue(f.size() > 20);
        }
    }

    /** O comando de abrir o jogo, com o JSON verdadeiro da 1.16.5. */
    @Test public void comandoDoJogo() throws Exception {
        List<Mojang.Version> l = Mojang.parseVersions(Installer.get(Mojang.manifest));
        for (String id : new String[]{"rd-132211", "c0.30_01c", "b1.7.3", "1.5.2", "1.7.2", "1.12.2", "1.13", "1.16.5", "1.17.1", "1.21.11", "26.2", "26.4.1"}) {
            Mojang.Version v = l.stream().filter(x -> x.id().equals(id)).findFirst().orElseThrow();
            JSONObject j = new JSONObject(Installer.get(v.url()));
            assertTrue(id, Launch.playable(j));
            assertEquals(id, id.matches("c0.*|b1.*|1\\.5.*"), Launch.applet(j));
            assertEquals(id, id.startsWith("26") ? 25 : id.matches("1\\.(17|21).*") ? 21 : 8, Jre.need(j));
            if (!id.equals("1.16.5")) continue;
            File files = tmp.newFolder("f"), lw = new File(files, "lwjgl");
            lw.mkdir();
            for (String n : "lwjgl.jar lwjgl-glfw-3.3.3.jar lwjgl-jemalloc-3.3.3.jar lwjgl-openal-3.3.3.jar lwjgl-opengl-3.3.3.jar lwjgl-stb-3.3.3.jar lwjgl-tinyfd-3.3.3.jar".split(" "))
                new File(lw, n).createNewFile();
            Launch c = new Launch(j, new File("/r"), new File("/g"), Launch.pieces(files, 33), "/o", "/n", new File("/t"), "Teste_1", 1024, true);
            String o = String.join("\n", c.options), a = String.join(" ", c.args);
            assertEquals("net/minecraft/client/main/Main", c.mainClass);
            assertFalse(o, o.contains("${") || a.contains("${"));
            assertFalse(o.contains("org/lwjgl") || o.contains("org" + File.separator + "lwjgl"));
            assertTrue(o.contains("lwjgl.jar") && o.contains("log_configs") && o.contains("-Xmx1024m"));
            assertTrue(a, a.contains("--username Teste_1 --version 1.16.5") && a.contains("--assetIndex 1.16"));
            assertFalse(a.contains("--demo"));
            assertTrue(Mojang.gameFiles(j).stream().anyMatch(x -> x.path().startsWith("assets/log_configs/")));
        }
        // medidas da tela de teste: 1200x720, interface 3x, barra de 330 a 870
        assertEquals(0, Controls.slot(331, 700, 1200, 720));
        assertEquals(8, Controls.slot(869, 700, 1200, 720));
        assertEquals(-1, Controls.slot(329, 700, 1200, 720));
        assertEquals(-1, Controls.slot(600, 600, 1200, 720));
        assertEquals(Integer.valueOf(1216), Integer.valueOf(Launch.ram(3700, true)));
        assertEquals(768, Launch.ram(3700, false));
        assertEquals(768, Launch.fit(768, "12c00000-52c00000 rw-p 0\nf0000000-ffe00000 r-xp 0 a\n"));
        assertEquals(434, Launch.fit(768, "12c00000-52c00000 rw-p 0\n60000000-95000000 rw-p 0 b\nbf000000-c0000000 r-xp 0 a\n"));
        assertTrue(Launch.goodNick("Speed_1") && !Launch.goodNick("a b") && !Launch.goodNick("oi"));
    }

    /** Baixa uma versão inteira de verdade. Só roda com a variável CHAORTIC_REAL (ex.: 1.8.9). */
    @Test public void downloadReal() throws Exception {
        String id = System.getenv("CHAORTIC_REAL");
        org.junit.Assume.assumeNotNull(id);
        Mojang.resources = "https://resources.download.minecraft.net/";
        Mojang.Version v = Mojang.parseVersions(Installer.get(Mojang.manifest)).stream()
                .filter(x -> x.id().equals(id)).findFirst().orElseThrow();
        long t = System.nanoTime();
        long[] m = new long[1];
        new Installer(tmp.getRoot(), (d, total) -> m[0] = total).install(v);
        assertEquals(List.of(id), Installer.installed(tmp.getRoot()));
        System.out.println("REAL " + id + ": " + m[0] / 1048576 + " MB em " + (System.nanoTime() - t) / 1000000000 + " s");
        Installer.delete(tmp.getRoot(), id);
        try (var f = java.nio.file.Files.walk(tmp.getRoot().toPath())) {
            assertEquals(0, f.filter(java.nio.file.Files::isRegularFile).count());
        }
    }
}
