package io.github.ripspeedoflife.chaortic;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Um jogador do mundo, com a mesma cara em todas as versões (como no launcher do PC). */
final class Player {
    static final Map<String, Integer> ARMOR = new LinkedHashMap<>();

    static {
        ARMOR.put("feet", 100);
        ARMOR.put("legs", 101);
        ARMOR.put("chest", 102);
        ARMOR.put("head", 103);
        ARMOR.put("offhand", -106);
    }

    record Item(int slot, String id, int count) {
    }

    final String uuid;                                  // "" = quem joga sozinho, dentro do level.dat
    private final File world;
    private final String rel;
    private final Nbt.Doc doc;
    private final Nbt tag;
    private final long version;

    private Player(File world, String rel, String uuid) throws IOException {
        this.world = world;
        this.rel = rel;
        this.uuid = uuid;
        doc = Nbt.load(new File(world, rel));
        tag = uuid.isEmpty() ? doc.root.at("Data", "Player") : doc.root;
        if (tag == null) throw new IOException("Player");
        Nbt v = tag.get("DataVersion");
        if (v == null) v = doc.root.get("DataVersion");
        if (v == null) v = doc.root.at("Data", "DataVersion");
        version = v == null ? 0 : v.whole();
    }

    static List<Player> all(File world) throws IOException {
        List<Player> out = new ArrayList<>();
        Nbt.Doc level = Nbt.load(new File(world, "level.dat"));
        if (level.root.at("Data", "Player") != null) out.add(new Player(world, "level.dat", ""));
        for (String d : new String[]{"players/data", "playerdata", "players"}) {
            String[] n = new File(world, d).list();
            if (n == null) continue;
            java.util.Arrays.sort(n);
            for (String f : n)
                if (f.endsWith(".dat") && f.length() > 4) try {
                    out.add(new Player(world, d + "/" + f, f.substring(0, f.length() - 4)));
                } catch (IOException ignored) {         // arquivo danificado: os outros continuam
                }
        }
        return out;
    }

    double number(String key, double or) {
        Nbt t = tag.get(key);
        return t == null || !t.isNumber() ? or : t.number();
    }

    void number(String key, byte type, double v) {
        Nbt t = tag.get(key);
        if (t != null && t.isNumber()) t.set(v);
        else tag.put(key, Nbt.number(type, v));
    }

    double[] pos() {
        Nbt p = tag.get("Pos");
        if (p == null || p.type != Nbt.LIST || p.items().size() != 3) return new double[3];
        return new double[]{p.items().get(0).number(), p.items().get(1).number(), p.items().get(2).number()};
    }

    void pos(double[] at) {
        Nbt l = Nbt.list(Nbt.DOUBLE);
        for (double v : at) l.items().add(new Nbt(Nbt.DOUBLE, v));
        tag.put("Pos", l);
    }

    String dimension() {
        Nbt d = tag.get("Dimension");
        if (d == null) return "minecraft:overworld";
        if (!d.isNumber()) return String.valueOf(d.value);
        return d.whole() == -1 ? "minecraft:the_nether" : d.whole() == 1 ? "minecraft:the_end" : "minecraft:overworld";
    }

    void dimension(String id) {
        Nbt d = tag.get("Dimension");
        if (d != null && d.isNumber()) d.set(id.endsWith("the_nether") ? -1 : id.endsWith("the_end") ? 1 : 0);
        else tag.put("Dimension", Nbt.string(id));
    }

    private Nbt list(boolean ender) {
        String k = ender ? "EnderItems" : "Inventory";
        Nbt l = tag.get(k);
        if (l == null || l.type != Nbt.LIST) tag.put(k, l = Nbt.list(Nbt.COMPOUND));
        return l;
    }

    private Map<Integer, Nbt> tags(boolean ender) {
        Map<Integer, Nbt> out = new java.util.TreeMap<>();
        for (Nbt i : list(ender).items()) if (i.get("Slot") != null) out.put((int) i.get("Slot").whole(), i);
        Nbt e = tag.get("equipment");
        if (e != null && !ender) for (Map.Entry<String, Integer> a : ARMOR.entrySet())
            if (e.get(a.getKey()) != null) out.put(a.getValue(), e.get(a.getKey()));
        return out;
    }

    private static Item item(int slot, Nbt i) {
        Nbt c = i.get("count") != null ? i.get("count") : i.get("Count"), id = i.get("id");
        return new Item(slot, id == null ? "?" : String.valueOf(id.value), c == null ? 1 : (int) c.whole());
    }

    List<Item> items(boolean ender) {
        List<Item> out = new ArrayList<>();
        for (Map.Entry<Integer, Nbt> e : tags(ender).entrySet()) out.add(item(e.getKey(), e.getValue()));
        return out;
    }

    /** id vazio ou quantidade 0 tira o item. Trocar só a quantidade mantém encantamentos e nome. */
    void item(boolean ender, int slot, String id, int count) {
        Nbt old = tags(ender).get(slot), l = list(ender), eq = tag.get("equipment");
        String armor = null;
        if (!ender) for (Map.Entry<String, Integer> a : ARMOR.entrySet()) if (a.getValue() == slot) armor = a.getKey();
        l.items().removeIf(i -> i.get("Slot") != null && i.get("Slot").whole() == slot);
        if (eq != null && armor != null) eq.map().remove(armor);
        if (id.isEmpty() || count < 1) return;
        if (!id.contains(":") && !(old != null && item(slot, old).id.equals(id))) id = "minecraft:" + id;
        Nbt i = old != null && item(slot, old).id.equals(id) ? old : Nbt.compound();
        if (i.get("id") == null) i.put("id", Nbt.string(id));
        if (version >= 3837) i.put("count", new Nbt(Nbt.INT, Math.min(99, count)));     // 1.20.5
        else i.put("Count", new Nbt(Nbt.BYTE, (byte) Math.min(64, count)));
        if (armor != null && (eq != null || version >= 4325)) {                         // 1.21.5
            i.map().remove("Slot");
            if (eq == null) tag.put("equipment", eq = Nbt.compound());
            eq.put(armor, i);
        } else {
            i.put("Slot", new Nbt(Nbt.BYTE, (byte) slot));
            l.items().add(i);
        }
    }

    /** Antes da 1.8 os itens são números, e não nomes: ali só dá para mudar a quantidade ou tirar. */
    boolean namedItems() {
        for (boolean e : new boolean[]{false, true})
            for (Nbt i : list(e).items()) if (i.get("id") != null && i.get("id").isNumber()) return false;
        return version > 0;
    }

    void save(File undo) throws IOException {
        Worlds.keep(undo, world, Set.of(rel));
        doc.save();
    }
}
