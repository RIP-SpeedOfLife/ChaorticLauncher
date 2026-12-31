package io.github.ripspeedoflife.chaortic;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** O que deixa uma instância mais leve no celular, e como desfazer. */
final class Boost {
    static final String[] LEVELS = {"weak", "fast", "fair"};

    /** Mods de desempenho que valem a pena em aparelho móvel: o primeiro que existir para a versão. Nenhum muda o jogo. */
    static final String[][] MODS = {{"sodium", "embeddium"}, {"lithium", "radium"}, {"ferrite-core"}, {"entityculling"},
            {"immediatelyfast"}, {"badoptimizations"}, {"scalablelux", "starlight"}, {"clumps"},
            {"modernfix", "memoryleakfix"}, {"ksyxis"}, {"krypton"}, {"dynamic-fps"}};

    /** Os nomes mudaram com o tempo: só vale a linha que o próprio jogo escreveu. */
    static Map<String, String> level(String name) {
        Map<String, String> m = new LinkedHashMap<>();
        int n = name.equals("weak") ? 0 : name.equals("fast") ? 1 : 2;
        m.put("renderDistance", new String[]{"4", "6", "8"}[n]);
        m.put("simulationDistance", new String[]{"5", "5", "6"}[n]);
        m.put("maxFps", new String[]{"60", "60", "60"}[n]);
        m.put("graphicsMode", new String[]{"0", "0", "0"}[n]);
        m.put("fancyGraphics", "false");
        m.put("entityDistanceScaling", new String[]{"0.5", "0.75", "1.0"}[n]);
        m.put("particles", new String[]{"2", "1", "1"}[n]);
        m.put("mipmapLevels", new String[]{"0", "0", "2"}[n]);
        m.put("biomeBlendRadius", new String[]{"0", "0", "1"}[n]);
        m.put("ao", new String[]{"false", "false", "true"}[n]);
        m.put("entityShadows", new String[]{"false", "false", "true"}[n]);
        m.put("renderClouds", new String[]{"false", "false", "fast"}[n]);
        m.put("enableVsync", "false");
        m.put("improvedTransparency", "false");
        m.put("cutoutLeaves", new String[]{"false", "false", "true"}[n]);
        m.put("weatherRadius", new String[]{"3", "5", "5"}[n]);
        m.put("viewDistance", new String[]{"2", "1", "1"}[n]);      // até a 1.6: 2 = curta
        m.put("clouds", "false");
        return m;
    }

    private static Map<String, String> parse(String text) {
        Map<String, String> m = new LinkedHashMap<>();
        for (String l : text.split("\r?\n")) {
            int c = l.indexOf(':');
            if (c > 0) m.put(l.substring(0, c), l.substring(c + 1));
        }
        return m;
    }

    /** O valor no formato que esta versão do jogo usa (com aspas, com ponto, 0/1/2 em vez de sim/não).
     *  null = não mexe: a linha é de outro tipo, ou já está tão leve quanto. */
    static String as(String key, String want, String now) {
        boolean quoted = now.startsWith("\"");
        String cur = now.replace("\"", "");
        if (want.equals("true")) return null;
        if (key.equals("ao") && cur.matches("[012]")) return cur.equals("0") ? null : "0";
        if (key.equals("renderClouds")) {
            if (!cur.matches("true|fast|fancy") || cur.equals(want)) return null;
        } else if (want.equals("false")) {
            if (!cur.equals("true")) return null;
        } else {
            if (!cur.matches("-?\\d+(\\.\\d+)?") || !cur.contains(".") && want.contains(".")) return null;
            double c = Double.parseDouble(cur), w = Double.parseDouble(want);
            boolean up = key.equals("particles") || key.equals("viewDistance");     // nestes, o maior é o mais leve
            if (up ? c >= w : c <= w && !(key.equals("maxFps") && c == 0)) return null;
        }
        return quoted ? "\"" + want + "\"" : want;
    }

    private static void write(File f, String text, Map<String, String> to) throws IOException {
        for (Map.Entry<String, String> e : to.entrySet()) {
            Matcher m = Pattern.compile("(?m)^" + Pattern.quote(e.getKey()) + ":[^\\r\\n]*").matcher(text);
            if (m.find()) text = text.substring(0, m.start()) + e.getKey() + ":" + e.getValue() + text.substring(m.end());
        }
        File part = new File(f.getPath() + ".part");
        Worlds.write(part, text);
        Worlds.replace(part, f);
    }

    /** Quantas linhas mudaram; -1 se o jogo ainda não foi aberto (ele já começa leve). */
    static int video(Instance it, String level) throws IOException, JSONException {
        File f = new File(it.game(), "options.txt");
        if (!f.isFile()) return -1;
        undo(it);                                           // trocar de nível parte do original
        String text = Installer.read(f);
        Map<String, String> now = parse(text), to = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : level(level).entrySet()) {
            String cur = now.get(e.getKey()), v = cur == null ? null : as(e.getKey(), e.getValue(), cur);
            if (v != null && !v.equals(cur)) to.put(e.getKey(), v);
        }
        if (!to.isEmpty() && now.containsKey("graphicsPreset")) to.put("graphicsPreset", "\"custom\"");
        JSONObject old = new JSONObject(), set = new JSONObject();
        for (String k : to.keySet()) {
            old.put(k, now.get(k));
            set.put(k, to.get(k));
        }
        it.put("video", new JSONObject().put("level", level).put("old", old).put("new", set));
        write(f, text, to);
        return to.size();
    }

    static String level(Instance it) {
        JSONObject v = it.info.optJSONObject("video");
        return v == null ? "" : v.optString("level");
    }

    /** O que a pessoa mexeu depois, dentro do jogo, fica como está. */
    static void undo(Instance it) throws IOException, JSONException {
        JSONObject v = it.info.optJSONObject("video");
        if (v == null) return;
        File f = new File(it.game(), "options.txt");
        if (f.isFile()) {
            String text = Installer.read(f);
            Map<String, String> now = parse(text), back = new LinkedHashMap<>();
            JSONObject old = v.getJSONObject("old"), set = v.getJSONObject("new");
            for (java.util.Iterator<String> k = old.keys(); k.hasNext(); ) {
                String key = k.next();
                if (set.optString(key).equals(now.get(key))) back.put(key, old.getString(key));
            }
            write(f, text, back);
        }
        it.info.remove("video");
        it.save();
    }

    /** Quanto dá para dar ao jogo sem o Android fechar o app. */
    static int maxRam(long totalMb, boolean bits64) {
        return (int) Math.max(512, Math.min(bits64 ? 4096 : 1024, totalMb / 2 / 128 * 128));
    }

    private Boost() {
    }
}
