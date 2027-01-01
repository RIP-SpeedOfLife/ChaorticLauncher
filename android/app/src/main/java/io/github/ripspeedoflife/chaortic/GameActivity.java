package io.github.ripspeedoflife.chaortic;

import android.app.Activity;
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
import java.io.IOException;
import java.util.List;
import java.util.Locale;

/** A tela do jogo. Roda em um processo separado (:game), que termina junto com o Minecraft. */
public final class GameActivity extends Activity implements SurfaceHolder.Callback {
    private static boolean started;                     // um jogo por processo
    private TextView status;
    private Controls controls;
    private SurfaceView screen;
    private Runnable ready;                             // o comando pronto, esperando a tela
    private boolean shown;
    private float scale;
    private int width, height;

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
        if (settings(this).getBoolean("steady", false)
                && getSystemService(android.os.PowerManager.class).isSustainedPerformanceModeSupported())
            getWindow().setSustainedPerformanceMode(true);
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
        String folder = getIntent().getStringExtra("instance"), nick = getIntent().getStringExtra("nick");
        new Thread(() -> {
            try {
                Runnable r = prepare(Instance.open(DownloadService.base(this), folder), nick);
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
    private Runnable prepare(Instance it, String nick) throws Exception {
        File files = getFilesDir(), root = DownloadService.root(this), game = it.game(), tmp = Machine.tmp(this);
        String natives = Machine.natives(this);
        Machine.unpack(this);
        Worlds.mkdirs(game);
        JSONObject v = new JSONObject(Installer.read(Mojang.jsonFile(root, it.version())));
        String mc = v.optString("jar", it.version());
        Installer.complete(root, v);
        Installer.legacyAssets(root, game, v);
        Launch.loaderFiles(it.loader(), game);
        int major = Jre.need(v), kind = Launch.lwjgl(v);
        boolean bits64 = android.os.Process.is64Bit();
        int[] last = {-1};
        Jre.install(new Installer(root, (d, t) -> {
            int p = (int) (d * 100 / t);
            if (p == last[0]) return;
            last[0] = p;
            runOnUiThread(() -> status.setText(getString(R.string.downloading, "Java " + major, p)));
        }), files, major, Machine.cpu(this));
        if (last[0] >= 0) runOnUiThread(() -> status.setText(R.string.opening));
        int ram = it.info.optInt("ram");
        if (ram <= 0) ram = Launch.ram(Machine.memoryMb(this), bits64);
        if (bits64 && it.loader().equals("quilt")) ram = Math.max(ram, 1536);      // ele converte o jogo todo na memória
        if (!bits64) ram = Launch.fit(ram, Installer.read(new File("/proc/self/maps")));
        Launch l = new Launch(v, root, game, Launch.pieces(files, kind),
                kind >= 34 ? new File(files, "lwjgl34").getPath() : natives, natives, tmp, nick, ram, bits64);
        File options = new File(game, "options.txt");
        String lang = Locale.getDefault().getLanguage();
        String first = Launch.firstOptions(mc, lang.equals("pt") ? "pt_br" : lang.equals("es") ? "es_es" : "en_us");
        if (!options.exists() && first != null) Worlds.write(options, first);
        else if (options.exists()) Launch.fixLang(options, mc);
        it.put("played", System.currentTimeMillis());
        return () -> {
            if (kind == 2 && mc.matches("1\\.([6-9]|1[0-2])(\\..*)?"))      // a 1.6 não acompanha a janela; nas outras a tela de carregar saía pequena
                l.args.addAll(List.of("--width", "" + width, "--height", "" + height));
            try {
                if (Machine.start(this, major, game, log(this), exit(this), l.options, l.mainClass, l.args) == 0) return;
                throw new IOException("thread");
            } catch (IOException e) {
                status.setText(getString(R.string.open_failed, e.toString()));
            }
        };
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
        width = w;
        height = ht;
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
