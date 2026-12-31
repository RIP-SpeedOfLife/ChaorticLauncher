package io.github.ripspeedoflife.chaortic;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.pm.FeatureInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.content.res.ColorStateList;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Spinner;
import android.widget.Toast;

import java.io.File;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public final class MainActivity extends Activity {
    private static final int ACCENT = 0xFFC8141E, GOLD = 0xFFF5BE14, CARD = 0xFF2A0F08, CARD_H = 0xFF4A2015,
            CREAM = 0xFFFFF4C8, MUTED = 0xFFC9B7AC;
    private static final int HOME = 0, VERSIONS = 1, PHONE = 2;

    private static List<Mojang.Version> versions;       // fica enquanto o app estiver vivo
    private boolean loading, failed, snapshots;
    private String query = "";
    private int tab = HOME;
    private FrameLayout page;
    private final Button[] tabs = new Button[3];
    private LinearLayout bar;
    private TextView barText;
    private ProgressBar barProgress;
    private Button barButton;
    private VersionList list;
    private int lastState = -1;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (b != null) tab = b.getInt("tab");
        LinearLayout all = column();
        page = new FrameLayout(this);
        all.addView(page, new LinearLayout.LayoutParams(-1, 0, 1));
        all.addView(downloadBar());
        LinearLayout nav = new LinearLayout(this);
        nav.setPadding(dp(8), dp(6), dp(8), dp(6));
        int[] names = {R.string.home, R.string.versions, R.string.phone};
        for (int i = 0; i < 3; i++) {
            int n = i;
            tabs[i] = button(getString(names[i]), CARD, CREAM, v -> show(n));
            nav.addView(tabs[i], weight());
        }
        all.addView(nav);
        all.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = in.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else v.setPadding(in.getSystemWindowInsetLeft(), in.getSystemWindowInsetTop(),
                    in.getSystemWindowInsetRight(), in.getSystemWindowInsetBottom());
            return in;
        });
        setContentView(all);
        show(tab);
    }

    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putInt("tab", tab);
    }

    @Override
    protected void onStart() {
        super.onStart();
        DownloadService.listener = this::refresh;
        lastState = -1;
        refresh();
        lastGame();
    }

    @Override
    protected void onStop() {
        DownloadService.listener = null;
        super.onStop();
    }

    // ---------- páginas ----------
    private void show(int n) {
        tab = n;
        for (int i = 0; i < 3; i++) paint(tabs[i], i == n ? ACCENT : CARD, i == n ? Color.WHITE : CREAM);
        page.removeAllViews();
        list = null;
        page.addView(n == HOME ? home() : n == VERSIONS ? versionsPage() : phone());
    }

    private View home() {
        LinearLayout c = body();
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.logo);
        top.addView(logo, new LinearLayout.LayoutParams(dp(56), dp(56)));
        TextView name = text("Chaortic Launcher", 24, CREAM, true);
        name.setPadding(dp(12), 0, 0, 0);
        top.addView(name);
        c.addView(top);
        card(c).addView(text(getString(R.string.test_note), 15, CREAM, false));
        c.addView(title(R.string.player));
        LinearLayout me = card(c);
        EditText nick = new EditText(this);
        nick.setHint(R.string.nick);
        nick.setSingleLine(true);
        nick.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        nick.setTextColor(CREAM);
        nick.setHintTextColor(MUTED);
        nick.setText(GameActivity.settings(this).getString("nick", ""));
        nick.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence a, int b, int d, int e) {
            }

            public void onTextChanged(CharSequence a, int b, int d, int e) {
            }

            public void afterTextChanged(Editable e) {
                GameActivity.settings(MainActivity.this).edit().putString("nick", e.toString().trim()).apply();
            }
        });
        me.addView(nick);
        me.addView(text(getString(R.string.nick_note), 13, MUTED, false));
        LinearLayout q = new LinearLayout(this);
        q.setGravity(Gravity.CENTER_VERTICAL);
        q.addView(text(getString(R.string.sharpness), 15, CREAM, false), weight());
        Spinner sp = new Spinner(this);
        String[] names = new String[SCALES.length];
        for (int i = 0; i < names.length; i++) names[i] = SCALES[i] + "%";
        android.widget.ArrayAdapter<String> ad = new android.widget.ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, names);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        sp.setMinimumHeight(dp(48));
        for (int i = 0; i < SCALES.length; i++) if (SCALES[i] == scale()) sp.setSelection(i);
        sp.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            public void onItemSelected(android.widget.AdapterView<?> a, View v, int i, long l) {
                GameActivity.settings(MainActivity.this).edit().putInt("scale", SCALES[i]).apply();
            }

            public void onNothingSelected(android.widget.AdapterView<?> a) {
            }
        });
        q.addView(sp);
        me.addView(q);
        me.addView(text(getString(R.string.sharpness_note), 13, MUTED, false));
        c.addView(title(R.string.installed));
        List<String> have = Installer.installed(DownloadService.root(this));
        if (have.isEmpty()) c.addView(text(getString(R.string.none), 15, MUTED, false));
        for (String id : have) {
            LinearLayout k = card(c);
            k.addView(text(id, 18, CREAM, true));
            LinearLayout r = new LinearLayout(this);
            boolean can = playable(id);
            Button play = button(getString(can ? R.string.play : R.string.play_soon), can ? GOLD : CARD_H,
                    can ? 0xFF2A1500 : MUTED, can ? v -> play(id) : null);
            play.setEnabled(can);
            r.addView(play, weight());
            r.addView(button(getString(R.string.delete), CARD_H, CREAM, v -> askDelete(id)));
            k.addView(r);
        }
        TextView d = text(getString(R.string.disclaimer), 12, MUTED, false);
        d.setPadding(0, dp(24), 0, 0);
        c.addView(d);
        return scroll(c);
    }

    private View versionsPage() {
        LinearLayout c = body();
        EditText q = new EditText(this);
        q.setHint(R.string.search);
        q.setText(query);
        q.setSingleLine(true);
        q.setTextColor(CREAM);
        q.setHintTextColor(MUTED);
        c.addView(q);
        CheckBox s = new CheckBox(this);
        s.setText(R.string.snapshots);
        s.setTextColor(CREAM);
        s.setMinHeight(dp(48));
        s.setChecked(snapshots);
        c.addView(s);
        TextView empty = text("", 16, MUTED, false);
        empty.setGravity(Gravity.CENTER);
        empty.setPadding(0, dp(40), 0, 0);
        c.addView(empty);
        ListView l = new ListView(this);
        l.setDivider(null);
        l.setDividerHeight(dp(8));
        list = new VersionList(empty, l);
        l.setAdapter(list);
        c.addView(l, new LinearLayout.LayoutParams(-1, 0, 1));
        q.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence a, int b, int d, int e) {
            }

            public void onTextChanged(CharSequence a, int b, int d, int e) {
            }

            public void afterTextChanged(Editable e) {
                query = e.toString();
                if (list != null) list.update();
            }
        });
        s.setOnCheckedChangeListener((v, on) -> {
            snapshots = on;
            if (list != null) list.update();
        });
        empty.setOnClickListener(v -> load());
        if (versions == null) load();
        list.update();
        return c;
    }

    private void load() {
        if (loading || versions != null) return;
        loading = true;
        failed = false;
        if (list != null) list.update();
        File cache = new File(getCacheDir(), "versions.json");
        new Thread(() -> {
            List<Mojang.Version> got = null;
            try {
                String t = Installer.get(Mojang.manifest);
                got = Mojang.parseVersions(t);
                try (java.io.FileOutputStream o = new java.io.FileOutputStream(cache)) {
                    o.write(t.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }
            } catch (Exception e) {
                if (got == null) try {
                    got = Mojang.parseVersions(Installer.read(cache));      // sem internet: a última lista
                } catch (Exception ignored) {
                }
            }
            List<Mojang.Version> r = got;
            runOnUiThread(() -> {
                loading = false;
                versions = r;
                failed = r == null;
                if (list != null) list.update();
            });
        }, "versions").start();
    }

    private final class VersionList extends BaseAdapter {
        private final TextView empty;
        private final ListView view;
        private List<Mojang.Version> shown = new ArrayList<>();
        private Set<String> have = new HashSet<>();

        VersionList(TextView empty, ListView view) {
            this.empty = empty;
            this.view = view;
        }

        void update() {
            have = new HashSet<>(Installer.installed(DownloadService.root(MainActivity.this)));
            shown = new ArrayList<>();
            String q = query.trim().toLowerCase(Locale.ROOT);
            if (versions != null) for (Mojang.Version v : versions)
                if ((snapshots || v.release()) && v.id().toLowerCase(Locale.ROOT).contains(q)) shown.add(v);
            empty.setText(loading ? getString(R.string.loading) : failed
                    ? getString(R.string.list_fail) + "\n\n" + getString(R.string.retry) : "");
            empty.setVisibility(versions == null ? View.VISIBLE : View.GONE);
            view.setVisibility(versions == null ? View.GONE : View.VISIBLE);
            notifyDataSetChanged();
        }

        public int getCount() {
            return shown.size();
        }

        public Mojang.Version getItem(int i) {
            return shown.get(i);
        }

        public long getItemId(int i) {
            return i;
        }

        public View getView(int i, View old, ViewGroup parent) {
            LinearLayout r = (LinearLayout) old;
            if (r == null) {
                r = new LinearLayout(MainActivity.this);
                r.setGravity(Gravity.CENTER_VERTICAL);
                r.setPadding(dp(14), dp(6), dp(8), dp(6));
                r.setBackground(shape(CARD));
                LinearLayout t = column();
                t.addView(text("", 17, CREAM, true));
                t.addView(text("", 13, MUTED, false));
                r.addView(t, weight());
                r.addView(button("", ACCENT, Color.WHITE, null));
                r.addView(text(getString(R.string.have), 15, GOLD, true));
            }
            Mojang.Version v = getItem(i);
            LinearLayout t = (LinearLayout) r.getChildAt(0);
            ((TextView) t.getChildAt(0)).setText(v.id());
            ((TextView) t.getChildAt(1)).setText(v.release() ? v.date() : v.date() + "  ·  " + v.type());
            Button b = (Button) r.getChildAt(1);
            boolean has = have.contains(v.id());
            b.setText(R.string.download);
            b.setVisibility(has ? View.GONE : View.VISIBLE);
            b.setOnClickListener(x -> download(v));
            r.getChildAt(2).setVisibility(has ? View.VISIBLE : View.GONE);
            r.getChildAt(2).setPadding(0, dp(12), dp(8), dp(12));
            return r;
        }
    }

    private View phone() {
        ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(m);
        int vk = 0;
        FeatureInfo[] has = getPackageManager().getSystemAvailableFeatures();
        if (has != null) for (FeatureInfo f : has)
            if (PackageManager.FEATURE_VULKAN_HARDWARE_VERSION.equals(f.name)) vk = f.version;
        Device d = new Device(Process.is64Bit(), vk >>> 22, (vk >> 12) & 0x3ff, m.totalMem >> 20);
        File root = getExternalFilesDir(null);
        long free = (root != null ? root : getFilesDir()).getUsableSpace();
        StringBuilder s = new StringBuilder();
        line(s, R.string.model, Build.MANUFACTURER + " " + Build.MODEL);
        line(s, R.string.system, getString(R.string.bits, Build.VERSION.RELEASE, d.bits64() ? 64 : 32));
        line(s, R.string.memory, String.format(Locale.getDefault(), "%.1f GB", m.totalMem / 1073741824.0));
        s.append("Vulkan: ").append(vk == 0 ? getString(R.string.no_vulkan) : d.vkMajor() + "." + d.vkMinor()).append('\n');
        line(s, R.string.free, String.format(Locale.getDefault(), "%.1f GB", free / 1073741824.0));
        LinearLayout c = body();
        c.addView(title(R.string.phone));
        TextView info = text(s.toString().trim(), 16, CREAM, false);
        info.setLineSpacing(dp(6), 1);
        card(c).addView(info);
        c.addView(title(R.string.what_runs));
        int[] eras = {R.string.e_vulkan, R.string.e_modern, R.string.e_old};
        for (int i = 0; i < 3; i++) {
            LinearLayout k = card(c);
            String r = getString(d.verdict(i));
            k.addView(text(getString(eras[i]), 17, CREAM, true));
            k.addView(text(r, 15, GOLD, false));
            s.append(getString(eras[i])).append(": ").append(r).append('\n');
        }
        c.addView(text(getString(R.string.estimate), 13, MUTED, false));
        c.addView(button(getString(R.string.copy), ACCENT, Color.WHITE, v -> {
            getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Chaortic", s.toString()));
            toast(getString(R.string.copied));
        }));
        return scroll(c);
    }

    private void line(StringBuilder s, int name, String value) {
        s.append(getString(name)).append(": ").append(value).append('\n');
    }

    // ---------- jogar ----------
    private static final int[] SCALES = {40, 50, 60, 75, 100};

    private int scale() {
        return GameActivity.settings(this).getInt("scale", 60);
    }

    private boolean playable(String id) {
        if (!Process.is64Bit()) return false;               // as peças de 32 bits ainda não estão no app
        try {
            return Launch.playable(new org.json.JSONObject(
                    Installer.read(Mojang.jsonFile(DownloadService.root(this), id))));
        } catch (Exception e) {
            return false;
        }
    }

    private void play(String id) {
        String nick = GameActivity.settings(this).getString("nick", "");
        if (!Launch.goodNick(nick)) {
            toast(getString(R.string.nick_bad));
            return;
        }
        if (DownloadService.active()) {
            toast(getString(R.string.busy));
            return;
        }
        startActivity(new android.content.Intent(this, GameActivity.class).putExtra("id", id)
                .putExtra("nick", nick).putExtra("scale", scale()));
    }

    private boolean gameAlive() {
        List<ActivityManager.RunningAppProcessInfo> l = getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (l != null) for (ActivityManager.RunningAppProcessInfo p : l) if (p.processName.endsWith(":game")) return true;
        return false;
    }

    /** Se o último jogo caiu, oferece mandar o registro. */
    private void lastGame() {
        File f = GameActivity.exit(this);
        if (!f.isFile() || gameAlive()) return;
        String code;
        try {
            code = Installer.read(f).trim();
        } catch (Exception e) {
            code = "?";
        }
        f.delete();
        if (code.equals("0")) return;
        String report = report(code);
        new AlertDialog.Builder(this).setTitle(R.string.crashed).setMessage(R.string.crashed_text)
                .setNegativeButton(R.string.close, null)
                .setPositiveButton(R.string.send_log, (d, w) -> startActivity(android.content.Intent.createChooser(
                        new android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain")
                                .putExtra(android.content.Intent.EXTRA_TEXT, report), null)))
                .setNeutralButton(R.string.copy_log, (d, w) -> {
                    getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("log", report));
                    toast(getString(R.string.copied));
                }).show();
    }

    private String report(String code) {
        StringBuilder s = new StringBuilder("Chaortic Android 0.2 - saída ").append(code).append('\n')
                .append(Build.MANUFACTURER).append(' ').append(Build.MODEL).append(", Android ")
                .append(Build.VERSION.RELEASE).append('\n');
        if (Build.VERSION.SDK_INT >= 30)
            for (android.app.ApplicationExitInfo x : getSystemService(ActivityManager.class)
                    .getHistoricalProcessExitReasons(null, 0, 5))
                if (x.getProcessName().endsWith(":game")) {
                    s.append("motivo ").append(x.getReason()).append(" status ").append(x.getStatus())
                            .append(" memória ").append(x.getRss() >> 10).append(" MB: ")
                            .append(x.getDescription()).append('\n');
                    break;
                }
        s.append("\n== jogo ==\n").append(tail(GameActivity.log(this), 40000, false));
        File java = new File(GameActivity.dir(this), "java-erro.log");
        if (java.isFile()) s.append("\n== java ==\n").append(tail(java, 12000, true));
        return s.toString();
    }

    private static String tail(File f, int max, boolean start) {
        try {
            String t = Installer.read(f);
            return t.length() <= max ? t : start ? t.substring(0, max) : t.substring(t.length() - max);
        } catch (Exception e) {
            return "(" + e + ")";
        }
    }

    // ---------- baixar e apagar ----------
    private void download(Mojang.Version v) {
        if (DownloadService.active()) {
            toast(getString(R.string.busy));
            return;
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        DownloadService.start(this, v);
        refresh();
    }

    private void askDelete(String id) {
        if (DownloadService.active()) {
            toast(getString(R.string.busy));
            return;
        }
        new AlertDialog.Builder(this).setMessage(getString(R.string.delete_ask, id))
                .setNegativeButton(R.string.cancel, null)
                .setPositiveButton(R.string.delete, (d, w) -> new Thread(() -> {
                    Exception bad = null;
                    try {
                        Installer.delete(DownloadService.root(this), id);
                    } catch (Exception e) {
                        bad = e;
                    }
                    Exception b = bad;
                    runOnUiThread(() -> {
                        if (b != null) toast(b.toString());
                        if (tab == HOME) show(HOME);
                    });
                }, "delete").start()).show();
    }

    private View downloadBar() {
        bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(16), dp(6), dp(8), dp(6));
        bar.setBackgroundColor(CARD);
        LinearLayout t = column();
        barText = text("", 14, CREAM, false);
        t.addView(barText);
        barProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        t.addView(barProgress, new LinearLayout.LayoutParams(-1, -2));
        bar.addView(t, weight());
        barButton = button("", CARD_H, CREAM, null);
        bar.addView(barButton);
        return bar;
    }

    private void refresh() {
        int s = DownloadService.state;
        Mojang.Version v = DownloadService.version;
        boolean on = DownloadService.active();
        bar.setVisibility(s == DownloadService.IDLE || v == null ? View.GONE : View.VISIBLE);
        if (v != null) {
            barText.setText(switch (s) {
                case DownloadService.PREPARING -> getString(R.string.preparing, v.id());
                case DownloadService.RUNNING -> getString(R.string.downloading, v.id(), DownloadService.percent);
                case DownloadService.DONE -> getString(R.string.done, v.id());
                case DownloadService.FAILED -> getString(R.string.failed, v.id(), why(DownloadService.error));
                default -> getString(R.string.canceled);
            });
            barProgress.setVisibility(on ? View.VISIBLE : View.GONE);
            barProgress.setIndeterminate(s == DownloadService.PREPARING);
            barProgress.setProgress(DownloadService.percent);
            boolean again = s == DownloadService.FAILED || s == DownloadService.CANCELED;
            barButton.setText(on ? getString(R.string.cancel) : again ? getString(R.string.retry) : "OK");
            barButton.setOnClickListener(x -> {
                if (DownloadService.active()) DownloadService.cancel();
                else if (again) download(v);
                else {
                    DownloadService.state = DownloadService.IDLE;
                    refresh();
                }
            });
        }
        if (s != lastState && !on) {
            if (tab == HOME) show(HOME);
            else if (list != null) list.update();
        }
        lastState = s;
    }

    private String why(Throwable e) {
        if (e instanceof Installer.NoSpace n) return getString(R.string.no_space, n.mb);
        if (e instanceof java.net.SocketException || e instanceof java.net.UnknownHostException
                || e instanceof java.net.SocketTimeoutException || e instanceof javax.net.ssl.SSLException)
            return getString(R.string.net_error);
        return String.valueOf(e);
    }

    // ---------- peças ----------
    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout body() {
        LinearLayout l = column();
        l.setPadding(dp(16), dp(16), dp(16), dp(8));
        return l;
    }

    private View scroll(View v) {
        ScrollView s = new ScrollView(this);
        s.addView(v);
        return s;
    }

    private LinearLayout.LayoutParams weight() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
        p.setMargins(dp(4), dp(4), dp(4), dp(4));
        return p;
    }

    private LinearLayout card(LinearLayout into) {
        LinearLayout k = column();
        k.setPadding(dp(16), dp(14), dp(16), dp(14));
        k.setBackground(shape(CARD));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.setMargins(0, dp(10), 0, dp(4));
        into.addView(k, p);
        return k;
    }

    private TextView title(int id) {
        TextView t = text(getString(id), 20, GOLD, true);
        t.setPadding(0, dp(18), 0, dp(4));
        return t;
    }

    private TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private Button button(String s, int color, int fg, View.OnClickListener click) {
        Button b = new Button(this, null, 0, android.R.style.Widget_Material_Button_Borderless);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setMinHeight(dp(48));
        b.setPadding(dp(12), 0, dp(12), 0);
        b.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
        p.setMargins(dp(4), dp(4), dp(4), dp(4));
        b.setLayoutParams(p);
        paint(b, color, fg);
        if (click != null) b.setOnClickListener(click);
        return b;
    }

    private void paint(Button b, int color, int fg) {
        b.setTextColor(fg);
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x40FFFFFF), shape(color), null));
    }

    private GradientDrawable shape(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(12));
        return g;
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }
}
