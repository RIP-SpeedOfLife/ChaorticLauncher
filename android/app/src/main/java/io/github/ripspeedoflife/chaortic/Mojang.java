package io.github.ripspeedoflife.chaortic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Lê a lista de versões da Mojang e diz quais arquivos cada versão precisa. */
final class Mojang {
    static String manifest = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json";
    static String resources = "https://resources.download.minecraft.net/";

    record Version(String id, String type, String url, String sha1, String date) {
        boolean release() {
            return type.equals("release");
        }
    }

    record Item(String url, String path, String sha1, long size) {
    }

    private static final Item JNA = new Item("https://repo1.maven.org/maven2/net/java/dev/jna/jna/5.19.1/jna-5.19.1.jar",
            "libraries/net/java/dev/jna/jna/5.19.1/jna-5.19.1.jar", "ca303052cd617c1af2e2c8d344c98a706fb63143", 1950853);

    static List<Version> parseVersions(String text) throws JSONException {
        JSONArray a = new JSONObject(text).getJSONArray("versions");
        List<Version> out = new ArrayList<>(a.length());
        for (int i = 0; i < a.length(); i++) {
            JSONObject v = a.getJSONObject(i);
            String date = v.optString("releaseTime");
            out.add(new Version(v.getString("id"), v.optString("type"), v.getString("url"),
                    v.optString("sha1"), date.length() >= 10 ? date.substring(0, 10) : ""));
        }
        return out;
    }

    /** Regras "allow/disallow" do JSON, como se o sistema fosse Linux (o mais perto do Android). */
    static boolean allowed(JSONArray rules) {
        if (rules == null || rules.length() == 0) return true;
        boolean ok = false;
        for (int i = 0; i < rules.length(); i++) {
            JSONObject r = rules.optJSONObject(i);
            if (r == null || r.has("features")) continue;
            JSONObject os = r.optJSONObject("os");
            if (os != null && (!os.optString("name", "linux").equals("linux") || os.has("arch"))) continue;
            ok = r.optString("action").equals("allow");
        }
        return ok;
    }

    /** Jar do jogo, bibliotecas e lista de assets. As partes nativas de PC ficam de fora. */
    static List<Item> gameFiles(JSONObject v) throws JSONException, IOException {
        Map<String, Item> out = new LinkedHashMap<>();
        String id = v.optString("jar", v.getString("id"));             // com Fabric ou Forge, o jogo é o da versão original
        JSONObject c = v.getJSONObject("downloads").getJSONObject("client");
        add(out, c, "versions/" + id + "/" + id + ".jar");
        JSONArray libs = v.optJSONArray("libraries");
        for (int i = 0; libs != null && i < libs.length(); i++) {
            JSONObject l = libs.getJSONObject(i);
            if (l.optString("name").contains(":natives-") || !allowed(l.optJSONArray("rules"))) continue;
            JSONObject d = l.optJSONObject("downloads");
            JSONObject art = d == null ? null : d.optJSONObject("artifact");
            if (art == null) continue;
            // a JNA confere se a parte nativa é da versão dela, e a que existe para Android é uma só
            if (l.optString("name").startsWith("net.java.dev.jna:jna:")) out.put(JNA.path(), JNA);
            else add(out, art, "libraries/" + art.getString("path"));
        }
        JSONObject x = v.optJSONObject("assetIndex");
        if (x != null) add(out, x, "assets/indexes/" + x.getString("id") + ".json");
        JSONObject log = v.optJSONObject("logging");
        log = log == null ? null : log.optJSONObject("client");
        log = log == null ? null : log.optJSONObject("file");
        if (log != null) add(out, log, "assets/log_configs/" + log.getString("id"));
        return new ArrayList<>(out.values());
    }

    static Collection<Item> assetFiles(JSONObject index) throws JSONException, IOException {
        Map<String, Item> out = new LinkedHashMap<>();
        JSONObject o = index.getJSONObject("objects");
        for (java.util.Iterator<String> it = o.keys(); it.hasNext(); ) {
            JSONObject a = o.getJSONObject(it.next());
            String h = a.getString("hash");
            if (!h.matches("[0-9a-f]{40}")) throw new IOException("hash");
            String p = h.substring(0, 2) + "/" + h;
            out.put(h, new Item(resources + p, "assets/objects/" + p, h, a.optLong("size")));
        }
        return out.values();
    }

    private static void add(Map<String, Item> out, JSONObject d, String path)
            throws JSONException, IOException {
        safe(path);
        out.put(path, new Item(d.optString("url"), path, d.optString("sha1"), d.optLong("size")));
    }

    /** Nenhum caminho vindo da internet pode sair da pasta do jogo. */
    static void safe(String path) throws IOException {
        if (path.startsWith("/") || path.contains("\\") || path.contains(":")) throw new IOException(path);
        for (String s : path.split("/", -1))
            if (s.isEmpty() || s.equals(".") || s.equals("..")) throw new IOException(path);
    }

    static File jsonFile(File root, String id) {
        return new File(root, "versions/" + id + "/" + id + ".json");
    }

    private Mojang() {
    }
}
