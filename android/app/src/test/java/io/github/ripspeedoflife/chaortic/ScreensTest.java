package io.github.ripspeedoflife.chaortic;

import static org.junit.Assert.*;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;

import java.io.File;
import java.io.FileOutputStream;

/** Abre cada tela de verdade e guarda uma foto em build/telas. */
@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 34)
public class ScreensTest {
    private static View find(View v, String text) {
        if (v instanceof TextView t && t.getText().toString().equals(text) && v.isShown()) return v;
        if (v instanceof ViewGroup g) for (int i = 0; i < g.getChildCount(); i++) {
            View f = find(g.getChildAt(i), text);
            if (f != null) return f;
        }
        return null;
    }

    private static void photo(android.app.Activity a, String name) throws Exception {
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        View v = a.getWindow().getDecorView();
        Bitmap b = Bitmap.createBitmap(v.getWidth(), v.getHeight(), Bitmap.Config.ARGB_8888);
        v.draw(new Canvas(b));
        File f = new File("build/telas/" + name + ".png");
        f.getParentFile().mkdirs();
        try (FileOutputStream o = new FileOutputStream(f)) {
            b.compress(Bitmap.CompressFormat.PNG, 100, o);
        }
    }

    private void all(String size, String lang) throws Exception {
        RuntimeEnvironment.setQualifiers(lang + "-" + size);
        var vk = new android.content.pm.FeatureInfo();
        vk.name = android.content.pm.PackageManager.FEATURE_VULKAN_HARDWARE_VERSION;
        vk.version = 1 << 22 | 1 << 12;
        if (!lang.equals("en"))
            Shadows.shadowOf(RuntimeEnvironment.getApplication().getPackageManager()).addSystemAvailableFeature(vk);
        File root = DownloadService.root(RuntimeEnvironment.getApplication());
        File v = new File(root, "versions/1.16.5");
        v.mkdirs();
        new File(v, ".ok").createNewFile();
        try (ActivityController<MainActivity> c = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = c.get();
            View w = a.getWindow().getDecorView();
            String n = lang + "-" + size.split("-")[0] + "-";
            photo(a, n + "inicio");
            find(w, a.getString(R.string.versions)).performClick();
            for (int i = 0; i < 100 && find(w, "26.2") == null; i++) {
                Thread.sleep(100);
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            }
            assertNotNull(find(w, "26.2"));
            photo(a, n + "versoes");
            DownloadService.start(a, new DownloadService.Task(new Mojang.Version("26.2", "release", "", "", ""), "fabric", "Teste"));
            DownloadService.percent = 42;
            DownloadService.state = DownloadService.RUNNING;
            DownloadService.listener.run();
            photo(a, n + "baixando");
            DownloadService.state = DownloadService.FAILED;
            DownloadService.error = new Installer.NoSpace(900);
            DownloadService.listener.run();
            find(w, a.getString(R.string.phone)).performClick();
            photo(a, n + "celular");
            find(w, a.getString(R.string.boost)).performClick();
            photo(a, n + "otimizar");
            File base = DownloadService.base(a);
            Instance it = Instance.create(base, "Com mods", "fabric-x", "1.21.1", "fabric");
            Worlds.write(new File(it.game(), "mods/um-mod.jar"), "x");
            find(w, a.getString(R.string.store)).performClick();
            for (int i = 0; i < 150 && find(w, a.getString(R.string.install)) == null; i++) {
                Thread.sleep(100);
                Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
            }
            assertNotNull(find(w, a.getString(R.string.install)));
            Thread.sleep(2500);
            photo(a, n + "loja");
            find(w, a.getString(R.string.datapacks)).performClick();
            photo(a, n + "loja2");
            for (int tab = 0; tab < 3; tab++) try (var i = Robolectric.buildActivity(InstanceActivity.class, new android.content.Intent()
                    .putExtra("instance", it.home.getName()).putExtra("tab", tab)).setup()) {
                photo(i.get(), n + (tab == 0 ? "mods" : tab == 1 ? "mundos" : "loja3"));
            }
            find(w, a.getString(R.string.phone)).performClick();
            c.recreate();
            assertNotNull(find(c.get().getWindow().getDecorView(), c.get().getString(R.string.what_runs)));
        } finally {
            DownloadService.state = DownloadService.IDLE;
        }
    }

    @Test public void tablet() throws Exception {
        all("w1280dp-h752dp-land-hdpi", "pt");
    }

    @Test public void tabletEmPe() throws Exception {
        all("w800dp-h1280dp-port-hdpi", "en");
    }

    @Test public void celular() throws Exception {
        all("w360dp-h760dp-port-xhdpi", "es");
    }
}
