package io.github.ripspeedoflife.chaortic;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

/** Os mundos de uma pasta "saves": listar, copiar, guardar em .zip, trazer de um .zip, lixeira e desfazer. */
final class Worlds {
    private static final int UNDOS = 10;

    static List<File> list(File game) {
        List<File> out = new ArrayList<>();
        File[] all = new File(game, "saves").listFiles();
        if (all != null) for (File w : all) if (new File(w, "level.dat").isFile()) out.add(w);
        out.sort((a, b) -> Long.compare(new File(b, "level.dat").lastModified(), new File(a, "level.dat").lastModified()));
        return out;
    }

    static long size(File f) {
        File[] l = f.listFiles();
        if (l == null) return f.length();
        long n = 0;
        for (File x : l) n += size(x);
        return n;
    }

    /** Um nome de pasta que ainda não existe: "Mundo", "Mundo (2)"... */
    static File free(File in, String name) {
        String clean = name.replaceAll("[^\\p{L}\\p{N} ._()-]", "_").replaceAll("^[. ]+|[. ]+$", "");
        if (clean.isEmpty()) clean = "Mundo";
        if (clean.length() > 60) clean = clean.substring(0, 60).trim();
        File f = new File(in, clean);
        for (int i = 2; f.exists(); i++) f = new File(in, clean + " (" + i + ")");
        return f;
    }

    static void mkdirs(File d) throws IOException {
        if (d != null && !d.isDirectory() && !d.mkdirs() && !d.isDirectory()) throw new IOException(d.getPath());
    }

    static void write(File f, String s) throws IOException {
        mkdirs(f.getParentFile());
        try (OutputStream o = new FileOutputStream(f)) {
            o.write(s.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }
    }

    /** Troca o arquivo pelo novo. O Android troca de uma vez; o Windows, dos testes, só depois de apagar. */
    static void replace(File part, File to) throws IOException {
        if (!part.renameTo(to) && !(to.delete() && part.renameTo(to))) throw new IOException(to.getPath());
    }

    static void pour(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[65536];
        for (int r; (r = in.read(b)) > 0; ) out.write(b, 0, r);
    }

    static void copy(File from, File to) throws IOException {
        if (from.isDirectory()) {
            mkdirs(to);
            String[] names = from.list();
            if (names == null) throw new IOException(from.getPath());
            for (String n : names) if (!n.equals("session.lock")) copy(new File(from, n), new File(to, n));
            return;
        }
        mkdirs(to.getParentFile());
        try (InputStream in = new FileInputStream(from); OutputStream out = new FileOutputStream(to)) {
            pour(in, out);
        }
        to.setLastModified(from.lastModified());
    }

    static void room(File at, long bytes) throws IOException {
        if (at.getUsableSpace() < bytes + (50L << 20)) throw new Installer.NoSpace((bytes >> 20) + 50);
    }

    /** Copia para outra instância (ou a mesma). A cópia só ganha o nome final quando está inteira. */
    static File copyWorld(File world, File game, String name) throws IOException {
        File saves = new File(game, "saves");
        mkdirs(saves);
        room(saves, size(world));
        File part = free(saves, ".copiando"), to = free(saves, name);
        try {
            copy(world, part);
            if (!part.renameTo(to)) throw new IOException(to.getPath());
        } catch (IOException e) {
            Jre.wipe(part);
            throw e;
        }
        return to;
    }

    // ---------- .zip ----------
    static void zip(File world, OutputStream to) throws IOException {
        try (ZipOutputStream z = new ZipOutputStream(to)) {
            z.setLevel(1);                              // as regiões já vêm compactadas
            add(z, world, world.getName());
        }
    }

    private static void add(ZipOutputStream z, File f, String as) throws IOException {
        File[] l = f.listFiles();
        if (l != null) {
            for (File x : l) if (!x.getName().equals("session.lock")) add(z, x, as + "/" + x.getName());
            return;
        }
        ZipEntry e = new ZipEntry(as);
        e.setTime(f.lastModified());
        z.putNextEntry(e);
        try (InputStream in = new FileInputStream(f)) {
            pour(in, z);
        }
        z.closeEntry();
    }

    /** Abre um .zip com um mundo dentro (em qualquer pasta) e devolve a pasta nova. */
    static File unzip(InputStream from, File game, String name) throws IOException {
        File saves = new File(game, "saves");
        mkdirs(saves);
        File part = free(saves, ".abrindo");
        try {
            extract(from, part);
            File world = find(part, 4);
            if (world == null) throw new IOException("level.dat");
            File to = free(saves, world.equals(part) ? name : world.getName());
            if (!world.renameTo(to)) throw new IOException(to.getPath());
            return to;
        } finally {
            if (part.exists()) Jre.wipe(part);
        }
    }

    static void extract(InputStream from, File to) throws IOException {
        mkdirs(to);
        try (ZipInputStream z = new ZipInputStream(new BufferedInputStream(from))) {
            long left = to.getUsableSpace() - (50L << 20);
            byte[] b = new byte[65536];
            for (ZipEntry e; (e = z.getNextEntry()) != null; ) {
                String n = e.getName().replace('\\', '/');
                if (e.isDirectory() || n.endsWith("/")) continue;
                Mojang.safe(n);
                File f = new File(to, n);
                mkdirs(f.getParentFile());
                try (OutputStream o = new FileOutputStream(f)) {
                    for (int r; (r = z.read(b)) > 0; ) {
                        if ((left -= r) < 0) throw new Installer.NoSpace(50);
                        o.write(b, 0, r);
                    }
                }
            }
        }
    }

    private static File find(File in, int depth) {
        if (new File(in, "level.dat").isFile()) return in;
        File[] l = in.listFiles();
        if (depth > 0 && l != null) for (File x : l) {
            File f = x.isDirectory() ? find(x, depth - 1) : null;
            if (f != null) return f;
        }
        return null;
    }

    // ---------- desfazer ----------
    /** Onde ficam os originais do que foi mudado neste mundo. */
    static File undoDir(File world) {
        return new File(world.getParentFile().getParentFile(), ".chaortic/desfazer/" + world.getName());
    }

    static void keep(File undo, File world, Collection<String> files) throws IOException {
        long t = System.currentTimeMillis();
        while (new File(undo, "" + t).exists()) t++;
        File at = new File(undo, "" + t);
        for (String rel : files) copy(new File(world, rel), new File(at, rel));
        List<File> all = undos(undo);
        for (int i = 0; i < all.size() - UNDOS; i++) Jre.wipe(all.get(i));
    }

    /** Do mais velho para o mais novo. */
    static List<File> undos(File undo) {
        List<File> out = new ArrayList<>();
        File[] l = undo.listFiles();
        if (l != null) for (File f : l) if (f.getName().matches("\\d{1,18}")) out.add(f);
        out.sort((a, b) -> Long.compare(Long.parseLong(a.getName()), Long.parseLong(b.getName())));
        return out;
    }

    static void undo(File world) throws IOException {
        List<File> all = undos(undoDir(world));
        if (all.isEmpty()) return;
        File last = all.get(all.size() - 1);
        File[] l = last.listFiles();
        if (l != null) for (File f : l) copy(f, new File(world, f.getName()));
        Jre.wipe(last);
    }

    // ---------- lixeira ----------
    static void trash(File world, File bin) throws IOException {
        mkdirs(bin);
        File to = free(bin, System.currentTimeMillis() + "_" + world.getName());
        if (!world.renameTo(to)) throw new IOException(to.getPath());
    }

    static List<File> trashed(File bin) {
        List<File> out = new ArrayList<>();
        File[] l = bin.listFiles();
        if (l != null) for (File f : l) if (f.getName().matches("\\d+_.*")) out.add(f);
        out.sort((a, b) -> b.getName().compareTo(a.getName()));
        return out;
    }

    static String trashName(File f) {
        return f.getName().replaceFirst("^\\d+_", "");
    }

    static File restore(File f, File game) throws IOException {
        File saves = new File(game, "saves");
        mkdirs(saves);
        File to = free(saves, trashName(f));
        if (!f.renameTo(to)) throw new IOException(to.getPath());
        return to;
    }

    private Worlds() {
    }
}
