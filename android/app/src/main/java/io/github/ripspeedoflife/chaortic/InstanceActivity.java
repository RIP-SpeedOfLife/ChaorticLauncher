package io.github.ripspeedoflife.chaortic;

import android.app.AlertDialog;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.view.Gravity;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.Switch;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.DateFormat;
import java.util.Date;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

/** Os mods e os mundos de uma instância. */
public final class InstanceActivity extends Ui {
    static final int MODS = 0, WORLDS = 1;
    private static final int PICK_MOD = 1, PICK_WORLD = 2, SAVE_WORLD = 3;

    private Instance it;
    private int tab;
    private String type = "mod", query = "", saving;
    private List<Mods.Hit> hits;
    private FrameLayout page;
    private final Button[] tabs = new Button[2];

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        try {
            it = Instance.open(DownloadService.base(this), getIntent().getStringExtra("instance"));
        } catch (IOException e) {
            finish();
            return;
        }
        tab = b != null ? b.getInt("tab") : getIntent().getIntExtra("tab", MODS);
        saving = b == null ? null : b.getString("saving");
        if (!it.modded()) type = "resourcepack";
        LinearLayout all = column(), nav = line();
        nav.setPadding(dp(8), dp(6), dp(8), 0);
        nav.addView(button("←", CARD_H, CREAM, v -> finish()));
        nav.getChildAt(0).setContentDescription(getString(R.string.back));
        int[] names = {it.modded() ? R.string.mods : R.string.packs, R.string.worlds};
        for (int i = 0; i < 2; i++) {
            int n = i;
            tabs[i] = button(getString(names[i]), CARD, CREAM, v -> show(n));
            nav.addView(tabs[i], weight());
        }
        all.addView(nav);
        page = new FrameLayout(this);
        all.addView(page, new LinearLayout.LayoutParams(-1, 0, 1));
        insets(all);
        setContentView(all);
    }

    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putInt("tab", tab);
        b.putString("saving", saving);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (it != null) show(tab);
    }

    private void show(int n) {
        tab = n;
        for (int i = 0; i < 2; i++) paint(tabs[i], i == n ? ACCENT : CARD, i == n ? Color.WHITE : CREAM);
        page.removeAllViews();
        page.addView(scroll(n == MODS ? mods() : worlds()));
    }

    private LinearLayout head() {
        LinearLayout c = body();
        c.addView(text(it.name(), 22, CREAM, true));
        c.addView(text(it.mc() + (it.modded() ? "  ·  " + Loaders.name(it.loader()) : ""), 14, MUTED, false));
        return c;
    }

    // ---------- mods ----------
    private LinearLayout mods() {
        LinearLayout c = head();
        if (it.modded()) {
            LinearLayout r = line();
            int[] names = {R.string.mods, R.string.packs, R.string.shaders};
            for (int i = 0; i < 3; i++) {
                String t = Mods.TYPES[i];
                r.addView(button(getString(names[i]), t.equals(type) ? GOLD : CARD, t.equals(type) ? 0xFF2A1500 : CREAM, v -> {
                    type = t;
                    hits = null;
                    show(MODS);
                }), weight());
            }
            c.addView(r);
        }
        EditText q = input(query, false);
        q.setHint(R.string.search_modrinth);
        q.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        q.setOnEditorActionListener((v, a, e) -> {
            find(q.getText().toString().trim());
            return true;
        });
        LinearLayout s = line();
        s.setGravity(Gravity.CENTER_VERTICAL);
        s.addView(q, weight());
        s.addView(button(getString(R.string.find), ACCENT, Color.WHITE, v -> find(q.getText().toString().trim())));
        c.addView(s);
        c.addView(button(getString(R.string.from_phone), CARD_H, CREAM, v -> pick(PICK_MOD)));
        if (hits != null) {
            c.addView(title(R.string.found));
            c.addView(button(getString(R.string.close_search), CARD_H, CREAM, v -> {
                hits = null;
                query = "";
                show(MODS);
            }));
            if (hits.isEmpty()) c.addView(text(getString(R.string.nothing), 15, MUTED, false));
            Set<String> have = Mods.have(it.game(), type);
            for (Mods.Hit h : hits) {
                LinearLayout k = card(c);
                k.addView(text(h.title(), 17, CREAM, true));
                k.addView(text(h.text(), 13, MUTED, false));
                boolean has = have.contains(h.id());
                k.addView(button(getString(has ? R.string.update : R.string.install), has ? CARD_H : GOLD, has ? CREAM : 0xFF2A1500, v -> install(h)));
            }
            return c;
        }
        List<Mods.Mod> all = Mods.list(it.game(), type);
        c.addView(title(R.string.here));
        if (all.isEmpty()) c.addView(text(getString(R.string.nothing_here), 15, MUTED, false));
        for (Mods.Mod m : all) {
            LinearLayout k = card(c);
            if (type.equals("mod")) {
                Switch on = toggle(m.name(), m.on(), null);
                on.setTextSize(17);
                on.setOnCheckedChangeListener((v, now) -> turn(all, m, now));
                k.addView(on);
            } else k.addView(text(m.name(), 17, CREAM, true));
            LinearLayout r = line();
            r.setGravity(Gravity.CENTER_VERTICAL);
            r.addView(text(m.version().isEmpty() ? m.file().getName() : m.version(), 13, MUTED, false), weight());
            r.addView(button(getString(R.string.remove), CARD_H, CREAM, v -> remove(all, m)));
            k.addView(r);
        }
        return c;
    }

    private void find(String s) {
        query = s;
        work(() -> Mods.search(s, it.mc(), it.loader(), type, 0), r -> {
            hits = r;
            show(MODS);
        });
    }

    private void install(Mods.Hit h) {
        if (!closed()) return;
        work(() -> Mods.install(new Installer(it.game(), (d, t) -> { }), it.game(), h.id(), it.mc(), it.loader(), type,
                DownloadService.trash(this)), l -> {
            toast(l.isEmpty() ? getString(R.string.no_version, h.title()) : getString(R.string.installed_list, String.join(", ", l)));
            show(MODS);
        });
    }

    private String names(List<Mods.Mod> l) {
        return l.stream().map(Mods.Mod::name).collect(Collectors.joining(", "));
    }

    /** Desligar algo que outro mod usa é permitido: só avisa antes. */
    private void turn(List<Mods.Mod> all, Mods.Mod m, boolean on) {
        Runnable go = () -> {
            try {
                Mods.set(m, on);
            } catch (IOException e) {
                toast(why(e));
            }
            show(MODS);
        };
        List<Mods.Mod> need = on ? List.of() : Mods.neededBy(all, m);
        if (!closed()) show(MODS);
        else if (need.isEmpty()) go.run();
        else new AlertDialog.Builder(this).setMessage(getString(R.string.needed_by, names(need), m.name()))
                    .setNegativeButton(R.string.cancel, (d, w) -> show(MODS)).setOnCancelListener(d -> show(MODS))
                    .setPositiveButton(R.string.turn_off, (d, w) -> go.run()).show();
    }

    private void remove(List<Mods.Mod> all, Mods.Mod m) {
        if (!closed()) return;
        List<Mods.Mod> need = Mods.neededBy(all, m);
        ask(need.isEmpty() ? getString(R.string.remove_ask, m.name()) : getString(R.string.needed_by, names(need), m.name()), R.string.remove, () -> {
            try {
                Mods.remove(m, DownloadService.trash(this));
            } catch (IOException e) {
                toast(why(e));
            }
            show(MODS);
        });
    }

    // ---------- mundos ----------
    private LinearLayout worlds() {
        LinearLayout c = head();
        LinearLayout r = line();
        r.addView(button(getString(R.string.import_zip), CARD_H, CREAM, v -> pick(PICK_WORLD)), weight());
        r.addView(button(getString(R.string.trash), CARD_H, CREAM, v -> bin()), weight());
        c.addView(r);
        List<File> all = Worlds.list(it.game());
        if (all.isEmpty()) c.addView(text(getString(R.string.no_worlds), 15, MUTED, false));
        for (File w : all) {
            LinearLayout k = card(c);
            String name = w.getName(), info = "";
            try {
                World x = new World(w);
                name = x.text("name", name);
                if (!x.version().isEmpty()) info = x.version() + "  ·  ";
            } catch (IOException | RuntimeException ignored) {     // estragado: ainda dá para guardar ou copiar
            }
            k.addView(text(name, 18, CREAM, true));
            k.addView(text(info + DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT)
                    .format(new Date(new File(w, "level.dat").lastModified())), 13, MUTED, false));
            LinearLayout b = line();
            b.addView(button(getString(R.string.edit), GOLD, 0xFF2A1500, v -> {
                if (closed()) startActivity(new Intent(this, WorldActivity.class).putExtra("world", w.getPath()));
            }), weight());
            String title = name;
            b.addView(button(getString(R.string.more), CARD_H, CREAM, v -> more(w, title)), weight());
            k.addView(b);
        }
        return c;
    }

    private void more(File w, String title) {
        choose(title, new String[]{getString(R.string.copy_to), getString(R.string.export_zip), getString(R.string.to_trash)}, i -> {
            if (!closed()) return;
            if (i == 0) copyTo(w);
            else if (i == 1) {
                saving = w.getName();
                Intent n = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/zip").putExtra(Intent.EXTRA_TITLE, w.getName() + ".zip");
                start(n, SAVE_WORLD);
            } else ask(getString(R.string.trash_ask, title), R.string.to_trash, () -> {
                try {
                    Worlds.trash(w, bin(this));
                } catch (IOException e) {
                    toast(why(e));
                }
                show(WORLDS);
            });
        });
    }

    private static File bin(InstanceActivity a) {
        return new File(DownloadService.trash(a), "mundos");
    }

    private void bin() {
        List<File> l = Worlds.trashed(bin(this));
        if (l.isEmpty()) {
            toast(getString(R.string.trash_empty));
            return;
        }
        String[] n = new String[l.size()];
        for (int i = 0; i < n.length; i++) n[i] = Worlds.trashName(l.get(i));
        choose(getString(R.string.trash_which), n, i -> choose(n[i], new String[]{getString(R.string.restore), getString(R.string.erase)}, what -> {
            if (what == 0) try {
                Worlds.restore(l.get(i), it.game());
                show(WORLDS);
            } catch (IOException e) {
                toast(why(e));
            }
            else ask(getString(R.string.erase_ask, n[i]), R.string.erase, () -> work(() -> {
                Jre.wipe(l.get(i));
                return null;
            }, x -> toast(getString(R.string.erased))));
        }));
    }

    private void copyTo(File w) {
        List<Instance> all = Instance.list(DownloadService.base(this));
        String[] n = new String[all.size()];
        for (int i = 0; i < n.length; i++) n[i] = all.get(i).name() + "  (" + all.get(i).mc() + ")";
        choose(getString(R.string.copy_where), n, i -> work(() -> Worlds.copyWorld(w, all.get(i).game(), w.getName()), f -> {
            toast(getString(R.string.copied_world, all.get(i).name()));
            show(WORLDS);
        }));
    }

    // ---------- arquivos do aparelho ----------
    private void pick(int what) {
        if (closed()) start(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), what);
    }

    private void start(Intent i, int what) {
        try {
            startActivityForResult(i, what);
        } catch (android.content.ActivityNotFoundException e) {
            toast(getString(R.string.no_picker));
        }
    }

    private String fileName(Uri u) {
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && c.getString(0) != null) return c.getString(0).replaceAll("[/\\\\:]", "_");
        }
        return "arquivo";
    }

    @Override
    protected void onActivityResult(int what, int ok, Intent data) {
        super.onActivityResult(what, ok, data);
        Uri u = data == null ? null : data.getData();
        if (ok != RESULT_OK || u == null || it == null) return;
        if (what == PICK_WORLD) work(() -> {
            try (InputStream in = getContentResolver().openInputStream(u)) {
                return Worlds.unzip(in, it.game(), fileName(u).replaceFirst("(?i)\\.zip$", ""));
            }
        }, f -> show(WORLDS));
        else if (what == SAVE_WORLD && saving != null) {
            File w = new File(it.game(), "saves/" + saving);
            work(() -> {
                try (OutputStream o = getContentResolver().openOutputStream(u, "w")) {
                    Worlds.zip(w, o);
                }
                return null;
            }, x -> toast(getString(R.string.exported)));
        } else if (what == PICK_MOD) work(() -> {
            String n = fileName(u);
            if (!n.toLowerCase(java.util.Locale.ROOT).endsWith(type.equals("mod") ? ".jar" : ".zip"))
                throw new IOException(getString(type.equals("mod") ? R.string.need_jar : R.string.need_zip));
            File dir = Mods.dir(it.game(), type);
            Worlds.mkdirs(dir);
            File to = new File(dir, n);
            if (to.exists()) throw new IOException(getString(R.string.already, n));
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(to)) {
                Worlds.pour(in, o);
            }
            return null;
        }, x -> show(MODS));
    }
}
