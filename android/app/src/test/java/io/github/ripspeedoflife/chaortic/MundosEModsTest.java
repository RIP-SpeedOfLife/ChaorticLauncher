package io.github.ripspeedoflife.chaortic;

import static org.junit.Assert.*;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.zip.GZIPOutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

public class MundosEModsTest {
    @Rule public TemporaryFolder tmp = new TemporaryFolder();

    private static void nbt(File f, Nbt root) throws IOException {
        Worlds.mkdirs(f.getParentFile());
        try (DataOutputStream o = new DataOutputStream(new GZIPOutputStream(new FileOutputStream(f)))) {
            o.writeByte(Nbt.COMPOUND);
            o.writeUTF("");
            Nbt.write(o, root);
        }
    }

    private static Nbt num(byte t, double v) {
        return Nbt.number(t, v);
    }

    private File velho(File game) throws IOException {
        Nbt root = Nbt.compound(), d = Nbt.compound(), r = Nbt.compound(), p = Nbt.compound(), inv = Nbt.list(Nbt.COMPOUND), i = Nbt.compound();
        root.put("Data", d);
        d.put("LevelName", Nbt.string("Meu mundo é ótimo"));
        d.put("GameType", num(Nbt.INT, 0));
        d.put("allowCommands", num(Nbt.BYTE, 0));
        d.put("Difficulty", num(Nbt.BYTE, 2));
        d.put("DayTime", num(Nbt.LONG, 30000));
        d.put("RandomSeed", new Nbt(Nbt.LONG, 8123456789012345678L));
        d.put("raining", num(Nbt.BYTE, 0));
        d.put("thundering", num(Nbt.BYTE, 0));
        d.put("rainTime", num(Nbt.INT, 5));
        for (String s : new String[]{"SpawnX", "SpawnY", "SpawnZ"}) d.put(s, num(Nbt.INT, 7));
        r.put("keepInventory", Nbt.string("false"));
        r.put("randomTickSpeed", Nbt.string("3"));
        d.put("GameRules", r);
        d.put("Player", p);
        p.put("DataVersion", num(Nbt.INT, 2586));
        p.put("Health", num(Nbt.FLOAT, 20));
        p.put("Inventory", inv);
        i.put("Slot", num(Nbt.BYTE, 3));
        i.put("id", Nbt.string("minecraft:diamond_sword"));
        i.put("Count", num(Nbt.BYTE, 1));
        i.put("tag", Nbt.compound());
        inv.items().add(i);
        File w = new File(game, "saves/Velho");
        nbt(new File(w, "level.dat"), root);
        return w;
    }

    @Test public void mudaEDesfaz() throws Exception {
        File w = velho(tmp.getRoot()), undo = Worlds.undoDir(w);
        World a = new World(w);
        assertEquals("Meu mundo é ótimo", a.text("name", ""));
        assertEquals("8123456789012345678", a.text("seed", ""));
        a.set("name", "Outro");
        a.set("mode", 1);
        a.weather(2);
        a.difficulty(3);
        a.spawn(new int[]{1, 80, -5});
        a.rule("keepInventory", true);
        a.rule("randomTickSpeed", 10L);
        a.save(undo);
        World b = new World(w);
        assertEquals("Outro", b.text("name", ""));
        assertEquals(1, b.number("mode", 0));
        assertEquals(2, b.weather());
        assertEquals(3, b.difficulty());
        assertArrayEquals(new int[]{1, 80, -5}, b.spawn());
        assertEquals(Map.of("keepInventory", true, "randomTickSpeed", 10L), b.rules());
        assertEquals("a semente não pode mudar", "8123456789012345678", b.text("seed", ""));
        Worlds.undo(w);
        assertEquals("Meu mundo é ótimo", new World(w).text("name", ""));
        assertTrue(Worlds.undos(undo).isEmpty());
    }

    @Test public void inventario() throws Exception {
        File w = velho(tmp.getRoot());
        Player p = Player.all(w).get(0);
        assertEquals(List.of(new Player.Item(3, "minecraft:diamond_sword", 1)), p.items(false));
        p.item(false, 0, "stone", 200);
        p.item(false, 3, "minecraft:diamond_sword", 5);
        p.number("Health", Nbt.FLOAT, 7);
        p.save(Worlds.undoDir(w));
        p = Player.all(w).get(0);
        assertEquals(7, p.number("Health", 0), 0);
        assertEquals(List.of(new Player.Item(0, "minecraft:stone", 64), new Player.Item(3, "minecraft:diamond_sword", 5)), p.items(false));
        p.item(false, 0, "", 0);
        assertEquals(1, p.items(false).size());
    }

    @Test public void zipCopiaELixeira() throws Exception {
        File game = tmp.newFolder("a"), other = tmp.newFolder("b"), bin = tmp.newFolder("lixo"), w = velho(game);
        Worlds.write(new File(w, "region/r.0.0.mca"), "chunk");
        Worlds.write(new File(w, "session.lock"), "x");
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        Worlds.zip(w, o);
        File z = Worlds.unzip(new ByteArrayInputStream(o.toByteArray()), game, "x");
        assertEquals("Velho (2)", z.getName());
        assertEquals("chunk", Installer.read(new File(z, "region/r.0.0.mca")));
        assertFalse(new File(z, "session.lock").exists());
        assertEquals("Velho", Worlds.copyWorld(w, other, w.getName()).getName());
        Worlds.trash(z, bin);
        assertEquals(1, Worlds.list(game).size());
        assertEquals("Velho (2)", Worlds.trashName(Worlds.trashed(bin).get(0)));
        Worlds.restore(Worlds.trashed(bin).get(0), other);
        assertEquals(2, Worlds.list(other).size());

        ByteArrayOutputStream bad = new ByteArrayOutputStream();
        try (ZipOutputStream y = new ZipOutputStream(bad)) {
            y.putNextEntry(new ZipEntry("../../fora.txt"));
            y.write(1);
        }
        assertThrows(IOException.class, () -> Worlds.unzip(new ByteArrayInputStream(bad.toByteArray()), game, "m"));
        assertEquals("nada pela metade", 1, new File(game, "saves").list().length);
    }

    /** CHAOS_MUNDOS = pasta com mundos de verdade; usa só cópias. */
    @Test public void mundosDeVerdade() throws Exception {
        String from = System.getenv("CHAOS_MUNDOS");
        org.junit.Assume.assumeNotNull(from);
        for (File w : new File(from).listFiles()) {
            File g = tmp.newFolder(), c = Worlds.copyWorld(w, g, w.getName());
            World a = new World(c);
            int rules = a.rules().size();
            String seed = a.text("seed", "?");
            a.set("name", "Mudei é");
            a.set("mode", 1);
            a.difficulty(3);
            a.weather(2);
            a.set("day", 6000);
            a.spawn(new int[]{10, 90, 10});
            for (Map.Entry<String, Object> r : a.rules().entrySet()) if (r.getValue() instanceof Boolean b) a.rule(r.getKey(), !b);
            a.save(Worlds.undoDir(c));
            World b = new World(c);
            String n = w.getName() + " " + b.version();
            assertEquals(n, "Mudei é", b.text("name", ""));
            assertEquals(n, seed, b.text("seed", "?"));
            assertEquals(n, 1, b.number("mode", -1));
            assertEquals(n, 3, b.difficulty());
            assertEquals(n, 2, b.weather());
            assertEquals(n, 6000, b.number("day", -1));
            assertArrayEquals(n, new int[]{10, 90, 10}, b.spawn());
            assertEquals(n, rules, b.rules().size());
            for (Player p : Player.all(c)) {
                p.item(false, 5, "diamond", 7);
                p.item(false, 103, "diamond_helmet", 1);
                p.save(Worlds.undoDir(c));
            }
            for (Player p : Player.all(c)) assertTrue(n, p.items(false).contains(new Player.Item(5, "minecraft:diamond", 7)));
            for (Player p : Player.all(c)) assertTrue(n, p.items(false).contains(new Player.Item(103, "minecraft:diamond_helmet", 1)));
            System.out.println("mundo ok: " + n + ", regras " + rules + ", semente " + seed + ", jogadores " + Player.all(c).size());
        }
    }

    // ---------- carregadores ----------
    @Test public void escolheVersao() throws Exception {
        JSONObject all = new JSONObject("{\"1.7.10\":[\"1.7.10-10.13.4.1614-1.7.10\"],\"1.12.2\":[\"1.12.2-14.23.5.2859\",\"1.12.2-14.23.5.2864\"],\"26.4\":[\"26.4-67.0.8\"],\"1.5.2\":[\"1.5.2-7.8.1.738\"]}");
        JSONObject promo = new JSONObject("{\"promos\":{\"1.7.10-recommended\":\"10.13.4.1614\",\"1.12.2-recommended\":\"14.23.5.2859\",\"1.12.2-latest\":\"14.23.5.2864\"}}");
        assertEquals("1.7.10-10.13.4.1614-1.7.10", Loaders.forgeVersion(all, promo, "1.7.10"));
        assertEquals("1.12.2-14.23.5.2859", Loaders.forgeVersion(all, promo, "1.12.2"));
        assertEquals("26.4-67.0.8", Loaders.forgeVersion(all, promo, "26.4"));
        assertNull(Loaders.forgeVersion(all, promo, "1.5.2"));
        assertNull(Loaders.forgeVersion(all, promo, "26.9"));
        JSONArray neo = new JSONArray("[\"21.0.10\",\"21.1.5-beta\",\"21.1.9\",\"21.1.10-beta\",\"21.10.3\",\"26.3.0.4\",\"26.4.1.9-beta\"]");
        assertEquals("21.1.9", Loaders.neoVersion(neo, "1.21.1"));
        assertEquals("21.0.10", Loaders.neoVersion(neo, "1.21"));
        assertEquals("26.3.0.4", Loaders.neoVersion(neo, "26.3"));
        assertEquals("26.4.1.9-beta", Loaders.neoVersion(neo, "26.4.1"));
        assertNull(Loaders.neoVersion(neo, "1.12.2"));
        assertEquals("a/b/c/1/c-1-x.zip", Loaders.mavenPath("a.b:c:1:x@zip"));
    }

    @Test public void juntaForgeAntigo() throws Exception {
        JSONObject base = new JSONObject("{\"id\":\"1.7.10\",\"mainClass\":\"m\",\"minecraftArguments\":\"a\",\"assetIndex\":{\"id\":\"1.7.10\"},"
                + "\"downloads\":{\"client\":{\"url\":\"u\"}},\"libraries\":[{\"name\":\"g:igual:1\",\"downloads\":{\"artifact\":{\"path\":\"p\",\"url\":\"u\"}}},"
                + "{\"name\":\"g:velho:1\",\"downloads\":{\"artifact\":{\"path\":\"v1\",\"url\":\"u\"}}}]}");
        JSONObject child = new JSONObject("{\"id\":\"F\",\"mainClass\":\"net.minecraft.launchwrapper.Launch\",\"minecraftArguments\":\"b --tweakClass t\","
                + "\"libraries\":[{\"name\":\"g:igual:1\"},{\"name\":\"g:velho:2\",\"url\":\"http://files.minecraftforge.net/maven/\"},"
                + "{\"name\":\"net.minecraftforge:forge:9\",\"local\":true},{\"name\":\"so:servidor:1\",\"clientreq\":false}]}");
        JSONObject m = Loaders.merge(child, base);
        assertEquals("1.7.10", m.getString("jar"));
        assertEquals("b --tweakClass t", m.getString("minecraftArguments"));
        Map<String, String> urls = new java.util.TreeMap<>();
        for (Mojang.Item i : Mojang.gameFiles(m)) urls.put(i.path(), i.url());
        assertEquals("u", urls.get("versions/1.7.10/1.7.10.jar"));
        assertEquals("u", urls.get("libraries/p"));
        assertEquals("https://maven.minecraftforge.net/g/velho/2/velho-2.jar", urls.get("libraries/g/velho/2/velho-2.jar"));
        assertEquals("", urls.get("libraries/net/minecraftforge/forge/9/forge-9.jar"));
        assertFalse(urls.containsKey("libraries/v1"));
        assertFalse(urls.toString().contains("servidor"));
    }

    @Test public void opcoesDoForgeNovo() throws Exception {
        JSONObject v = new JSONObject("{\"id\":\"F\",\"jar\":\"1.20.1\",\"mainClass\":\"a.B\",\"downloads\":{\"client\":{\"url\":\"u\"}},"
                + "\"javaVersion\":{\"majorVersion\":17},\"arguments\":{\"game\":[\"--versao\",\"${version_name}\"]},"
                + "\"loaderJvm\":[\"-DignoreList=x,${version_name}.jar\",\"-p\",\"${library_directory}/a.jar${classpath_separator}${library_directory}/b.jar\","
                + "\"--add-opens\",\"java.base/x=y\",\"--add-exports=q=z\",\"-DFabricMcEmu= net.minecraft.client.main.Main \"]}");
        Launch l = new Launch(v, new File("/r"), new File("/g"), List.of(), "/o", "/n", new File("/t"), "Nick", 512, true);
        String lib = new File("/r", "libraries").getPath();
        for (String s : new String[]{"-DignoreList=x,1.20.1.jar", "--module-path=" + lib + "/a.jar:" + lib + "/b.jar",
                "--add-opens=java.base/x=y", "--add-exports=q=z", "-DFabricMcEmu=net.minecraft.client.main.Main"})
            assertTrue(s, l.options.contains(s));
        assertEquals(List.of("--versao", "F"), l.args);
    }

    // ---------- mods e otimizar ----------
    private File jar(File dir, String name, String entry, String text) throws IOException {
        Worlds.mkdirs(dir);
        File f = new File(dir, name);
        try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(f))) {
            z.putNextEntry(new ZipEntry(entry));
            z.write(text.getBytes("UTF-8"));
        }
        return f;
    }

    @Test public void desligarModUsado() throws Exception {
        File g = tmp.getRoot(), d = new File(g, "mods");
        jar(d, "api.jar", "fabric.mod.json", "{\"id\":\"api\",\"name\":\"Uma API\",\"version\":\"1\"}");
        jar(d, "m.jar", "fabric.mod.json", "{\"id\":\"m\",\"name\":\"Meu\",\"depends\":{\"api\":\"*\"}}");
        jar(d, "f.jar", "META-INF/mods.toml", "[[mods]]\nmodId=\"f\"\ndisplayName=\"Forjado\"\nversion=\"${file.jarVersion}\"\n[[dependencies.f]]\nmodId=\"api\"\nmandatory=true\n[[dependencies.f]]\nmodId=\"jei\"\nmandatory=false\n");
        Worlds.write(new File(d, "quebrado.jar"), "não é zip");
        List<Mods.Mod> all = Mods.list(g, "mod");
        assertEquals(List.of("Forjado", "Meu", "quebrado", "Uma API"), all.stream().map(Mods.Mod::name).toList());
        assertEquals(java.util.Set.of("api"), all.get(0).needs());
        Mods.Mod api = all.get(3);
        assertEquals(2, Mods.neededBy(all, api).size());
        Mods.set(api, false);
        assertTrue(new File(d, "api.jar.disabled").isFile());
        Mods.set(Mods.list(g, "mod").get(3), true);
        assertTrue(new File(d, "api.jar").isFile());
    }

    @Test public void videoSoFicaMaisLeve() throws Exception {
        Instance it = Instance.create(tmp.getRoot(), "Teste", "1.21.1", "1.21.1", "fabric");
        File f = new File(it.game(), "options.txt");
        assertEquals(-1, Boost.video(it, "weak"));
        String start = "renderDistance:3\nmaxFps:120\nao:true\nparticles:0\nrenderClouds:\"fancy\"\nentityDistanceScaling:1.0\nlang:pt_br\n";
        Worlds.write(f, start);
        Boost.video(it, "weak");
        assertEquals("renderDistance:3\nmaxFps:60\nao:false\nparticles:2\nrenderClouds:\"false\"\nentityDistanceScaling:0.5\nlang:pt_br\n", Installer.read(f));
        Boost.video(it, "fair");
        assertEquals("renderDistance:3\nmaxFps:60\nao:true\nparticles:1\nrenderClouds:\"fast\"\nentityDistanceScaling:1.0\nlang:pt_br\n", Installer.read(f));
        Worlds.write(f, Installer.read(f).replace("maxFps:60", "maxFps:90"));
        Boost.undo(it);
        assertEquals(start.replace("120", "90"), Installer.read(f));
    }

    @Test public void instancias() throws Exception {
        File b = tmp.getRoot();
        Instance.migrate(b, List.of("1.16.5"));
        assertEquals(new File(b, "jogo"), Instance.list(b).get(0).game());
        Instance.migrate(b, List.of("1.16.5", "26.2"));
        assertEquals("só uma vez", 1, Instance.list(b).size());
        Instance n = Instance.create(b, "../Ruim: nome", "x", "26.2", "forge");
        assertEquals(Instance.all(b), n.home.getParentFile());
        n.trash(new File(b, "lixeira"));
        assertEquals(1, Instance.list(b).size());
        Launch.loaderFiles("forge", n.home);
        Worlds.write(new File(n.home, "config/fml.toml"), "a = 1\nearlyWindowControl = true\n[s]\n");
        Launch.loaderFiles("forge", n.home);
        assertEquals("a = 1\nearlyWindowControl = false\n[s]\n", Installer.read(new File(n.home, "config/fml.toml")));
    }

    /** Fala com o Modrinth de verdade: busca, instala com dependência, acha versão nova e troca sem perder o desligado. */
    @Test public void loja() throws Exception {
        List<Mods.Hit> l = Mods.search("sodium", "1.21.1", "fabric", "mod", "optimization", "relevance", 0);
        Mods.Hit h = l.stream().filter(x -> x.title().equals("Sodium")).findFirst().get();
        assertTrue(h.icon().startsWith("https://cdn.modrinth.com/"));
        assertFalse(h.author().isEmpty());
        List<Mods.Hit> um = Mods.search("", "1.21.1", "fabric", "mod", "", "downloads", 0),
                dois = Mods.search("", "1.21.1", "fabric", "mod", "", "downloads", um.size());
        assertEquals(Mods.PAGE, um.size());
        assertTrue(dois.stream().noneMatch(x -> um.stream().anyMatch(y -> y.id().equals(x.id()))));
        assertFalse(Mods.search("", "1.21.1", "fabric", "datapack", "worldgen", "downloads", 0).isEmpty());

        File g = tmp.newFolder("loja"), bin = tmp.newFolder("lixo"), dir = Mods.dir(g, "mod");
        Installer job = new Installer(g, (a, b) -> { });
        Worlds.mkdirs(dir);
        // uma Lithium antiga, posta à mão e desligada
        JSONArray v = new JSONArray(Installer.get(Mods.api + "/project/lithium/version?game_versions=%5B%221.21.1%22%5D&loaders=%5B%22fabric%22%5D"));
        JSONObject f = v.getJSONObject(v.length() - 1).getJSONArray("files").getJSONObject(0);
        job.at(dir).fetch(new Mojang.Item(f.getString("url"), "velho.jar.disabled", f.getJSONObject("hashes").getString("sha1"), 0));
        List<Mods.Update> u = Mods.updates(g, "mod", "1.21.1", "fabric");
        assertEquals(1, u.size());
        Mods.update(job, u.get(0), bin);
        List<Mods.Mod> now = Mods.list(g, "mod");
        assertEquals(1, now.size());
        assertFalse(now.get(0).on());
        assertNotEquals("velho.jar.disabled", now.get(0).file().getName());
        assertEquals(1, Mods.have(g, "mod").size());
        assertTrue(Mods.updates(g, "mod", "1.21.1", "fabric").isEmpty());
        assertEquals(1, bin.list().length);
        // data pack vai para dentro do mundo
        File w = new File(g, "saves/Mundo");
        Worlds.mkdirs(w);
        assertFalse(Mods.install(new Installer(w, (a, b) -> { }), w, "terralith", "1.21.1", "fabric", "datapack", bin).isEmpty());
        assertTrue(new File(w, "datapacks").list().length >= 1);
    }
}
