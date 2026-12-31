package io.github.ripspeedoflife.chaortic;

import java.io.File;
import java.io.IOException;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

/** Configurações de um mundo, nas três gerações do jogo: até a 1.21.10 (GameRules em texto),
 *  1.21.11 (game_rules com tipo) e 26.x (cada coisa em data/minecraft/*.dat). Igual ao launcher do PC. */
final class World {
    static final String[] DIFFICULTIES = {"peaceful", "easy", "normal", "hard"};
    private static final String NEW = "data/minecraft/";

    private record Slot(String file, Nbt in, String key) {
        Nbt tag() {
            return in.get(key);
        }
    }

    final File dir;
    private final Map<String, Nbt.Doc> docs = new HashMap<>();
    private final Set<String> changed = new LinkedHashSet<>();
    private final Nbt data;

    World(File dir) throws IOException {
        this.dir = dir;
        Nbt root = open("level.dat");
        data = root == null ? null : root.get("Data");
        if (data == null || data.type != Nbt.COMPOUND) throw new IOException("level.dat");
    }

    private Nbt open(String rel) throws IOException {
        if (!docs.containsKey(rel)) {
            File f = new File(dir, rel);
            docs.put(rel, f.isFile() ? Nbt.load(f) : null);
        }
        Nbt.Doc d = docs.get(rel);
        return d == null ? null : d.root;
    }

    private Nbt part(String name) throws IOException {
        Nbt r = open(NEW + name + ".dat"), d = r == null ? null : r.get("data");
        return d != null && d.type == Nbt.COMPOUND ? d : null;
    }

    private static Slot slot(Object... spots) {
        for (int i = 0; i < spots.length; i += 3) {
            Nbt in = (Nbt) spots[i + 1];
            if (in != null && in.type == Nbt.COMPOUND && in.get((String) spots[i + 2]) != null)
                return new Slot((String) spots[i], in, (String) spots[i + 2]);
        }
        return null;
    }

    /** Onde esta versão guarda cada valor. */
    private Slot find(String key) throws IOException {
        String level = "level.dat", w = NEW + "weather.dat";
        Nbt diff = data.get("difficulty_settings");
        return switch (key) {
            case "name" -> slot(level, data, "LevelName");
            case "mode" -> slot(level, data, "GameType");
            case "commands" -> slot(level, data, "allowCommands");
            case "hardcore" -> slot(level, diff, "hardcore", level, data, "hardcore");
            case "locked" -> slot(level, diff, "locked", level, data, "DifficultyLocked");
            case "difficulty" -> slot(level, diff, "difficulty", level, data, "Difficulty");
            case "seed" -> slot(NEW + "world_gen_settings.dat", part("world_gen_settings"), "seed",
                    level, data.get("WorldGenSettings"), "seed", level, data, "RandomSeed");
            case "day" -> {
                Nbt c = part("world_clocks");
                yield slot(NEW + "world_clocks.dat", c == null ? null : c.get("minecraft:overworld"), "total_ticks",
                        level, data, "DayTime");
            }
            case "raining" -> slot(w, part("weather"), "raining", level, data, "raining");
            case "thundering" -> slot(w, part("weather"), "thundering", level, data, "thundering");
            case "rain_time" -> slot(w, part("weather"), "rain_time", level, data, "rainTime");
            case "thunder_time" -> slot(w, part("weather"), "thunder_time", level, data, "thunderTime");
            case "clear_time" -> slot(w, part("weather"), "clear_weather_time", level, data, "clearWeatherTime");
            default -> null;
        };
    }

    boolean has(String key) throws IOException {
        return find(key) != null;
    }

    String text(String key, String or) throws IOException {
        Slot s = find(key);
        return s == null ? or : String.valueOf(s.tag().value);
    }

    long number(String key, long or) throws IOException {
        Slot s = find(key);
        return s == null || !s.tag().isNumber() ? or : s.tag().whole();
    }

    void set(String key, long v) throws IOException {
        Slot s = find(key);
        if (s == null || !s.tag().isNumber() || s.tag().whole() == v) return;
        if (s.tag().type == Nbt.LONG) s.tag().value = v;
        else s.tag().set(v);
        changed.add(s.file);
    }

    void set(String key, String v) throws IOException {
        Slot s = find(key);
        if (s == null || s.tag().type != Nbt.STRING || s.tag().value.equals(v)) return;
        s.tag().value = v;
        changed.add(s.file);
    }

    /** 0 a 3; a 26.x guarda o nome em vez do número. */
    int difficulty() throws IOException {
        Slot s = find("difficulty");
        if (s == null) return -1;
        if (s.tag().isNumber()) return (int) Math.max(0, Math.min(3, s.tag().whole()));
        return Math.max(0, java.util.Arrays.asList(DIFFICULTIES).indexOf(String.valueOf(s.tag().value)));
    }

    void difficulty(int v) throws IOException {
        Slot s = find("difficulty");
        if (s != null && s.tag().type == Nbt.STRING) set("difficulty", DIFFICULTIES[v]);
        else set("difficulty", (long) v);
    }

    /** Chuva: 0 limpo, 1 chuva, 2 tempestade. O tempo restante fica em 10 minutos, como no comando. */
    int weather() throws IOException {
        return number("raining", 0) == 0 ? 0 : number("thundering", 0) == 0 ? 1 : 2;
    }

    void weather(int v) throws IOException {
        if (v == weather()) return;
        set("raining", v > 0 ? 1 : 0);
        set("thundering", v > 1 ? 1 : 0);
        set("clear_time", v == 0 ? 12000 : 0);
        set("rain_time", v > 0 ? 12000 : 0);
        set("thunder_time", v > 1 ? 12000 : 0);
    }

    int[] spawn() {
        Nbt p = data.at("spawn", "pos");
        if (p != null && p.type == Nbt.INTS && ((int[]) p.value).length == 3) return ((int[]) p.value).clone();
        int[] r = new int[3];
        String[] k = {"SpawnX", "SpawnY", "SpawnZ"};
        for (int i = 0; i < 3; i++) {
            if (data.get(k[i]) == null) return null;
            r[i] = (int) data.get(k[i]).whole();
        }
        return r;
    }

    void spawn(int[] at) {
        if (java.util.Arrays.equals(at, spawn())) return;
        Nbt s = data.get("spawn");
        if (s != null && s.get("pos") != null) {
            s.get("pos").value = at.clone();
            if (s.get("dimension") != null) s.get("dimension").value = "minecraft:overworld";
        } else {
            String[] k = {"SpawnX", "SpawnY", "SpawnZ"};
            for (int i = 0; i < 3; i++) data.get(k[i]).set(at[i]);
        }
        changed.add("level.dat");
    }

    // ---------- regras ----------
    private Slot rulesAt() throws IOException {
        Nbt n = part("game_rules");
        if (n != null) return new Slot(NEW + "game_rules.dat", n, null);
        for (String k : new String[]{"game_rules", "GameRules"})
            if (data.get(k) != null) return new Slot("level.dat", data.get(k), null);
        return null;
    }

    /** Nome -> Boolean, Long ou String. */
    Map<String, Object> rules() throws IOException {
        Map<String, Object> out = new TreeMap<>();
        Slot s = rulesAt();
        if (s != null) for (Map.Entry<String, Nbt> e : s.in.map().entrySet()) {
            Nbt t = e.getValue();
            Object v = t.value;
            if (t.type == Nbt.STRING) {
                String x = (String) v;
                v = x.equals("true") || x.equals("false") ? (Object) x.equals("true")
                        : x.matches("-?\\d{1,18}") ? (Object) Long.parseLong(x) : x;
            } else if (t.type == Nbt.BYTE) v = t.whole() != 0;
            else if (t.isNumber()) v = t.whole();
            else continue;
            out.put(e.getKey(), v);
        }
        return out;
    }

    void rule(String name, Object v) throws IOException {
        Slot s = rulesAt();
        Nbt t = s == null ? null : s.in.get(name);
        if (t == null || v.equals(rules().get(name))) return;
        if (t.type == Nbt.STRING) t.value = String.valueOf(v);
        else t.set(v instanceof Boolean b ? (b ? 1 : 0) : ((Number) v).doubleValue());
        changed.add(s.file);
    }

    /** Versão do jogo que gravou o mundo por último ("" nos muito antigos). */
    String version() {
        Nbt n = data.at("Version", "Name");
        return n == null ? "" : String.valueOf(n.value);
    }

    long lastPlayed() {
        Nbt n = data.get("LastPlayed");
        return n == null || !n.isNumber() ? 0 : n.whole();
    }

    boolean dirty() {
        return !changed.isEmpty();
    }

    /** Guarda os originais para o "Desfazer" e grava só os arquivos que mudaram. */
    void save(File undo) throws IOException {
        if (changed.isEmpty()) return;
        Worlds.keep(undo, dir, changed);
        for (String rel : changed) docs.get(rel).save();
        changed.clear();
    }
}
