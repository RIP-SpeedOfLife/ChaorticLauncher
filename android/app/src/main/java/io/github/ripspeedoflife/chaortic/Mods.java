package io.github.ripspeedoflife.chaortic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** Mods, texturas e shaders: o que está na pasta, e buscar e instalar pelo Modrinth com o que cada um precisa. */
final class Mods {
    static String api = "https://api.modrinth.com/v2";
    static final String OFF = ".disabled";
    /** Tipos do Modrinth e a pasta de cada um. A de data packs fica dentro do mundo, não da instância. */
    static final String[] TYPES = {"mod", "resourcepack", "shader", "datapack"}, DIRS = {"mods", "resourcepacks", "shaderpacks", "datapacks"};
    static final int PAGE = 30;
    private static final String INDEX = ".modrinth.json";

    record Hit(String id, String title, String text, long downloads, String author, String icon) {
    }

    record Mod(File file, String id, String name, String version, Set<String> needs) {
        boolean on() {
            return !file.getName().endsWith(OFF);
        }
    }

    static File dir(File game, String type) {
        for (int i = 0; i < TYPES.length; i++) if (TYPES[i].equals(type)) return new File(game, DIRS[i]);
        throw new IllegalArgumentException(type);
    }

    // ---------- na pasta ----------
    static List<Mod> list(File game, String type) {
        List<Mod> out = new ArrayList<>();
        File[] l = dir(game, type).listFiles();
        if (l != null) for (File f : l) {
            String n = f.getName().toLowerCase(Locale.ROOT).replaceFirst("\\.disabled$", "");
            if (f.isFile() && (n.endsWith(".jar") || !type.equals("mod") && n.endsWith(".zip"))) out.add(read(f));
        }
        out.sort((a, b) -> a.name().compareToIgnoreCase(b.name()));
        return out;
    }

    private static final Pattern ID = Pattern.compile("(?m)^\\s*modId\\s*=\\s*[\"']([^\"']+)[\"']"),
            TITLE = Pattern.compile("(?m)^\\s*displayName\\s*=\\s*[\"']([^\"']+)[\"']"),
            VERSION = Pattern.compile("(?m)^\\s*version\\s*=\\s*[\"']([^\"']+)[\"']");

    /** Lê o nome e as dependências de dentro do arquivo; se não der, fica o nome do arquivo. */
    static Mod read(File f) {
        String plain = f.getName().replaceFirst("\\.disabled$", "").replaceFirst("\\.(jar|zip)$", "");
        Set<String> needs = new HashSet<>();
        try (ZipFile z = new ZipFile(f)) {
            String j = entry(z, "fabric.mod.json");
            if (j != null) {
                JSONObject o = new JSONObject(j.replace("\n", " ").replace("\t", " "));
                JSONObject d = o.optJSONObject("depends");
                if (d != null) for (java.util.Iterator<String> k = d.keys(); k.hasNext(); ) needs.add(k.next());
                return new Mod(f, o.optString("id"), o.optString("name", o.optString("id", plain)), o.optString("version"), needs);
            }
            String q = entry(z, "quilt.mod.json");
            if (q != null) {
                JSONObject o = new JSONObject(q).getJSONObject("quilt_loader"), m = o.optJSONObject("metadata");
                JSONArray d = o.optJSONArray("depends");
                for (int i = 0; d != null && i < d.length(); i++)
                    needs.add(d.get(i) instanceof JSONObject x ? x.optString("id") : d.getString(i));
                return new Mod(f, o.optString("id"), m == null ? o.optString("id") : m.optString("name", o.optString("id")),
                        o.optString("version"), needs);
            }
            String t = entry(z, "META-INF/neoforge.mods.toml");
            if (t == null) t = entry(z, "META-INF/mods.toml");
            if (t != null) {
                String[] parts = t.split("(?m)^\\s*\\[\\[\\s*dependencies");
                for (int i = 1; i < parts.length; i++)
                    if (!parts[i].matches("(?s).*(mandatory\\s*=\\s*false|type\\s*=\\s*[\"'](?!required)).*")) needs.add(first(ID, parts[i], ""));
                return new Mod(f, first(ID, parts[0], ""), first(TITLE, parts[0], plain), first(VERSION, parts[0], "").replaceFirst("^\\$\\{.*", ""), needs);
            }
            String m = entry(z, "mcmod.info");
            if (m != null) {
                JSONArray a = m.trim().startsWith("[") ? new JSONArray(m) : new JSONObject(m).getJSONArray("modList");
                JSONObject o = a.getJSONObject(0);
                JSONArray d = o.optJSONArray("requiredMods");
                for (int i = 0; d != null && i < d.length(); i++) needs.add(d.getString(i).replaceFirst("@.*", ""));
                return new Mod(f, o.optString("modid"), o.optString("name", plain), o.optString("version"), needs);
            }
        } catch (IOException | JSONException | RuntimeException ignored) {      // arquivo fora do padrão
        }
        return new Mod(f, "", plain, "", needs);
    }

    private static String first(Pattern p, String s, String or) {
        Matcher m = p.matcher(s);
        return m.find() ? m.group(1) : or;
    }

    private static String entry(ZipFile z, String name) throws IOException {
        ZipEntry e = z.getEntry(name);
        if (e == null || e.getSize() > 1 << 20) return null;
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        try (InputStream in = z.getInputStream(e)) {
            Worlds.pour(in, o);
        }
        return o.toString("UTF-8");
    }

    /** Os mods ligados que dizem precisar deste. É só um aviso: quem decide é a pessoa. */
    static List<Mod> neededBy(List<Mod> all, Mod m) {
        List<Mod> out = new ArrayList<>();
        if (!m.id().isEmpty()) for (Mod o : all) if (o != m && o.on() && o.needs().contains(m.id())) out.add(o);
        return out;
    }

    static void set(Mod m, boolean on) throws IOException {
        if (m.on() == on) return;
        String n = m.file().getName();
        File to = new File(m.file().getParentFile(), on ? n.substring(0, n.length() - OFF.length()) : n + OFF);
        if (to.exists() || !m.file().renameTo(to)) throw new IOException(to.getName());
    }

    static void remove(Mod m, File bin) throws IOException {
        Worlds.mkdirs(bin);
        File to = Worlds.free(bin, "mod_" + System.currentTimeMillis() + "_" + m.file().getName());
        if (!m.file().renameTo(to)) throw new IOException(to.getName());
    }

    // ---------- Modrinth ----------
    private static String q(String s) throws IOException {
        return URLEncoder.encode(s, "UTF-8");
    }

    private static String loaders(String loader) {
        return loader.equals("quilt") ? "\"quilt\",\"fabric\"" : "\"" + loader + "\"";
    }

    static List<Hit> search(String text, String mc, String loader, String type, String category, String sort, int offset)
            throws IOException, JSONException {
        String f = "[[\"project_type:" + type + "\"],[\"versions:" + mc + "\"]"
                + (!type.equals("mod") ? "" : loader.equals("quilt") ? ",[\"categories:quilt\",\"categories:fabric\"]"
                : ",[\"categories:" + loader + "\"]") + (category.isEmpty() ? "" : ",[\"categories:" + category + "\"]") + "]";
        JSONArray a = new JSONObject(Installer.get(api + "/search?limit=" + PAGE + "&offset=" + offset + "&index=" + sort
                + "&query=" + q(text) + "&facets=" + q(f))).getJSONArray("hits");
        List<Hit> out = new ArrayList<>();
        for (int i = 0; i < a.length(); i++) {
            JSONObject h = a.getJSONObject(i);
            out.add(new Hit(h.getString("project_id"), h.optString("title"), h.optString("description"), h.optLong("downloads"),
                    h.optString("author"), h.optString("icon_url")));
        }
        return out;
    }

    /** Prefere final a beta e beta a alfa; entre iguais, a mais nova. */
    static JSONObject pick(JSONArray versions) throws JSONException {
        JSONObject best = null;
        for (int i = 0; i < versions.length(); i++) {
            JSONObject v = versions.getJSONObject(i);
            if (best == null || rank(v) < rank(best) || rank(v) == rank(best)
                    && v.optString("date_published").compareTo(best.optString("date_published")) > 0) best = v;
        }
        return best;
    }

    private static int rank(JSONObject v) {
        return switch (v.optString("version_type")) {
            case "release" -> 0;
            case "beta" -> 1;
            default -> 2;
        };
    }

    private static JSONObject index(File dir) {
        try {
            return new JSONObject(Installer.read(new File(dir, INDEX)));
        } catch (IOException | JSONException e) {
            return new JSONObject();
        }
    }

    /** Os projetos do Modrinth que já estão aqui, ligados ou não. */
    static Set<String> have(File game, String type) {
        Set<String> out = new HashSet<>();
        File dir = dir(game, type);
        JSONObject x = index(dir);
        for (java.util.Iterator<String> k = x.keys(); k.hasNext(); ) {
            String id = k.next(), f = x.optString(id);
            if (new File(dir, f).isFile() || new File(dir, f + OFF).isFile()) out.add(id);
        }
        return out;
    }

    /** Instala um projeto e tudo o que ele exige. Devolve os arquivos novos; vazio = não existe para esta versão. */
    static List<String> install(Installer job, File game, String project, String mc, String loader, String type, File bin)
            throws Exception {
        List<String> out = new ArrayList<>();
        install(job, game, project, mc, loader, type, bin, new HashSet<>(), false, out);
        return out;
    }

    private static void install(Installer job, File game, String project, String mc, String loader, String type, File bin,
                                Set<String> seen, boolean needed, List<String> out) throws Exception {
        if (!seen.add(project)) return;
        String url = api + "/project/" + q(project) + "/version?game_versions=" + q("[\"" + mc + "\"]")
                + (type.equals("mod") ? "&loaders=" + q("[" + loaders(loader) + "]") : type.equals("datapack") ? "&loaders=" + q("[\"datapack\"]") : "");
        JSONArray all;
        try {
            all = new JSONArray(Installer.get(url));
        } catch (IOException e) {
            if (String.valueOf(e.getMessage()).equals("HTTP 404")) return;
            throw e;
        }
        JSONObject v = pick(all);
        if (v == null) return;
        String id = v.getString("project_id");
        if (!id.equals(project) && !seen.add(id)) return;
        File dir = dir(game, type);
        Worlds.mkdirs(dir);
        JSONObject x = index(dir);
        String old = x.optString(id);
        if (needed && !old.isEmpty()) {                     // já tem: só liga se estiver desligado
            if (new File(dir, old).isFile()) return;
            File off = new File(dir, old + OFF);
            if (off.isFile() && off.renameTo(new File(dir, old))) return;
        }
        JSONObject f = primary(v);
        if (f == null) return;
        String name = f.getString("filename");
        Mojang.safe(name);
        if (name.contains("/")) throw new IOException(name);
        Installer in = job.at(dir);
        in.fetch(new Mojang.Item(f.getString("url"), name, f.getJSONObject("hashes").getString("sha1"), f.optLong("size")));
        if (type.equals("mod") && needed && duplicate(dir, name)) {     // a pessoa já tinha posto à mão
            new File(dir, name).delete();
            return;
        }
        for (String o : new String[]{old, old + OFF, name + OFF})       // a versão antiga vai para a lixeira
            if (!old.isEmpty() || o.equals(name + OFF))
                if (!o.equals(name) && new File(dir, o).isFile()) remove(read(new File(dir, o)), bin);
        x.put(id, name);
        try (FileOutputStream o = new FileOutputStream(new File(dir, INDEX))) {
            o.write(x.toString().getBytes(StandardCharsets.UTF_8));
        }
        out.add(name);
        JSONArray deps = v.optJSONArray("dependencies");
        for (int i = 0; type.equals("mod") && deps != null && i < deps.length(); i++) {
            JSONObject d = deps.getJSONObject(i);
            if (!d.optString("dependency_type").equals("required")) continue;
            String p = d.isNull("project_id") ? "" : d.optString("project_id");
            if (p.isEmpty() && !d.isNull("version_id"))                 // alguns apontam só a versão
                p = new JSONObject(Installer.get(api + "/version/" + q(d.getString("version_id")))).getString("project_id");
            if (!p.isEmpty()) install(job, game, p, mc, loader, type, bin, seen, true, out);
        }
    }

    /** Uma versão mais nova no Modrinth para um arquivo que está na pasta. */
    record Update(Mod mod, JSONObject version) {
    }

    /** Pergunta pelo código de cada arquivo: acha também os que a pessoa pôs à mão. */
    static List<Update> updates(File game, String type, String mc, String loader) throws Exception {
        java.util.Map<String, Mod> by = new java.util.LinkedHashMap<>();
        for (Mod m : list(game, type)) by.put(Installer.sha1(m.file()), m);
        List<Update> out = new ArrayList<>();
        if (by.isEmpty()) return out;
        JSONObject ask = new JSONObject().put("hashes", new JSONArray(by.keySet())).put("algorithm", "sha1")
                .put("game_versions", new JSONArray().put(mc));
        if (type.equals("mod")) ask.put("loaders", new JSONArray("[" + loaders(loader) + "]"));
        JSONObject got = new JSONObject(Installer.post(api + "/version_files/update", ask.toString()));
        for (java.util.Map.Entry<String, Mod> e : by.entrySet()) {
            JSONObject v = got.optJSONObject(e.getKey());
            if (v != null && v.getJSONArray("files").length() > 0 && !v.getJSONArray("files").toString().contains(e.getKey()))
                out.add(new Update(e.getValue(), v));
        }
        return out;
    }

    /** Troca o arquivo pela versão nova, ligado ou desligado como estava. O antigo vai para a lixeira. */
    static void update(Installer job, Update u, File bin) throws Exception {
        File dir = u.mod().file().getParentFile();
        JSONObject f = primary(u.version());
        String name = f.getString("filename"), end = u.mod().on() ? "" : OFF;
        Mojang.safe(name);
        if (name.contains("/")) throw new IOException(name);
        String tmp = name + ".baixando";
        job.at(dir).fetch(new Mojang.Item(f.getString("url"), tmp, f.getJSONObject("hashes").getString("sha1"), f.optLong("size")));
        remove(u.mod(), bin);
        File to = new File(dir, name + end);
        if (to.exists()) remove(read(to), bin);
        if (!new File(dir, tmp).renameTo(to)) throw new IOException(name);
        JSONObject x = index(dir).put(u.version().getString("project_id"), name);
        Worlds.write(new File(dir, INDEX), x.toString());
    }

    private static JSONObject primary(JSONObject v) throws JSONException {
        JSONArray files = v.getJSONArray("files");
        JSONObject f = null;
        for (int i = 0; i < files.length(); i++)
            if (f == null || files.getJSONObject(i).optBoolean("primary") && !f.optBoolean("primary")) f = files.getJSONObject(i);
        return f;
    }

    /** Já existe outro arquivo ligado com o mesmo mod dentro? Dois iguais não deixam o jogo abrir. */
    private static boolean duplicate(File dir, String name) {
        Mod now = read(new File(dir, name));
        File[] l = dir.listFiles();
        if (!now.id().isEmpty() && l != null) for (File f : l)
            if (f.getName().endsWith(".jar") && !f.getName().equals(name) && read(f).id().equals(now.id())) return true;
        return false;
    }

    private Mods() {
    }
}
