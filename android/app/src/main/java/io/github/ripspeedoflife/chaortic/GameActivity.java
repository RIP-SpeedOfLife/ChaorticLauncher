package io.github.ripspeedoflife.chaortic;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** A tela do jogo. Roda em um processo separado (:game), que termina junto com o Minecraft. */
public final class GameActivity extends Activity implements SurfaceHolder.Callback {
    private static final String PIECES = "5";           // muda quando o Java ou o LWJGL do app mudarem
    private static boolean started;                     // um jogo por processo
    private TextView status;
    private Controls controls;
    private SurfaceView screen;
    private Runnable ready;                             // o comando pronto, esperando a tela
    private boolean shown;
    private float scale;

    static File dir(Context c) {
        return new File(DownloadService.root(c).getParentFile(), "jogo");
    }

    static File log(Context c) {
        return new File(c.getFilesDir(), "jogo.log");
    }

    static File exit(Context c) {
        return new File(c.getFilesDir(), "saida.txt");
    }

    static SharedPreferences settings(Context c) {
        return c.getSharedPreferences("ajustes", MODE_PRIVATE);
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 28)
            getWindow().getAttributes().layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        scale = getIntent().getIntExtra("scale", 60) / 100f;
        FrameLayout f = new FrameLayout(this);
        f.setBackgroundColor(Color.BLACK);
        screen = new SurfaceView(this);
        screen.getHolder().addCallback(this);
        f.addView(screen);
        controls = new Controls(this, scale);
        f.addView(controls);
        status = new TextView(this);
        status.setTextColor(0xFFFFF4C8);
        status.setTextSize(18);
        status.setGravity(Gravity.CENTER);
        status.setText(R.string.opening);
        f.addView(status);
        setContentView(f);
        hideBars();
        if (started) {
            status.setVisibility(View.GONE);
            return;
        }
        String id = getIntent().getStringExtra("id"), nick = getIntent().getStringExtra("nick");
        new Thread(() -> {
            try {
                Runnable r = prepare(id, nick);
                runOnUiThread(() -> {
                    ready = r;
                    go();
                });
            } catch (Exception e) {
                runOnUiThread(() -> status.setText(getString(R.string.open_failed, e.toString())));
            }
        }, "prepare").start();
    }

    private void go() {
        if (started || ready == null || !shown) return;
        started = true;
        ready.run();
        status.postDelayed(() -> status.setVisibility(View.GONE), 4000);
    }

    // ---------- preparar ----------
    private Runnable prepare(String id, String nick) throws Exception {
        File files = getFilesDir(), lwjgl = new File(files, "lwjgl"), lwjgl34 = new File(files, "lwjgl34");
        File mark = new File(files, "pecas.txt");
        String natives = getApplicationInfo().nativeLibraryDir, abi = cpu(this);
        String stamp = PIECES + " " + abi;
        if (!mark.isFile() || !Installer.read(mark).equals(stamp)) {
            for (File d : new File[]{Jre.dir(files, 8), lwjgl, lwjgl34}) Jre.wipe(d);
            unzip("pecas/jre8.zip.xz", Jre.dir(files, 8));
            unzip("pecas/lwjgl.zip.xz", lwjgl);
            unzip("pecas/lwjgl34.zip.xz", lwjgl34);
            write(mark, stamp);
        }
        File root = DownloadService.root(this), game = dir(this), tmp = new File(getCacheDir(), "jogo");
        for (File d : new File[]{game, tmp}) if (!d.isDirectory() && !d.mkdirs()) throw new IOException(d.getPath());
        JSONObject v = new JSONObject(Installer.read(Mojang.jsonFile(root, id)));
        Installer.complete(root, v);
        int major = Jre.need(v);
        boolean new34 = Launch.lwjgl(v) == 34;
        int[] last = {-1};
        Jre.install(new Installer(root, (d, t) -> {
            int p = (int) (d * 100 / t);
            if (p == last[0]) return;
            last[0] = p;
            runOnUiThread(() -> status.setText(getString(R.string.downloading, "Java " + major, p)));
        }), files, major, abi);
        if (last[0] >= 0) runOnUiThread(() -> status.setText(R.string.opening));
        File jre = Jre.dir(files, major);
        ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(m);
        Launch l = new Launch(v, root, game, new34 ? lwjgl34 : lwjgl, new34 ? lwjgl34.getPath() : natives, natives, tmp, nick, Launch.ram(m.totalMem >> 20));
        File options = new File(game, "options.txt");
        String lang = Locale.getDefault().getLanguage();
        String first = Launch.firstOptions(id, lang.equals("pt") ? "pt_br" : lang.equals("es") ? "es_es" : "en_us");
        if (!options.exists() && first != null) write(options, first);

        File libs = new File(jre, major > 8 ? "lib" : abi.equals("arm64") ? "lib/aarch64" : "lib/amd64");
        String[] load = {major > 8 ? "libjli" : "jli/libjli", "server/libjvm", "libverify", "libjava", "libzip", "libnet", "libnio"};
        for (int i = 0; i < load.length; i++) load[i] = new File(libs, load[i] + ".so").getPath();
        File mg = new File(files, "mobileglues");
        if (!mg.isDirectory() && !mg.mkdirs()) throw new IOException(mg.getPath());
        String[] env = {"HOME", game.getPath(), "TMPDIR", tmp.getPath(), "JAVA_HOME", jre.getPath(),
                "MG_DIR_PATH", mg.getPath(), "CHAOS_GL", natives + "/libmobileglues.so", "LIBGL_ES", "3",
                "SFPEW_EGL", natives + "/libmobileglues.so"};
        write(exit(this), "?");                         // continua assim se o jogo cair de repente
        return () -> {
            if (Game.start(log(this).getPath(), exit(this).getPath(), env, load, l.options.toArray(new String[0]),
                    l.mainClass, l.args.toArray(new String[0])) != 0)
                status.setText(getString(R.string.open_failed, "thread"));
        };
    }

    private static void write(File f, String s) throws IOException {
        try (FileOutputStream o = new FileOutputStream(f)) {
            o.write(s.getBytes(StandardCharsets.UTF_8));
        }
    }

    /** "arm64" ou "x86_64" */
    static String cpu(Context c) {
        return new File(c.getApplicationInfo().nativeLibraryDir).getName();
    }

    private void unzip(String asset, File to) throws IOException {
        byte[] b = new byte[65536];
        try (InputStream in = getAssets().open(asset);
             ZipInputStream z = new ZipInputStream(asset.endsWith(".xz") ? new org.tukaani.xz.XZInputStream(in) : in)) {
            for (ZipEntry e; (e = z.getNextEntry()) != null; ) {
                if (e.isDirectory()) continue;
                Mojang.safe(e.getName());
                File f = new File(to, e.getName()), d = f.getParentFile();
                if (!d.isDirectory() && !d.mkdirs()) throw new IOException(d.getPath());
                try (OutputStream o = new FileOutputStream(f)) {
                    for (int r; (r = z.read(b)) > 0; ) o.write(b, 0, r);
                }
            }
        }
    }

    // ---------- tela ----------
    @Override
    public void surfaceCreated(SurfaceHolder h) {
    }

    @Override
    public void surfaceChanged(SurfaceHolder h, int format, int w, int ht) {
        int vw = screen.getWidth(), vh = screen.getHeight();
        if (vw <= 0 || vh <= 0 || vw < vh) return;                  // ainda girando para deitado
        int gw = Math.round(vw * scale) & ~1, gh = Math.round(vh * scale) & ~1;
        if (w != gw || ht != gh) {
            h.setFixedSize(gw, gh);                                 // o Android amplia para a tela toda
            return;
        }
        Surface s = h.getSurface();
        Game.surface(s, w, ht, getWindowManager().getDefaultDisplay().getRefreshRate());
        shown = true;
        go();
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder h) {
        shown = false;
        Game.surface(null, 0, 0, 0);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (started) Game.focus(true);
    }

    @Override
    protected void onPause() {
        controls.releaseAll();
        if (started) Game.focus(false);                 // o jogo pausa e salva sozinho
        super.onPause();
    }

    @Override
    public void onWindowFocusChanged(boolean on) {
        super.onWindowFocusChanged(on);
        if (on) hideBars();
    }

    private void hideBars() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getDecorView().getWindowInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    /** Voltar do Android = Esc do jogo. Teclado físico também funciona. */
    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        if (!started) return super.dispatchKeyEvent(e);
        int k = Keys.glfw(e.getKeyCode());
        if (k == 0) return super.dispatchKeyEvent(e);
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN;
        Game.key(k, down ? e.getRepeatCount() > 0 ? 2 : 1 : 0, Keys.mods(e));
        int c = e.getUnicodeChar();
        if (down && c >= 32 && !e.isCtrlPressed()) Game.chr(c);
        return true;
    }
}
