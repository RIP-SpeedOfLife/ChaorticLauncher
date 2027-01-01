package io.github.ripspeedoflife.chaortic;

import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.pm.FeatureInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Spinner;

import java.io.File;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public final class MainActivity extends Ui {
    private static final int HOME = 0, VERSIONS = 1, STORE = 2, BOOST = 3, PHONE = 4;

    private static List<Mojang.Version> versions;       // fica enquanto o app estiver vivo
    private boolean loading, failed, snapshots;
    private String query = "";
    private int tab = HOME;
    private FrameLayout page;
    private final Button[] tabs = new Button[5];
    private final Store store = new Store(this);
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
        LinearLayout nav = line();
        nav.setPadding(dp(8), dp(6), dp(8), dp(6));
        int[] names = {R.string.home, R.string.versions, R.string.store, R.string.boost, R.string.phone};
        for (int i = 0; i < 5; i++) {
            int n = i;
            tabs[i] = button(getString(names[i]), CARD, CREAM, v -> show(n));
            tabs[i].setPadding(dp(2), 0, dp(2), 0);
            LinearLayout.LayoutParams p = weight();
            p.height = dp(48);
            p.setMargins(dp(2), dp(4), dp(2), dp(4));
            nav.addView(tabs[i], p);
        }
        all.addView(nav);
        insets(all);
        setContentView(all);
        try {
            Instance.migrate(DownloadService.base(this), Installer.installed(DownloadService.root(this)));
        } catch (java.io.IOException e) {
            toast(why(e));
        }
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
        for (int i = 0; i < 5; i++) paint(tabs[i], i == n ? ACCENT : CARD, i == n ? Color.WHITE : CREAM);
        page.removeAllViews();
        list = null;
        page.addView(n == HOME ? home() : n == VERSIONS ? versionsPage() : n == STORE ? shop() : n == BOOST ? boost() : phone());
    }

    private View home() {
        LinearLayout c = body();
        LinearLayout top = line();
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
        c.addView(title(R.string.instances));
        List<Instance> all = Instance.list(DownloadService.base(this));
        if (all.isEmpty()) c.addView(text(getString(R.string.none), 15, MUTED, false));
        for (Instance it : all) {
            LinearLayout k = card(c);
            k.addView(text(it.name(), 18, CREAM, true));
            k.addView(text(it.mc() + (it.modded() ? "  ·  " + Loaders.name(it.loader()) : ""), 14, MUTED, false));
            LinearLayout r = line();
            boolean can = playable(it.version());
            Button play = button(getString(can ? R.string.play : R.string.play_soon), can ? GOLD : CARD_H,
                    can ? 0xFF2A1500 : MUTED, can ? v -> play(it) : null);
            play.setEnabled(can);
            LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(-1, -2);
            wide.setMargins(dp(4), dp(8), dp(4), dp(4));
            k.addView(play, wide);
            r.addView(button(getString(it.modded() ? R.string.mods : R.string.packs), CARD_H, CREAM, v -> open(it, InstanceActivity.MODS)), weight());
            r.addView(button(getString(R.string.worlds), CARD_H, CREAM, v -> open(it, InstanceActivity.WORLDS)), weight());
            Button more = button("⋮", CARD_H, CREAM, v -> more(it));
            more.setContentDescription(getString(R.string.more));
            more.setMinWidth(dp(48));
            r.addView(more);
            k.addView(r);
        }
        c.addView(button(getString(R.string.new_instance), ACCENT, Color.WHITE, v -> show(VERSIONS)));
        TextView d = text(getString(R.string.disclaimer), 12, MUTED, false);
        d.setPadding(0, dp(24), 0, 0);
        c.addView(d);
        return scroll(c);
    }

    /** A loja de mods, para a instância escolhida em cima. */
    private View shop() {
        LinearLayout c = body();
        c.addView(title(R.string.store_title));
        List<Instance> all = Instance.list(DownloadService.base(this));
        if (all.isEmpty()) {
            c.addView(text(getString(R.string.none), 15, MUTED, false));
            c.addView(button(getString(R.string.new_instance), ACCENT, Color.WHITE, v -> show(VERSIONS)));
            return scroll(c);
        }
        String[] n = new String[all.size()];
        int at = -1;
        for (int i = 0; i < n.length; i++) {
            Instance it = all.get(i);
            n[i] = it.name() + "  (" + it.mc() + (it.modded() ? " " + Loaders.name(it.loader()) : "") + ")";
            if (it.home.getName().equals(chosen) || at < 0 && chosen == null && it.modded()) at = i;
        }
        if (at < 0) at = 0;
        row(c, getString(R.string.store_into), spinner(n, at, i -> {
            chosen = all.get(i).home.getName();
            show(STORE);
        }));
        store.use(all.get(at));
        store.draw(c);
        return scroll(c);
    }

    @Override
    protected void onNewIntent(android.content.Intent i) {
        super.onNewIntent(i);
        if (i.getBooleanExtra("home", false)) show(HOME);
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
            b.setText(R.string.create);
            b.setOnClickListener(x -> create(v));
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
    private void open(Instance it, int what) {
        startActivity(new android.content.Intent(this, InstanceActivity.class)
                .putExtra("instance", it.home.getName()).putExtra("tab", what));
    }

    private void more(Instance it) {
        choose(it.name(), new String[]{getString(R.string.boost), getString(R.string.rename), getString(R.string.delete)}, i -> {
            if (i == 0) {
                chosen = it.home.getName();
                show(BOOST);
            } else if (i == 1) askText(R.string.rename, it.name(), n -> {
                try {
                    it.put("name", n);
                } catch (java.io.IOException e) {
                    toast(why(e));
                }
                show(HOME);
            });
            else delete(it);
        });
    }

    /** A pasta vai para a lixeira do app; a versão do jogo só é apagada se nenhuma outra instância usar. */
    private void delete(Instance it) {
        if (DownloadService.active()) {
            toast(getString(R.string.busy));
            return;
        }
        if (!closed()) return;
        ask(getString(it.info.optString("dir").isEmpty() ? R.string.delete_ask : R.string.delete_shared, it.name()), R.string.delete, () -> work(() -> {
            File base = DownloadService.base(this), root = DownloadService.root(this);
            it.trash(DownloadService.trash(this));
            Set<String> used = new HashSet<>();
            for (Instance o : Instance.list(base)) {
                used.add(o.version());
                used.add(o.mc());
            }
            for (String v : new String[]{it.version(), it.mc()})
                if (!used.contains(v) && Installer.installed(root).contains(v)) Installer.delete(root, v);
            return null;
        }, x -> show(HOME)));
    }

    // ---------- otimizar ----------
    private String chosen;                              // a instância aberta na aba

    private View boost() {
        LinearLayout c = body();
        c.addView(title(R.string.boost));
        c.addView(text(getString(R.string.boost_note), 14, MUTED, false));
        LinearLayout k = card(c);
        k.addView(text(getString(R.string.whole_phone), 17, CREAM, true));
        String[] names = new String[SCALES.length];
        int sel = 2;
        for (int i = 0; i < names.length; i++) {
            names[i] = SCALES[i] + "%";
            if (SCALES[i] == scale()) sel = i;
        }
        row(k, getString(R.string.sharpness), spinner(names, sel,
                i -> GameActivity.settings(this).edit().putInt("scale", SCALES[i]).apply()));
        k.addView(text(getString(R.string.sharpness_note), 13, MUTED, false));
        if (getSystemService(android.os.PowerManager.class).isSustainedPerformanceModeSupported()) {
            k.addView(toggle(getString(R.string.steady), GameActivity.settings(this).getBoolean("steady", false),
                    on -> GameActivity.settings(this).edit().putBoolean("steady", on).apply()));
            k.addView(text(getString(R.string.steady_note), 13, MUTED, false));
        }
        List<Instance> all = Instance.list(DownloadService.base(this));
        if (all.isEmpty()) {
            c.addView(text(getString(R.string.none), 15, MUTED, false));
            return scroll(c);
        }
        String[] n = new String[all.size()];
        int at = 0;
        for (int i = 0; i < n.length; i++) {
            n[i] = all.get(i).name();
            if (all.get(i).home.getName().equals(chosen)) at = i;
        }
        Instance it = all.get(at);
        c.addView(title(R.string.one_instance));
        c.addView(spinner(n, at, i -> {
            chosen = all.get(i).home.getName();
            show(BOOST);
        }));

        LinearLayout v = card(c);
        v.addView(text(getString(R.string.video), 17, CREAM, true));
        v.addView(text(getString(R.string.video_note), 13, MUTED, false));
        int[] labels = {R.string.video_weak, R.string.video_fast, R.string.video_fair};
        LinearLayout r = line();
        for (int i = 0; i < 3; i++) {
            String level = Boost.LEVELS[i];
            boolean on = level.equals(Boost.level(it));
            r.addView(button(getString(labels[i]), on ? ACCENT : CARD_H, on ? Color.WHITE : CREAM, x -> video(it, level)), weight());
        }
        v.addView(r);
        if (!Boost.level(it).isEmpty()) v.addView(button(getString(R.string.undo), CARD_H, CREAM, x -> video(it, null)));

        LinearLayout m = card(c);
        boolean bits64 = Process.is64Bit();
        long total = Machine.memoryMb(this);
        int max = Boost.maxRam(total, bits64), good = Launch.ram(total, bits64), now = it.info.optInt("ram", good);
        TextView ram = text(getString(R.string.ram, now), 17, CREAM, true);
        m.addView(ram);
        android.widget.SeekBar bar = new android.widget.SeekBar(this);
        bar.setMax((max - 512) / 64);
        bar.setProgress((now - 512) / 64);
        bar.setPadding(dp(16), dp(16), dp(16), dp(16));
        bar.setOnSeekBarChangeListener(new android.widget.SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(android.widget.SeekBar s, int p, boolean user) {
                ram.setText(getString(R.string.ram, 512 + p * 64));
            }

            public void onStartTrackingTouch(android.widget.SeekBar s) {
            }

            public void onStopTrackingTouch(android.widget.SeekBar s) {
                try {
                    it.put("ram", 512 + s.getProgress() * 64);
                } catch (java.io.IOException e) {
                    toast(why(e));
                }
            }
        });
        m.addView(bar);
        m.addView(text(getString(R.string.ram_note, good), 13, MUTED, false));

        LinearLayout f = card(c);
        f.addView(text(getString(R.string.fast_mods), 17, CREAM, true));
        f.addView(text(getString(it.modded() ? R.string.fast_mods_note : R.string.fast_mods_no), 13, MUTED, false));
        if (it.modded()) f.addView(button(getString(R.string.install), GOLD, 0xFF2A1500, x -> fastMods(it)));
        return scroll(c);
    }

    private void video(Instance it, String level) {
        if (!closed()) return;
        try {
            if (level == null) Boost.undo(it);
            else {
                int n = Boost.video(it, level);
                toast(n < 0 ? getString(R.string.video_first) : getString(R.string.video_done, n));
            }
        } catch (Exception e) {
            toast(why(e));
        }
        show(BOOST);
    }

    private void fastMods(Instance it) {
        if (!closed()) return;
        work(() -> {
            int n = 0;
            Installer job = new Installer(it.game(), (d, t) -> { });
            Set<String> have = new HashSet<>();
            for (Mods.Mod m : Mods.list(it.game(), "mod")) have.add(m.id().replace("-", "").replace("_", ""));
            for (String[] any : Boost.MODS) for (String slug : any) {
                if (have.contains(slug.replace("-", ""))) break;
                List<String> got = Mods.install(job, it.game(), slug, it.mc(), it.loader(), "mod", DownloadService.trash(this));
                n += got.size();
                if (!got.isEmpty()) break;
            }
            return n;
        }, n -> toast(getString(R.string.mods_done, n)));
    }

    private static final int[] SCALES = {40, 50, 60, 75, 100};

    private int scale() {
        return GameActivity.settings(this).getInt("scale", 60);
    }

    private boolean playable(String id) {
        try {
            org.json.JSONObject v = new org.json.JSONObject(
                    Installer.read(Mojang.jsonFile(DownloadService.root(this), id)));
            return Launch.playable(v) && Jre.exists(Jre.need(v), Machine.cpu(this));
        } catch (Exception e) {
            return false;
        }
    }

    private void play(Instance it) {
        String nick = GameActivity.settings(this).getString("nick", "");
        if (!Launch.goodNick(nick)) {
            toast(getString(R.string.nick_bad));
            return;
        }
        if (DownloadService.active()) {
            toast(getString(R.string.busy));
            return;
        }
        try {
            last(it.home.getName());
        } catch (java.io.IOException ignored) {
        }
        startActivity(new android.content.Intent(this, GameActivity.class).putExtra("instance", it.home.getName())
                .putExtra("nick", nick).putExtra("scale", scale()));
    }

    private File lastGame;

    /** Lembra qual instância abriu, para o registro de erro saber onde procurar. */
    private void last(String folder) throws java.io.IOException {
        Worlds.write(new File(getFilesDir(), "ultima.txt"), folder);
    }

    private String lastName() {
        try {
            Instance it = Instance.open(DownloadService.base(this), Installer.read(new File(getFilesDir(), "ultima.txt")));
            lastGame = it.game();
            return it.version();
        } catch (Exception e) {
            return "?";
        }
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
        StringBuilder s = new StringBuilder("Chaortic Android ").append(BuildConfig.VERSION_NAME).append(" - ").append(lastName()).append(" - saída ").append(code).append('\n')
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
        File java = new File(lastGame, "java-erro.log");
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
    private void create(Mojang.Version v) {
        LinearLayout c = body();
        EditText name = input(v.id(), false);
        row(c, getString(R.string.name), name);
        Spinner loader = spinner(Loaders.NAMES, 0, i -> {
            String now = name.getText().toString();
            for (String l : Loaders.NAMES) if (now.equals(v.id()) || now.equals(v.id() + " " + l)) {
                name.setText(i == 0 ? v.id() : v.id() + " " + Loaders.NAMES[i]);
                break;
            }
        });
        row(c, getString(R.string.loader), loader);
        c.addView(text(getString(R.string.loader_note), 13, MUTED, false));
        new AlertDialog.Builder(this).setTitle(getString(R.string.create_title, v.id())).setView(c)
                .setNegativeButton(R.string.cancel, null).setPositiveButton(R.string.create, (d, w) -> {
                    String n = name.getText().toString().trim();
                    download(new DownloadService.Task(v, Loaders.KINDS[loader.getSelectedItemPosition()], n.isEmpty() ? v.id() : n));
                }).show();
    }

    private void download(DownloadService.Task v) {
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
        DownloadService.Task v = DownloadService.task;
        boolean on = DownloadService.active();
        bar.setVisibility(s == DownloadService.IDLE || v == null ? View.GONE : View.VISIBLE);
        if (v != null) {
            barText.setText(switch (s) {
                case DownloadService.PREPARING -> getString(R.string.preparing, DownloadService.step);
                case DownloadService.RUNNING -> getString(R.string.downloading, DownloadService.step, DownloadService.percent);
                case DownloadService.DONE -> getString(R.string.done, v.title());
                case DownloadService.FAILED -> getString(R.string.failed, v.title(), why(DownloadService.error));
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
}
