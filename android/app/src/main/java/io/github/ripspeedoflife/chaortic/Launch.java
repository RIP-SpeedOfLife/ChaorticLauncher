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

    /** Por enquanto: versões com Java 8 e LWJGL 3 (1.13 até 1.16.5). */
    static boolean playable(JSONObject v) {
        JSONObject j = v.optJSONObject("javaVersion");
        if (j != null && j.optInt("majorVersion", 8) != 8) return false;
        JSONArray libs = v.optJSONArray("libraries");
        for (int i = 0; libs != null && i < libs.length(); i++)
            if (libs.optJSONObject(i).optString("name").startsWith("org.lwjgl:lwjgl:3")) return true;
        return false;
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
     * @param natives pasta das bibliotecas .so do app
     */
    Launch(JSONObject v, File root, File game, File lwjgl, String natives, File tmp, String nick, int ramMb)
            throws JSONException, IOException {
        String id = v.getString("id");
        List<String> cp = new ArrayList<>();
        for (Mojang.Item i : Mojang.gameFiles(v)) {
            if (!i.path().startsWith("libraries/") || i.path().startsWith("libraries/org/lwjgl/")) continue;
            cp.add(new File(root, i.path()).getPath());
        }
        String[] jars = lwjgl.list();
        if (jars == null || jars.length == 0) throw new IOException("lwjgl");
        java.util.Arrays.sort(jars);
        for (String j : jars) cp.add(new File(lwjgl, j).getPath());
        cp.add(new File(root, "versions/" + id + "/" + id + ".jar").getPath());

        options.add("-Xms" + Math.min(256, ramMb) + "m");
        options.add("-Xmx" + ramMb + "m");
        options.add("-Xss1m");
        options.add("-Xrs");                        // deixa os sinais do Android para o Android
        options.add("-XX:+UseG1GC");
        options.add("-XX:MaxGCPauseMillis=50");
        options.add("-XX:ErrorFile=" + new File(game, "java-erro.log"));
        prop("java.class.path", String.join(":", cp));
        prop("java.library.path", natives);
        prop("java.io.tmpdir", tmp.getPath());
        prop("user.home", game.getPath());
        prop("user.dir", game.getPath());
        prop("os.name", "Linux");
        prop("java.awt.headless", "true");
        prop("org.lwjgl.librarypath", natives);
        prop("org.lwjgl.glfw.libname", natives + "/libchaos.so");
        // até a 1.16.5 o jogo usa comandos antigos do OpenGL: este traduz para o MobileGlues
        prop("org.lwjgl.opengl.libname", natives + "/libSimpleFPEWrapper.so");
        prop("org.lwjgl.openal.libname", natives + "/libopenal.so");
        prop("org.lwjgl.system.allocator", "system");
        prop("log4j2.formatMsgNoLookups", "true");
        prop("minecraft.launcher.brand", "ChaorticLauncher");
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
            args.add(s);
        }
    }

    private void prop(String k, String v) {
        options.add("-D" + k + "=" + v);
    }

    /** Um terço da memória do aparelho, para o Android não fechar o jogo. */
    static int ram(long totalMb) {
        return (int) Math.max(512, Math.min(2048, totalMb / 3 / 64 * 64));
    }

    /** Primeira vez na 1.16.5: começa leve. Depois vale o que a pessoa escolher no jogo. */
    static String firstOptions(String id, String lang) {
        if (!id.equals("1.16.5")) return null;
        return "version:2586\nrenderDistance:4\ngraphicsMode:0\nao:0\nmaxFps:60\nenableVsync:false\nrenderClouds:\"false\"\n"
                + "particles:1\nentityShadows:false\nmipmapLevels:0\nbiomeBlendRadius:0\nentityDistanceScaling:0.5\n"
                + "tutorialStep:none\nlang:" + lang + "\n";
    }
}
