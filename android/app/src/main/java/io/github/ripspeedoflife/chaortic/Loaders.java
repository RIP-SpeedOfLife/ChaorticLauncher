package io.github.ripspeedoflife.chaortic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Fabric, Quilt, Forge e NeoForge: escolhe a versão, instala e junta com a versão original do jogo. */
final class Loaders {
    static final String[] KINDS = {"vanilla", "fabric", "quilt", "forge", "neoforge"};
    static final String[] NAMES = {"Minecraft", "Fabric", "Quilt", "Forge", "NeoForge"};
    static String fabric = "https://meta.fabricmc.net/v2/versions/loader/";
    static String quilt = "https://meta.quiltmc.org/v3/versions/loader/";
    static String forge = "https://files.minecraftforge.net/net/minecraftforge/forge/";
    static String forgeMaven = "https://maven.minecraftforge.net/";
    static String neoList = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge";
    static String neoMaven = "https://maven.neoforged.net/releases/";
    private static final String MOJANG = "https://libraries.minecraft.net/";

    /** Não existe esse carregador para essa versão do jogo. */
    static final class Missing extends IOException {
        Missing(String what) {
            super(what);
        }
    }

    /** Roda o instalador oficial do Forge em um Java separado. */
    interface Runner {
        void run(JSONObject base, File jar, File root) throws Exception;
    }

    static String name(String kind) {
        for (int i = 0; i < KINDS.length; i++) if (KINDS[i].equals(kind)) return NAMES[i];
        return kind;
    }

    // ---------- escolher ----------
    /** A versão recomendada do carregador; {@link Missing} se não houver. */
    static String best(String kind, String mc) throws IOException, JSONException {
        String v = switch (kind) {
            case "fabric" -> firstStable(json(fabric + mc), kind, mc);
            case "quilt" -> firstStable(json(quilt + mc), kind, mc);
            case "forge" -> forgeVersion(new JSONObject(Installer.get(forge + "maven-metadata.json")),
                    new JSONObject(Installer.get(forge + "promotions_slim.json")), mc);
            case "neoforge" -> neoVersion(new JSONObject(Installer.get(neoList)).getJSONArray("versions"), mc);
            default -> "";
        };
        if (v == null) throw new Missing(name(kind) + " " + mc);
        return v;
    }

    private static JSONArray json(String url) throws IOException, JSONException {
        try {
            return new JSONArray(Installer.get(url));
        } catch (IOException e) {
            if (String.valueOf(e.getMessage()).matches("HTTP 40[04]")) return new JSONArray();
            throw e;
        }
    }

    static String firstStable(JSONArray a, String kind, String mc) throws JSONException {
        String any = null;
        for (int i = 0; i < a.length(); i++) {
            JSONObject l = a.getJSONObject(i).getJSONObject("loader");
            String v = l.getString("version");
            if (l.has("stable") ? l.getBoolean("stable") : !v.contains("-")) return v;
            if (any == null) any = v;
        }
        return any;
    }

    /** Devolve o nome inteiro do Maven, ex.: 1.7.10-10.13.4.1614-1.7.10. Antes da 1.6 os arquivos dele não existem mais. */
    static String forgeVersion(JSONObject all, JSONObject promos, String mc) throws JSONException {
        JSONArray l = all.optJSONArray(mc);
        if (l == null || l.length() == 0 || mc.matches("1\\.[0-5]([._].*)?")) return null;
        JSONObject p = promos.getJSONObject("promos");
        String want = p.optString(mc + "-recommended", p.optString(mc + "-latest"));
        for (int i = 0; !want.isEmpty() && i < l.length(); i++) {
            String v = l.getString(i);
            if (v.equals(mc + "-" + want) || v.startsWith(mc + "-" + want + "-")) return v;
        }
        return l.getString(l.length() - 1);
    }

    /** 1.21.1 -> 21.1.x; 26.4.1 -> 26.4.1.x; 26.3 -> 26.3.0.x. Prefere as que não são beta. */
    static String neoVersion(JSONArray all, String mc) throws JSONException {
        String[] n = mc.split("\\.");
        if (!mc.matches("\\d+\\.\\d+(\\.\\d+)?")) return null;
        String start = n[0].equals("1") ? n[1] + "." + (n.length > 2 ? n[2] : "0") + "."
                : n[0] + "." + n[1] + "." + (n.length > 2 ? n[2] : "0") + ".";
        String beta = null, good = null;
        for (int i = 0; i < all.length(); i++) {
            String v = all.getString(i);
            if (!v.startsWith(start)) continue;
            if (v.contains("-")) beta = v;
            else good = v;
        }
        return good != null ? good : beta;
    }

    // ---------- instalar ----------
    /** A versão original já tem de estar baixada. Devolve o nome da versão nova. */
    static String install(Installer job, File root, String kind, String mc, String version, Runner runner) throws Exception {
        JSONObject base = new JSONObject(Installer.read(Mojang.jsonFile(root, mc))), child;
        if (kind.equals("fabric") || kind.equals("quilt"))
            child = new JSONObject(Installer.get((kind.equals("fabric") ? fabric : quilt) + mc + "/" + version + "/profile/json"));
        else child = byInstaller(job, root, base, kind, version, runner);
        child.put("id", child.getString("id").replaceAll("[^A-Za-z0-9._+-]", "_"));
        String id = child.getString("id");
        Mojang.safe(id);
        if (id.equals(mc)) throw new IOException(id);
        JSONObject all = merge(child, base);
        checksums(all.getJSONArray("libraries"));
        Worlds.write(Mojang.jsonFile(root, id), all.toString());
        job.fill(all);
        return id;
    }

    private static JSONObject byInstaller(Installer job, File root, JSONObject base, String kind, String version,
                                          Runner runner) throws Exception {
        String path = kind.equals("forge") ? "net/minecraftforge/forge/" + version + "/forge-" + version + "-installer.jar"
                : "net/neoforged/neoforge/" + version + "/neoforge-" + version + "-installer.jar";
        String url = (kind.equals("forge") ? forgeMaven : neoMaven) + path;
        Mojang.Item item = new Mojang.Item(url, "instaladores/" + path.substring(path.lastIndexOf('/') + 1), sha1(url), 0);
        job.fetch(item);
        File jar = new File(root, item.path());
        try (ZipFile z = new ZipFile(jar)) {
            JSONObject p = new JSONObject(entry(z, "install_profile.json"));
            if (p.has("versionInfo")) {                             // até a 1.12.1: é só copiar um arquivo
                JSONObject in = p.getJSONObject("install"), v = p.getJSONObject("versionInfo");
                String to = "libraries/" + mavenPath(in.getString("path"));
                Mojang.safe(to);
                File out = new File(root, to);
                Worlds.mkdirs(out.getParentFile());
                ZipEntry e = z.getEntry(in.getString("filePath"));
                if (e == null) throw new IOException(in.getString("filePath"));
                try (InputStream i = z.getInputStream(e); FileOutputStream o = new FileOutputStream(out)) {
                    Worlds.pour(i, o);
                }
                JSONArray libs = v.getJSONArray("libraries");
                for (int i = 0; i < libs.length(); i++)
                    if (libs.getJSONObject(i).getString("name").equals(in.getString("path")))
                        libs.getJSONObject(i).put("local", true);
                return v;
            }
            String id = p.getString("version");
            Mojang.safe(id);
            File profiles = new File(root, "launcher_profiles.json");       // o instalador só abre se isto existir
            if (!profiles.isFile()) Worlds.write(profiles, "{\"profiles\":{}}");
            runner.run(base, jar, root);
            File made = Mojang.jsonFile(root, id);
            if (!made.isFile()) throw new IOException(name(kind) + ": " + id);
            return new JSONObject(entry(z, p.getString("json").replaceFirst("^/", "")));
        }
    }

    private static String entry(ZipFile z, String name) throws IOException {
        ZipEntry e = z.getEntry(name);
        if (e == null) throw new IOException(name);
        java.io.ByteArrayOutputStream o = new java.io.ByteArrayOutputStream();
        try (InputStream i = z.getInputStream(e)) {
            Worlds.pour(i, o);
        }
        return o.toString("UTF-8");
    }

    // ---------- juntar ----------
    /** grupo:nome:versão[:parte][@tipo] -> caminho no Maven */
    static String mavenPath(String name) {
        String ext = "jar";
        int at = name.indexOf('@');
        if (at >= 0) {
            ext = name.substring(at + 1);
            name = name.substring(0, at);
        }
        String[] n = name.split(":");
        return n[0].replace('.', '/') + "/" + n[1] + "/" + n[2] + "/" + n[1] + "-" + n[2] + (n.length > 3 ? "-" + n[3] : "") + "." + ext;
    }

    private static String key(String name) {
        String[] n = name.replaceFirst("@.*", "").split(":");
        return n.length < 3 ? name : n[0] + ":" + n[1] + (n.length > 3 ? ":" + n[3] : "");
    }

    /** O que o carregador traz vale mais; o resto vem do jogo. O campo "jar" diz de qual versão é o jogo. */
    static JSONObject merge(JSONObject child, JSONObject base) throws JSONException {
        JSONObject out = new JSONObject(base.toString());
        out.put("id", child.getString("id")).put("jar", base.getString("id"));
        if (child.has("mainClass")) out.put("mainClass", child.getString("mainClass"));
        if (child.has("minecraftArguments")) out.put("minecraftArguments", child.getString("minecraftArguments"));
        JSONObject a = child.optJSONObject("arguments");
        JSONArray game = a == null ? null : a.optJSONArray("game"), jvm = a == null ? null : a.optJSONArray("jvm");
        if (game != null) {
            JSONObject mine = out.optJSONObject("arguments");
            if (mine == null) out.put("arguments", mine = new JSONObject());
            JSONArray all = mine.optJSONArray("game");
            if (all == null) mine.put("game", all = new JSONArray());
            for (int i = 0; i < game.length(); i++) all.put(game.get(i));
        }
        if (jvm != null) out.put("loaderJvm", jvm);

        Map<String, JSONObject> theirs = new LinkedHashMap<>(), libs = new LinkedHashMap<>();
        JSONArray b = base.optJSONArray("libraries"), c = child.optJSONArray("libraries");
        for (int i = 0; b != null && i < b.length(); i++) theirs.put(b.getJSONObject(i).getString("name"), b.getJSONObject(i));
        for (int i = 0; c != null && i < c.length(); i++) {
            JSONObject l = c.getJSONObject(i);
            String name = l.getString("name");
            if (theirs.containsKey(name) || l.has("natives") || l.has("clientreq") && !l.getBoolean("clientreq")) continue;
            libs.put(key(name), plain(l));
        }
        List<JSONObject> order = new ArrayList<>(libs.values());
        for (JSONObject l : theirs.values()) if (!libs.containsKey(key(l.getString("name")))) order.add(l);
        out.put("libraries", new JSONArray(order));
        return out;
    }

    /** Fabric e Forge antigo só dizem nome e site: deixa no formato da Mojang. */
    private static JSONObject plain(JSONObject l) throws JSONException {
        if (l.has("downloads")) return l;
        String path = mavenPath(l.getString("name")), url = l.optString("url", MOJANG);
        if (url.isEmpty()) url = MOJANG;
        url = url.replaceFirst("^http:", "https:").replace("https://files.minecraftforge.net/maven", forgeMaven);
        if (!url.endsWith("/")) url += "/";
        JSONObject art = new JSONObject().put("path", path).put("url", l.optBoolean("local") ? "" : url.replaceAll("(?<!:)//+", "/") + path)
                .put("sha1", l.optString("sha1")).put("size", l.optLong("size"));
        return new JSONObject().put("name", l.getString("name")).put("downloads", new JSONObject().put("artifact", art));
    }

    /** Quem não diz a soma do arquivo publica um .sha1 ao lado dele. */
    private static void checksums(JSONArray libs) throws JSONException {
        for (int i = 0; i < libs.length(); i++) {
            JSONObject d = libs.getJSONObject(i).optJSONObject("downloads"), a = d == null ? null : d.optJSONObject("artifact");
            if (a != null && a.optString("sha1").isEmpty() && !a.optString("url").isEmpty()) a.put("sha1", sha1(a.getString("url")));
        }
    }

    private static String sha1(String url) {
        try {
            String s = Installer.get(url + ".sha1").trim().split("\\s")[0].toLowerCase(java.util.Locale.ROOT);
            return s.matches("[0-9a-f]{40}") ? s : "";
        } catch (IOException e) {
            return "";
        }
    }

    private Loaders() {
    }
}
