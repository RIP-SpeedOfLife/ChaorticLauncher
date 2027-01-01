package io.github.ripspeedoflife.chaortic;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.atomic.AtomicLong;

/** Baixa uma versão, confere cada arquivo e apaga versões sem tocar no que as outras usam. */
class Installer {
    static final class Canceled extends IOException {
    }

    static final class NoSpace extends IOException {
        final long mb;

        NoSpace(long mb) {
            this.mb = mb;
        }
    }

    interface Progress {
        void at(long done, long total);
    }

    private static final int THREADS = 12;              // são milhares de arquivos pequenos

    static {
        System.setProperty("http.maxConnections", "" + THREADS);        // conexões guardadas para o próximo arquivo
    }

    private final File root;
    final Progress progress;
    private volatile boolean stop;
    private final AtomicLong done = new AtomicLong();
    private volatile long total;

    Installer(File root, Progress progress) {
        this.root = root;
        this.progress = progress;
    }

    /** O mesmo trabalho (cancela junto), em outra pasta. */
    Installer at(File dir) {
        Installer me = this;
        return new Installer(dir, progress) {
            @Override
            void check() throws Canceled {
                me.check();
            }
        };
    }

    void cancel() {
        stop = true;
    }

    void install(Mojang.Version v) throws Exception {
        Mojang.safe(v.id());
        File json = Mojang.jsonFile(root, v.id());
        fetch(new Mojang.Item(v.url(), "versions/" + v.id() + "/" + v.id() + ".json", v.sha1(), 0));
        fill(new JSONObject(read(json)));
    }

    /** Baixa tudo o que a versão usa e marca como pronta. */
    void fill(JSONObject meta) throws Exception {
        List<Mojang.Item> files = Mojang.gameFiles(meta);
        JSONObject x = meta.optJSONObject("assetIndex");
        if (x != null) {
            String path = "assets/indexes/" + x.getString("id") + ".json";
            for (Mojang.Item i : files) if (i.path().equals(path)) fetch(i);
            files.addAll(Mojang.assetFiles(new JSONObject(read(new File(root, path)))));
        }
        done.set(0);
        List<Mojang.Item> missing = new ArrayList<>();
        long need = 0;
        for (Mojang.Item i : files) {
            check();
            if (!good(i)) {
                missing.add(i);
                need += i.size();
            }
        }
        total = Math.max(1, need);
        if (root.getUsableSpace() < need + (100L << 20)) throw new NoSpace((need >> 20) + 100);
        progress.at(0, total);
        ExecutorService pool = Executors.newFixedThreadPool(THREADS);
        try {
            List<Future<?>> jobs = new ArrayList<>();
            for (Mojang.Item i : missing) jobs.add(pool.submit(() -> {
                fetch(i);
                return null;
            }));
            for (Future<?> f : jobs) f.get();
        } catch (ExecutionException e) {
            stop = true;
            throw e.getCause() instanceof Exception c ? c : e;
        } finally {
            pool.shutdownNow();
        }
        check();
        File ok = marker(root, meta.getString("id"));
        if (!ok.exists() && !ok.createNewFile()) throw new IOException("marker");
    }

    void check() throws Canceled {
        if (stop) throw new Canceled();
    }

    private boolean good(Mojang.Item i) throws Exception {
        File f = new File(root, i.path());
        return f.isFile() && (i.size() <= 0 || f.length() == i.size())
                && (i.sha1().isEmpty() || sha1(f).equals(i.sha1()));
    }

    void fetch(Mojang.Item i) throws Exception {
        if (good(i)) return;
        if (i.url().isEmpty()) throw new IOException(i.path());         // quem devia ter criado este é o instalador do Forge
        File out = new File(root, i.path());
        File dir = out.getParentFile();
        if (!dir.isDirectory() && !dir.mkdirs() && !dir.isDirectory()) throw new IOException(dir.getPath());
        File part = new File(dir, out.getName() + ".part");
        for (int n = 1; ; n++) {
            check();
            long got = 0;
            try {
                HttpURLConnection c = open(i.url());        // sem disconnect: lida até o fim, a conexão serve ao próximo
                MessageDigest md = MessageDigest.getInstance("SHA-1");
                try (InputStream in = c.getInputStream(); FileOutputStream o = new FileOutputStream(part)) {
                    byte[] b = new byte[32768];
                    for (int r; (r = in.read(b)) > 0; ) {
                        check();
                        o.write(b, 0, r);
                        md.update(b, 0, r);
                        got += r;
                        if (total > 0) progress.at(done.addAndGet(r), total);
                    }
                }
                if (!i.sha1().isEmpty() && !hex(md.digest()).equals(i.sha1())) throw new IOException("sha1");
                if (out.exists() && !out.delete()) throw new IOException(out.getPath());
                if (!part.renameTo(out)) throw new IOException(out.getPath());
                return;
            } catch (IOException e) {
                part.delete();
                if (total > 0) done.addAndGet(-got);
                if (e instanceof Canceled || n == 3) throw e;
                Thread.sleep(700L * n);
            }
        }
    }

    /** Até a 1.7.2 o jogo lê sons e textos por nome, e não pelo código do arquivo: copia para onde ele procura. */
    static void legacyAssets(File root, File game, JSONObject meta) throws Exception {
        JSONObject x = meta.optJSONObject("assetIndex");
        if (x == null) return;
        JSONObject i = new JSONObject(read(new File(root, "assets/indexes/" + x.getString("id") + ".json")));
        File to = i.optBoolean("map_to_resources") ? new File(game, "resources")
                : i.optBoolean("virtual") ? new File(root, "assets/virtual/legacy") : null;
        if (to == null) return;
        JSONObject o = i.getJSONObject("objects");
        for (java.util.Iterator<String> k = o.keys(); k.hasNext(); ) {
            String name = k.next(), h = o.getJSONObject(name).getString("hash");
            Mojang.safe(name);
            File f = new File(to, name), from = new File(root, "assets/objects/" + h.substring(0, 2) + "/" + h);
            if (f.length() == from.length() || !from.isFile()) continue;
            File d = f.getParentFile();
            if (!d.isDirectory() && !d.mkdirs()) throw new IOException(d.getPath());
            try (InputStream in = new FileInputStream(from); FileOutputStream out = new FileOutputStream(f)) {
                byte[] b = new byte[65536];
                for (int r; (r = in.read(b)) > 0; ) out.write(b, 0, r);
            }
        }
    }

    /** Baixa o que faltar fora dos assets (ex.: versões baixadas por um app mais antigo). */
    static void complete(File root, JSONObject meta) throws Exception {
        Installer i = new Installer(root, (d, t) -> { });
        for (Mojang.Item f : Mojang.gameFiles(meta)) if (!new File(root, f.path()).isFile()) i.fetch(f);
    }

    static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(20000);
        c.setRequestProperty("User-Agent", "ChaorticLauncher-Android");
        if (c.getResponseCode() != 200) {
            int code = c.getResponseCode();
            c.disconnect();
            throw new IOException("HTTP " + code);
        }
        return c;
    }

    static String get(String url) throws IOException {
        HttpURLConnection c = open(url);
        try (InputStream in = c.getInputStream()) {
            return text(in);
        } finally {
            c.disconnect();
        }
    }

    static String post(String url, String json) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(20000);
        c.setRequestProperty("User-Agent", "ChaorticLauncher-Android");
        c.setRequestProperty("Content-Type", "application/json");
        c.setDoOutput(true);
        try (java.io.OutputStream o = c.getOutputStream()) {
            o.write(json.getBytes(StandardCharsets.UTF_8));
        }
        if (c.getResponseCode() != 200) throw new IOException("HTTP " + c.getResponseCode());
        try (InputStream in = c.getInputStream()) {
            return text(in);
        } finally {
            c.disconnect();
        }
    }

    static String read(File f) throws IOException {
        try (InputStream in = new FileInputStream(f)) {
            return text(in);
        }
    }

    private static String text(InputStream in) throws IOException {
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        byte[] b = new byte[16384];
        for (int r; (r = in.read(b)) > 0; ) o.write(b, 0, r);
        return new String(o.toByteArray(), StandardCharsets.UTF_8);
    }

    static String sha1(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-1");
        try (InputStream in = new FileInputStream(f)) {
            byte[] b = new byte[65536];
            for (int r; (r = in.read(b)) > 0; ) md.update(b, 0, r);
        }
        return hex(md.digest());
    }

    static String hex(byte[] d) {
        StringBuilder s = new StringBuilder(d.length * 2);
        for (byte x : d) s.append(Character.forDigit((x >> 4) & 15, 16)).append(Character.forDigit(x & 15, 16));
        return s.toString();
    }

    private static File marker(File root, String id) {
        return new File(root, "versions/" + id + "/.ok");
    }

    static List<String> installed(File root) {
        List<String> out = new ArrayList<>();
        String[] ids = new File(root, "versions").list();
        if (ids != null) for (String id : ids) if (marker(root, id).isFile()) out.add(id);
        out.sort(java.util.Comparator.reverseOrder());
        return out;
    }

    private static Collection<Mojang.Item> files(File root, String id) throws Exception {
        JSONObject meta = new JSONObject(read(Mojang.jsonFile(root, id)));
        List<Mojang.Item> l = Mojang.gameFiles(meta);
        JSONObject x = meta.optJSONObject("assetIndex");
        File f = x == null ? null : new File(root, "assets/indexes/" + x.getString("id") + ".json");
        if (f != null && f.isFile()) l.addAll(Mojang.assetFiles(new JSONObject(read(f))));
        return l;
    }

    /** Se não der para ler o que outra versão usa, para antes de apagar qualquer coisa. */
    static void delete(File root, String id) throws Exception {
        Mojang.safe(id);
        Set<String> keep = new HashSet<>();
        String[] ids = new File(root, "versions").list();
        if (ids != null) for (String o : ids)
            if (!o.equals(id) && Mojang.jsonFile(root, o).isFile())
                for (Mojang.Item i : files(root, o)) keep.add(i.path());
        Collection<Mojang.Item> mine = files(root, id);
        marker(root, id).delete();
        for (Mojang.Item i : mine) if (!keep.contains(i.path())) new File(root, i.path()).delete();
        File dir = new File(root, "versions/" + id);
        File[] rest = dir.listFiles();
        if (rest != null) for (File f : rest) if (!keep.contains("versions/" + id + "/" + f.getName())) f.delete();
        dir.delete();
    }
}
