package io.github.ripspeedoflife.chaortic;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Monta o comando do jogo. Sem Android aqui para poder testar no PC. */
final class Launch {
    final List<String> options = new ArrayList<>();
    final List<String> args = new ArrayList<>();
    final String mainClass;

    /** Versões que usam a janela GLFW com LWJGL 3: da 1.13 à 26.2. Da 26.3 em diante a janela é a SDL. */
    static boolean playable(JSONObject v) {
        return Jre.need(v) != 0 && lwjgl(v) != 0;
    }

    /** 0 = não dá; 33 = vai com as peças da 3.3.3; 34 = peças da 3.4.1. */
    static int lwjgl(JSONObject v) {
        JSONArray libs = v.optJSONArray("libraries");
        for (int i = 0; libs != null && i < libs.length(); i++) {
            String[] n = libs.optJSONObject(i).optString("name").split(":");
            if (n.length >= 3 && n[0].equals("org.lwjgl") && n[1].equals("lwjgl-glfw"))
                return n[2].matches("3\\.[0-3]\\..*") ? 33 : n[2].startsWith("3.4.1") ? 34 : 0;
        }
        return 0;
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
     * @param lwjgl   pasta com os jars do LWJGL para Android
     * @param own     pasta das bibliotecas .so desse LWJGL
     * @param natives pasta das bibliotecas .so do app
     */
    Launch(JSONObject v, File root, File game, File lwjgl, String own, String natives, File tmp, String nick, int ramMb)
            throws JSONException, IOException {
        String id = v.getString("id");
        List<String> cp = new ArrayList<>();
        String[] jars = lwjgl.list((d, n) -> n.endsWith(".jar"));
        if (jars == null || jars.length == 0) throw new IOException("lwjgl");
        java.util.Arrays.sort(jars);
        for (String j : jars) cp.add(new File(lwjgl, j).getPath());
        for (Mojang.Item i : Mojang.gameFiles(v)) {
            if (!i.path().startsWith("libraries/")) continue;
            if (i.path().startsWith("libraries/org/lwjgl/")) {      // do jogo, só os módulos que o app não traz
                String module = i.path().split("/")[3];
                if (java.util.Arrays.stream(jars).anyMatch(j -> j.replaceAll("(-3[.0-9]+)?\\.jar$", "").equals(module)))
                    continue;
            }
            cp.add(new File(root, i.path()).getPath());
        }
        cp.add(new File(root, "versions/" + id + "/" + id + ".jar").getPath());

        options.add("-Xms" + Math.min(256, ramMb) + "m");
        options.add("-Xmx" + ramMb + "m");
        options.add("-Xss1m");
        options.add("-Xrs");                        // deixa os sinais do Android para o Android
        options.add("-XX:+UseG1GC");
        options.add("-XX:MaxGCPauseMillis=50");
        options.add("-XX:ErrorFile=" + new File(game, "java-erro.log"));
        prop("java.class.path", String.join(":", cp));
        prop("java.library.path", own + ":" + natives);
        prop("java.io.tmpdir", tmp.getPath());
        prop("user.home", game.getPath());
        prop("user.dir", game.getPath());
        prop("os.name", "Linux");
        prop("java.awt.headless", "true");
        prop("org.lwjgl.librarypath", own);
        prop("org.lwjgl.freetype.libname", own + "/libfreetype.so");
        prop("org.lwjgl.glfw.libname", natives + "/libchaos.so");
        // até a 1.16.5 o jogo usa comandos antigos do OpenGL: o SimpleFPEWrapper traduz para o MobileGlues
        prop("org.lwjgl.opengl.libname", natives + (Jre.need(v) == 8 ? "/libSimpleFPEWrapper.so" : "/libchaos.so"));
        prop("org.lwjgl.openal.libname", natives + "/libopenal.so");
        prop("org.lwjgl.system.allocator", "system");
        prop("log4j2.formatMsgNoLookups", "true");
        prop("minecraft.launcher.brand", "ChaorticLauncher");
        prop("jna.tmpdir", tmp.getPath());
        prop("io.netty.native.workdir", tmp.getPath());
        JSONArray jvm = v.has("arguments") ? v.getJSONObject("arguments").optJSONArray("jvm") : null;
        for (int i = 0; jvm != null && i < jvm.length(); i++)       // permissões que o Java novo pede
            if (jvm.get(i) instanceof String s && s.startsWith("--")) options.add(s);
        prop("fml.earlyprogresswindow", "false");
        JSONObject log = v.optJSONObject("logging");
        log = log == null ? null : log.optJSONObject("client");
        if (log != null && log.optJSONObject("file") != null)       // traz a correção do Log4Shell
            options.add(log.getString("argument").replace("${path}",
                    new File(root, "assets/log_configs/" + log.getJSONObject("file").getString("id")).getPath()));

        mainClass = v.getString("mainClass").replace('.', '/');
        List<String> raw = new ArrayList<>();
        if (v.has("minecraftArguments")) raw.addAll(List.of(v.getString("minecraftArguments").split(" ")));
        else {
            JSONArray a = v.getJSONObject("arguments").getJSONArray("game");
            for (int i = 0; i < a.length(); i++) if (a.get(i) instanceof String s) raw.add(s);
        }
        JSONObject x = v.optJSONObject("assetIndex");
        String[][] vars = {{"auth_player_name", nick}, {"version_name", id}, {"game_directory", game.getPath()},
                {"assets_root", new File(root, "assets").getPath()},
                {"assets_index_name", x == null ? "legacy" : x.getString("id")}, {"auth_uuid", uuid(nick)},
                {"auth_access_token", "0"}, {"auth_session", "0"}, {"user_type", "legacy"},
                {"user_properties", "{}"}, {"version_type", v.optString("type", "release")}};
        for (String s : raw) {
            for (String[] k : vars) s = s.replace("${" + k[0] + "}", k[1]);
            args.add(s.replaceAll("\\$\\{[^}]*\\}", "0"));
        }
    }

    private void prop(String k, String v) {
        options.add("-D" + k + "=" + v);
    }

    /** Um terço da memória do aparelho, para o Android não fechar o jogo. */
    static int ram(long totalMb) {
        return (int) Math.max(512, Math.min(2048, totalMb / 3 / 64 * 64));
    }

    /** Primeira vez: começa leve. Depois vale o que a pessoa escolher no jogo. */
    static String firstOptions(String id, String lang) {
        if (!id.equals("1.16.5")) return "renderDistance:5\nmaxFps:60\ntutorialStep:none\nonboardAccessibility:false\nlang:" + lang + "\n";
        return "version:2586\nrenderDistance:4\ngraphicsMode:0\nao:0\nmaxFps:60\nenableVsync:false\nrenderClouds:\"false\"\n"
                + "particles:1\nentityShadows:false\nmipmapLevels:0\nbiomeBlendRadius:0\nentityDistanceScaling:0.5\n"
                + "tutorialStep:none\nlang:" + lang + "\n";
    }
}
