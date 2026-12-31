package io.github.ripspeedoflife.chaortic;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/** Uma instância: uma versão do jogo com pasta, mods, mundos e ajustes só dela. */
final class Instance {
    private static final String FILE = ".chaortic.json";

    final File home;                                    // onde fica a ficha dela
    final JSONObject info;

    private Instance(File home, JSONObject info) {
        this.home = home;
        this.info = info;
    }

    String name() {
        return info.optString("name", home.getName());
    }

    /** A versão instalada (com o carregador, se tiver). */
    String version() {
        return info.optString("version");
    }

    String mc() {
        return info.optString("mc", version());
    }

    String loader() {
        return info.optString("loader", "vanilla");
    }

    boolean modded() {
        return !loader().equals("vanilla");
    }

    /** A pasta do jogo: mundos, mods, opções. */
    File game() {
        String d = info.optString("dir");
        return d.isEmpty() ? home : new File(home.getParentFile().getParentFile(), d);
    }

    void save() throws IOException {
        Worlds.mkdirs(home);
        File f = new File(home, FILE), part = new File(home, FILE + ".part");
        try (FileOutputStream o = new FileOutputStream(part)) {
            o.write(info.toString().getBytes(StandardCharsets.UTF_8));
        }
        Worlds.replace(part, f);
    }

    void put(String key, Object value) throws IOException {
        try {
            info.put(key, value);
        } catch (JSONException e) {
            throw new IOException(e);
        }
        save();
    }

    static File all(File base) {
        return new File(base, "instancias");
    }

    static Instance open(File base, String folder) throws IOException {
        Mojang.safe(folder);
        File home = new File(all(base), folder);
        try {
            return new Instance(home, new JSONObject(Installer.read(new File(home, FILE))));
        } catch (JSONException e) {
            throw new IOException(e);
        }
    }

    /** A que foi jogada por último vem primeiro. */
    static List<Instance> list(File base) {
        List<Instance> out = new ArrayList<>();
        String[] l = all(base).list();
        if (l != null) for (String n : l) if (new File(all(base), n + "/" + FILE).isFile()) try {
            out.add(open(base, n));
        } catch (IOException ignored) {                 // ficha estragada: as outras continuam aparecendo
        }
        out.sort((a, b) -> Long.compare(b.info.optLong("played"), a.info.optLong("played")));
        return out;
    }

    static Instance create(File base, String name, String version, String mc, String loader) throws IOException {
        Instance i = new Instance(Worlds.free(all(base), name), new JSONObject());
        try {
            i.info.put("name", name).put("version", version).put("mc", mc).put("loader", loader)
                    .put("played", System.currentTimeMillis());
        } catch (JSONException e) {
            throw new IOException(e);
        }
        i.save();
        return i;
    }

    /** Até a 0.3 tudo ficava em uma pasta só, "jogo": as versões baixadas viram instâncias que continuam nela. */
    static void migrate(File base, List<String> versions) throws IOException {
        if (all(base).exists()) return;
        for (String v : versions) {
            Instance i = create(base, v, v, v, "vanilla");
            i.put("dir", "jogo");
        }
        Worlds.mkdirs(all(base));
    }

    /** Vai para a lixeira. Quem usa a pasta antiga em comum só perde a ficha: os mundos ficam. */
    void trash(File bin) throws IOException {
        Worlds.mkdirs(bin);
        File to = Worlds.free(bin, "instancia_" + System.currentTimeMillis() + "_" + home.getName());
        if (!home.renameTo(to)) throw new IOException(to.getPath());
    }
}
