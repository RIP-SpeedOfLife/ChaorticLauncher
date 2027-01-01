package io.github.ripspeedoflife.chaortic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/** Monta o comando do jogo. Sem Android aqui para poder testar no PC. */
final class Launch {
    final List<String> options = new ArrayList<>();
    final List<String> args = new ArrayList<>();
    final String mainClass;

    static boolean playable(JSONObject v) {
        return Jre.need(v) != 0 && lwjgl(v) != 0;
    }

    /** 0 = não dá; 2 = LWJGL 2 (até a 1.12.2); 33 = vai com as peças da 3.3.3; 34 = peças da 3.4.1; 35 = janela SDL (26.3+). */
    static int lwjgl(JSONObject v) {
        JSONArray libs = v.optJSONArray("libraries");
        for (int i = 0; libs != null && i < libs.length(); i++) {
            String[] n = libs.optJSONObject(i).optString("name").split(":");
            if (n.length < 3) continue;
            if (n[0].equals("org.lwjgl.lwjgl")) return 2;
            if (n[0].equals("org.lwjgl") && (n[1].equals("lwjgl-glfw") || n[1].equals("lwjgl-sdl")))
                return n[2].matches("3\\.[0-3]\\..*") ? 33 : n[1].endsWith("sdl") ? 35 : n[2].startsWith("3.4.") ? 34 : 0;
        }
        return 0;
    }

    /** Os jars do LWJGL que o app traz para essa versão, na ordem em que o Java deve procurar. */
    static List<File> pieces(File files, int kind) throws IOException {
        List<File> out = new ArrayList<>();
        String[] dirs = kind == 2 ? new String[]{"lwjgl2", "lwjgl"} : new String[]{kind >= 34 ? "lwjgl34" : "lwjgl"};
        for (String d : dirs) {
            File[] l = new File(files, d).listFiles((x, n) -> n.endsWith(".jar"));
            if (l == null || l.length == 0) throw new IOException(d);
            java.util.Arrays.sort(l);
            for (File j : l) {
                // a 26.3+ usa os do próprio jogo; só o do OpenGL tem de casar com a biblioteca do app
                if (kind >= 34 && j.getName().equals("lwjgl-opengl.jar") != (kind == 35)) continue;
                if (kind != 2 || d.equals("lwjgl2") || !j.getName().matches("lwjgl-open[ga]l-.*")) out.add(j);
            }
        }
        return out;
    }

    /** Até a 1.5.2 o jogo era um applet, aberto por um programa que não existe no Android. */
    static boolean applet(JSONObject v) {
        return v.optString("mainClass").equals("net.minecraft.launchwrapper.Launch")
                && v.optString("minecraftArguments").startsWith("${auth_player_name} ${auth_session}");
    }

    static boolean goodNick(String s) {
        return s.matches("[A-Za-z0-9_]{3,16}");
    }

    static String uuid(String nick) {
        return UUID.nameUUIDFromBytes(("OfflinePlayer:" + nick).getBytes(StandardCharsets.UTF_8))
                .toString().replace("-", "");
    }

    /**
     * @param root    pasta com versions, libraries e assets
     * @param game    pasta do jogo (mundos, opções)
     * @param jars    os jars do LWJGL para Android, de {@link #pieces}
     * @param own     pasta das bibliotecas .so desse LWJGL
     * @param natives pasta das bibliotecas .so do app
     */
    Launch(JSONObject v, File root, File game, List<File> jars, String own, String natives, File tmp, String nick, int ramMb,
           boolean bits64)
            throws JSONException, IOException {
        String id = v.getString("id"), base = v.optString("jar", id);
        List<String> cp = new ArrayList<>();
        for (File j : jars) cp.add(j.getPath());
        boolean applet = applet(v);
        int kind = lwjgl(v);
        for (Mojang.Item i : Mojang.gameFiles(v)) {
            if (!i.path().startsWith("libraries/")) continue;
            if (i.path().startsWith("libraries/org/lwjgl/")) {      // do jogo, só os módulos que o app não traz
                String module = i.path().split("/")[3];
                if (kind == 2 && module.equals("lwjgl") || jars.stream().anyMatch(j -> j.getName().replaceAll("(-3[.0-9]+)?\\.jar$", "").equals(module)))
                    continue;
            }
            cp.add(new File(root, i.path()).getPath());
        }
        cp.add(new File(root, "versions/" + base + "/" + base + ".jar").getPath());

        options.add("-Xms" + Math.min(256, ramMb) + "m");
        options.add("-Xmx" + ramMb + "m");
        options.add("-Xss1m");
        options.add("-Xrs");                        // deixa os sinais do Android para o Android
        if (bits64) {
            options.add("-XX:+UseG1GC");
            options.add("-XX:MaxGCPauseMillis=50");
        } else {                                    // o que menos gasta endereços, que são poucos em 32 bits
            options.add("-XX:+UseSerialGC");
            options.add("-XX:ReservedCodeCacheSize=128m");      // o normal reserva 240 (jvm.c conta com este número)
        }
        if (applet) options.add("-Xbootclasspath/p:" + new File(jars.get(0).getParentFile(), "boot/applet.jar"));
        options.add("-XX:ErrorFile=" + new File(game, "java-erro.log"));
        prop("java.class.path", String.join(":", cp));
        prop("java.library.path", own + ":" + natives);
        prop("java.io.tmpdir", tmp.getPath());
        prop("user.home", game.getPath());
        prop("user.dir", game.getPath());
        prop("os.name", "Linux");
        prop("java.awt.headless", "true");
        prop("org.lwjgl.librarypath", own);
        if (kind == 35) {
            prop("org.lwjgl.libname", natives + "/libchaoslwjgl.so");
            prop("org.lwjgl.util.NoHashChecks", "true");
        }
        if (kind >= 34) prop("org.lwjgl.shaderc.libname", natives + "/libchaosspv.so");
        prop("org.lwjgl.freetype.libname", own + "/libfreetype.so");
        prop("org.lwjgl.glfw.libname", natives + "/libchaos.so");
        prop("org.lwjgl.sdl.libname", natives + "/libchaos.so");
        // até a 1.16.5 o jogo usa comandos antigos do OpenGL: o SimpleFPEWrapper traduz para o MobileGlues
        prop("org.lwjgl.opengl.libname", natives + (Jre.need(v) == 8 ? "/libSimpleFPEWrapper.so" : "/libchaos.so"));
        prop("org.lwjgl.openal.libname", natives + "/libopenal.so");
        prop("org.lwjgl.system.allocator", "system");
        prop("log4j2.formatMsgNoLookups", "true");
        prop("minecraft.launcher.brand", "ChaorticLauncher");
        prop("jna.tmpdir", tmp.getPath());
        prop("jna.boot.library.path", natives);         // a JNA do jogo só traz a de Linux comum
        prop("io.netty.native.workdir", tmp.getPath());
        JSONArray jvm = v.has("arguments") ? v.getJSONObject("arguments").optJSONArray("jvm") : null;
        for (int i = 0; jvm != null && i < jvm.length(); i++)       // permissões que o Java novo pede
            if (jvm.get(i) instanceof String s && s.startsWith("--")) options.add(s);
        loaderOptions(v.optJSONArray("loaderJvm"), Map.of("library_directory", new File(root, "libraries").getPath(),
                "classpath_separator", ":", "version_name", base, "natives_directory", natives));
        prop("fml.earlyprogresswindow", "false");
        JSONObject log = v.optJSONObject("logging");
        log = log == null ? null : log.optJSONObject("client");
        if (log != null && log.optJSONObject("file") != null)       // traz a correção do Log4Shell
            options.add(log.getString("argument").replace("${path}",
                    new File(root, "assets/log_configs/" + log.getJSONObject("file").getString("id")).getPath()));

        mainClass = applet ? "chaos/Old" : v.getString("mainClass").replace('.', '/');
        if (applet) {
            args.addAll(List.of(nick, game.getPath()));
            return;
        }
        List<String> raw = new ArrayList<>();
        if (v.has("minecraftArguments")) raw.addAll(List.of(v.getString("minecraftArguments").split(" ")));
        else {
            JSONArray a = v.getJSONObject("arguments").getJSONArray("game");
            for (int i = 0; i < a.length(); i++) if (a.get(i) instanceof String s) raw.add(s);
        }
        JSONObject x = v.optJSONObject("assetIndex");
        String[][] vars = {{"auth_player_name", nick}, {"version_name", id}, {"game_directory", game.getPath()},
                {"game_assets", new File(root, "assets/virtual/legacy").getPath()},
                {"assets_root", new File(root, "assets").getPath()},
                {"assets_index_name", x == null ? "legacy" : x.getString("id")}, {"auth_uuid", uuid(nick)},
                {"auth_access_token", "0"}, {"auth_session", "0"}, {"user_type", "legacy"},
                {"user_properties", "{}"}, {"version_type", v.optString("type", "release")}};
        for (String s : raw) {
            for (String[] k : vars) s = s.replace("${" + k[0] + "}", k[1]);
            args.add(s.replaceAll("\\$\\{[^}]*\\}", "0"));
        }
    }

    /** O que o Fabric ou o Forge pedem ao Java. Ligado por dentro do app, ele só entende "--opção=valor". */
    private void loaderOptions(JSONArray a, Map<String, String> vars) throws JSONException {
        for (int i = 0; a != null && i < a.length(); i++) {
            if (!(a.get(i) instanceof String s)) continue;
            s = s.trim();
            if (s.equals("-p") || s.startsWith("--") && !s.contains("=")) {
                if (++i >= a.length() || !(a.get(i) instanceof String value)) break;
                s = (s.equals("-p") ? "--module-path" : s) + "=" + value;
            }
            for (Map.Entry<String, String> e : vars.entrySet()) s = s.replace("${" + e.getKey() + "}", e.getValue());
            options.add(s.replaceFirst("^(-D[^=]+=) +", "$1"));
        }
    }

    /** O que tem de estar na pasta antes de abrir com Forge: a tela de carregar dele desenha em outra linha, e aqui não dá. */
    static void loaderFiles(String loader, File game) throws IOException {
        if (loader.equals("forge") || loader.equals("neoforge")) {
            line(new File(game, "config/splash.properties"), "enabled", "=", "false");
            line(new File(game, "config/fml.toml"), "earlyWindowControl", " = ", "false");
        }
    }

    /** Troca (ou cria) uma linha "chave = valor", deixando o resto do arquivo como está. */
    static void line(File f, String key, String eq, String value) throws IOException {
        String s = f.isFile() ? Installer.read(f) : "", now = key + eq + value;
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("(?m)^" + java.util.regex.Pattern.quote(key)
                + "[ \\t]*[=:].*$").matcher(s);
        String out = m.find() ? s.substring(0, m.start()) + now + s.substring(m.end()) : now + "\n" + s;
        if (out.equals(s)) return;
        Worlds.write(f, out);
    }

    private void prop(String k, String v) {
        options.add("-D" + k + "=" + v);
    }

    /** Um terço da memória do aparelho, para o Android não fechar o jogo. Em 32 bits não cabe um bloco grande. */
    /** Em 32 bits o programa todo cabe em 3 ou 4 GB de endereços: diminui a memória do jogo até sobrar lugar para o resto. */
    static int fit(int ramMb, String maps) {
        long used = 0, top = 0;
        for (String l : maps.split("\n")) {
            int a = l.indexOf('-'), b = l.indexOf(' ');
            if (a < 1 || b < a) continue;
            top = Long.parseLong(l.substring(a + 1, b), 16);
            used += top - Long.parseLong(l.substring(0, a), 16);
        }
        long free = (top > 0xC0100000L ? 4096 : 3072) - (used >> 20);
        return (int) Math.max(320, Math.min(ramMb, free - 750));        // 750: o que o jogo usa fora da memória dele
    }

    static int ram(long totalMb, boolean bits64) {
        return (int) Math.max(512, Math.min(bits64 ? 2048 : 768, totalMb / 3 / 64 * 64));
    }

    /** Até a 1.10 os idiomas se chamam pt_BR; depois, pt_br. */
    private static boolean oldLang(String id) {
        return id.matches("1\\.([0-9]|10)([.\\-_ ].*)?|[abcri].*");
    }

    /** A 1.5.2 fecha se o idioma guardado estiver no formato das versões novas. */
    static void fixLang(File options, String id) throws IOException {
        if (!oldLang(id)) return;
        String s = Installer.read(options);
        java.util.regex.Matcher m = java.util.regex.Pattern.compile("(?m)^lang:([a-z]{2,3})_([a-z]{2})(?=\\r?$)").matcher(s);
        if (!m.find()) return;
        String to = "lang:" + m.group(1) + "_" + m.group(2).toUpperCase(java.util.Locale.ROOT);
        Worlds.write(options, s.substring(0, m.start()) + to + s.substring(m.end()));
    }

    /** Primeira vez: começa leve. Depois vale o que a pessoa escolher no jogo. */
    static String firstOptions(String id, String lang) {
        if (oldLang(id))
            return "renderDistance:5\nviewDistance:1\nmaxFps:60\nfancyGraphics:false\nao:0\nclouds:false\nuseVbo:true\nlang:"
                    + lang.substring(0, 3) + lang.substring(3).toUpperCase(java.util.Locale.ROOT) + "\n";
        if (!id.equals("1.16.5")) return "renderDistance:5\nmaxFps:60\ntutorialStep:none\nonboardAccessibility:false\nlang:" + lang + "\n";
        return "version:2586\nrenderDistance:4\ngraphicsMode:0\nao:0\nmaxFps:60\nenableVsync:false\nrenderClouds:\"false\"\n"
                + "particles:1\nentityShadows:false\nmipmapLevels:0\nbiomeBlendRadius:0\nentityDistanceScaling:0.5\n"
                + "tutorialStep:none\nlang:" + lang + "\n";
    }
}
