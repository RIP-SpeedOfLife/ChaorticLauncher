import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;

/** Prova da peca em Rust (Java 8 em diante).
 *  Prova confere <pasta>            os dados voltam iguais, com todos os niveis, e os erros sao os mesmos
 *  Prova grava|le <pasta>           um Java grava e o outro le (um com a peca, outro sem)
 *  Prova rapido                     velocidade com dados inventados, parecidos com um mundo
 *  Prova mede <regiao.mca> <jar>    velocidade com pedacos de mundo de verdade e com um .jar do jogo */
public class Prova {
    static byte[] def(byte[] in, int level, int strategy, boolean nowrap, int step, byte[] dict) {
        Deflater d = new Deflater(level, nowrap); d.setStrategy(strategy); if (dict != null) d.setDictionary(dict);
        ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] b = new byte[step]; int p = 0;
        while (p < in.length) { int n = Math.min(step * 3, in.length - p); d.setInput(in, p, n); p += n;
            while (!d.needsInput()) { int k = d.deflate(b); o.write(b, 0, k); if (k == 0 && d.needsInput()) break; }
            if (p > in.length / 2 && level > 1) { d.setLevel(1); level = 1; } }
        d.finish(); while (!d.finished()) o.write(b, 0, d.deflate(b));
        if (d.getTotalIn() != in.length || d.getTotalOut() != o.size()) throw new Error("contagem");
        d.end(); return o.toByteArray();
    }
    static byte[] inf(byte[] in, int size, boolean nowrap, int step, byte[] dict) throws Exception {
        Inflater i = new Inflater(nowrap); byte[] out = new byte[size]; int n = 0, p = 0;
        if (dict != null && nowrap) i.setDictionary(dict);
        while (!i.finished()) {
            if (i.needsDictionary()) { Adler32 a = new Adler32(); a.update(dict); if (i.getAdler() != (int) a.getValue()) throw new Error("adler"); i.setDictionary(dict); }
            if (i.needsInput() && p < in.length) { int k = Math.min(step, in.length - p); i.setInput(in, p, k); p += k; }
            int k = i.inflate(out, n, Math.min(step * 2, size - n)); n += k;
            if (k == 0 && n == size && p == in.length && !i.finished() && i.needsInput()) throw new Error("nao terminou");
        }
        if (n != size || i.getRemaining() != 0) throw new Error("tamanho " + n + " " + size);
        if (!nowrap) { Adler32 a = new Adler32(); a.update(out); if (i.getAdler() != (int) a.getValue()) throw new Error("adler fim"); }
        i.end(); return out;
    }
    static List<byte[]> samples() {
        Random r = new Random(7); List<byte[]> l = new ArrayList<>();
        for (int s : new int[]{0, 1, 2, 100, 4096, 65537, 300000}) { byte[] a = new byte[s], b = new byte[s], c = new byte[s];
            r.nextBytes(a); for (int i = 0; i < s; i++) { b[i] = (byte) "minecraft:stone_bricks".charAt(i % 22); c[i] = (byte) (r.nextInt(8) == 0 ? r.nextInt() : i / 50); }
            l.add(a); l.add(b); l.add(c); }
        return l;
    }
    static void same(byte[] a, byte[] b) { if (!Arrays.equals(a, b)) throw new Error("dados diferentes"); }

    public static void main(String[] a) throws Exception {
        if (a[0].equals("confere")) check();
        else if (a[0].equals("grava")) { int n = 0; for (byte[] s : samples()) for (int lv = -1; lv < 10; lv += 2) for (int w = 0; w < 2; w++)
            Files.write(Paths.get(a[1], "s" + n++), def(s, lv, n % 3, w == 1, 5000, w == 0 && n % 4 == 0 ? new byte[300] : null)); System.out.println("gravou " + n); }
        else if (a[0].equals("le")) { int n = 0; for (byte[] s : samples()) for (int lv = -1; lv < 10; lv += 2) for (int w = 0; w < 2; w++) {
            byte[] f = Files.readAllBytes(Paths.get(a[1], "s" + n++)); same(s, inf(f, s.length, w == 1, 777, w == 0 && n % 4 == 0 ? new byte[300] : null)); } System.out.println("leu " + n); }
        else if (a[0].equals("rapido")) quick();
        else bench(a[1], a[2]);
    }
    static void check() throws Exception {
        int n = 0; byte[] dict = "minecraft:air minecraft:stone chunk section".getBytes("UTF-8");
        for (byte[] s : samples()) for (int lv = -1; lv < 10; lv++) for (int st = 0; st < 3; st++) for (int w = 0; w < 2; w++)
            for (int step : s.length > 9000 ? new int[]{8192} : new int[]{1, 64, 8192}) {
                byte[] d = (n & 1) == 0 ? dict : null; same(s, inf(def(s, lv, st, w == 1, step, d), s.length, w == 1, step, d)); n++; }
        // erro: dado estragado, no mesmo ponto de quem chama
        byte[] bad = def(samples().get(13), 6, 0, false, 4096, null); bad[bad.length / 2] ^= 0x55; bad[bad.length - 1] ^= 1;
        try { inf(bad, 65537, false, 4096, null); throw new Error("aceitou estragado"); } catch (DataFormatException e) { System.out.println("estragado: " + e.getMessage()); }
        Inflater x = new Inflater(); x.setInput(new byte[]{1, 2, 3, 4});
        try { x.inflate(new byte[9]); throw new Error("aceitou lixo"); } catch (DataFormatException e) { System.out.println("lixo: " + e.getMessage()); }
        x.reset(); x.end(); try { x.inflate(new byte[9]); throw new Error("usou fechado"); } catch (NullPointerException | IllegalStateException e) { }
        try { Deflater d = new Deflater(); d.setInput(new byte[5]); d.deflate(new byte[1]); d.setDictionary(new byte[5]); System.out.println("dicionario tarde: aceitou"); } catch (IllegalArgumentException e) { System.out.println("dicionario tarde: recusou"); }
        // varias linhas ao mesmo tempo, com o coletor de lixo trabalhando
        final Throwable[] err = new Throwable[1]; Thread[] ts = new Thread[6];
        for (int t = 0; t < ts.length; t++) { ts[t] = new Thread(() -> { try { for (int i = 0; i < 60; i++) { byte[] s = samples().get(i % 21); ByteArrayOutputStream o = new ByteArrayOutputStream();
            try (GZIPOutputStream g = new GZIPOutputStream(o)) { g.write(s); } byte[] back = new byte[s.length]; new DataInputStream(new GZIPInputStream(new ByteArrayInputStream(o.toByteArray()))).readFully(back); same(s, back);
            if (i % 20 == 0) System.gc(); } } catch (Throwable e) { err[0] = e; } }); ts[t].start(); }
        for (Thread t : ts) t.join(); if (err[0] != null) throw new Error(err[0]);
        // ByteBuffer direto (so existe do Java 11 em diante)
        String direct = "nao tem";
        try { java.lang.reflect.Method si = Deflater.class.getMethod("setInput", ByteBuffer.class), de = Deflater.class.getMethod("deflate", ByteBuffer.class),
                ii = Inflater.class.getMethod("setInput", ByteBuffer.class), in = Inflater.class.getMethod("inflate", ByteBuffer.class);
            for (int m = 0; m < 8; m++) { byte[] s = samples().get(17); ByteBuffer src = buf(m & 1, s.length), mid = buf(m & 2, s.length + 1000), out = buf(m & 4, s.length);
                src.put(s); ((Buffer) src).flip(); Deflater d = new Deflater(); si.invoke(d, src); d.finish(); while (!d.finished()) de.invoke(d, mid); ((Buffer) mid).flip();
                Inflater i = new Inflater(); ii.invoke(i, mid); while (!i.finished()) in.invoke(i, out); ((Buffer) out).flip(); byte[] r = new byte[s.length]; out.get(r); same(s, r); }
            direct = "certo"; } catch (NoSuchMethodException e) { }
        System.out.println("CERTO: " + n + " combinacoes, buffer direto: " + direct);
    }
    static ByteBuffer buf(int direct, int n) { return direct != 0 ? ByteBuffer.allocateDirect(n) : ByteBuffer.allocate(n); }

    static void quick() throws Exception {
        Random r = new Random(3); byte[] s = new byte[8 << 20]; for (int i = 0; i < s.length; i++) s[i] = (byte) (r.nextInt(6) == 0 ? r.nextInt(40) : i % 97 / 9);
        double w = 1e9, rd = 1e9; byte[] z = null;
        for (int k = 0; k < 5; k++) { long t = System.nanoTime(); z = def(s, 6, 0, false, 8192, null); w = Math.min(w, (System.nanoTime() - t) / 1e6);
            t = System.nanoTime(); same(s, inf(z, s.length, false, 8192, null)); rd = Math.min(rd, (System.nanoTime() - t) / 1e6); }
        System.out.printf(Locale.ROOT, "salvar %.0f ms | ler %.0f ms | %.2f MB%n", w, rd, z.length / 1e6);
    }
    static void bench(String region, String jar) throws Exception {
        List<byte[]> packed = new ArrayList<>(), raw = new ArrayList<>(); long size = 0;
        try (RandomAccessFile f = new RandomAccessFile(region, "r")) { for (int i = 0; i < 1024 && size < 40e6; i++) { f.seek(i * 4L); int loc = f.readInt(); if (loc == 0) continue;
            f.seek((loc >>> 8) * 4096L); int len = f.readInt(); if (f.read() != 2) continue; byte[] z = new byte[len - 1]; f.readFully(z);
            ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] b = new byte[65536]; try (InputStream in = new InflaterInputStream(new ByteArrayInputStream(z))) { int n; while ((n = in.read(b)) > 0) o.write(b, 0, n); }
            packed.add(z); raw.add(o.toByteArray()); size += o.size(); } }
        double read = 1e9, write = 1e9, jarT = 1e9; long out = 0; byte[] b = new byte[8192];
        for (int round = 0; round < 6; round++) {
            long t = System.nanoTime(); for (byte[] z : packed) try (InputStream in = new InflaterInputStream(new ByteArrayInputStream(z))) { while (in.read(b) > 0) { } } read = Math.min(read, (System.nanoTime() - t) / 1e6);
            t = System.nanoTime(); out = 0; for (byte[] r : raw) { ByteArrayOutputStream o = new ByteArrayOutputStream(8192); try (OutputStream d = new DeflaterOutputStream(o)) { d.write(r); } out += o.size(); } write = Math.min(write, (System.nanoTime() - t) / 1e6);
            t = System.nanoTime(); try (ZipFile z = new ZipFile(jar)) { Enumeration<? extends ZipEntry> e = z.entries(); while (e.hasMoreElements()) try (InputStream in = z.getInputStream(e.nextElement())) { while (in.read(b) > 0) { } } } jarT = Math.min(jarT, (System.nanoTime() - t) / 1e6);
        }
        System.out.printf(Locale.ROOT, "chunks %d | ler mundo %.0f ms | salvar mundo %.0f ms | ler jar %.0f ms | tamanho salvo %.2f MB%n", raw.size(), read, write, jarT, out / 1e6);
    }
}
