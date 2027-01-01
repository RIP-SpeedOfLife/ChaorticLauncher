package io.github.ripspeedoflife.chaortic;

import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.util.LruCache;
import android.view.Gravity;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** A loja do Modrinth: mods, texturas, shaders e data packs, sempre para a instância escolhida. */
final class Store {
    private static final String[] CATS = {"", "optimization", "utility", "game-mechanics", "worldgen", "adventure", "decoration",
            "technology", "magic", "storage", "mobs", "equipment", "food", "transportation", "social", "library", "cursed"};
    private static final String[] SORTS = {"downloads", "relevance", "follows", "updated", "newest"};
    private static final int[] NAMES = {R.string.mods, R.string.packs, R.string.shaders, R.string.datapacks};
    private static final ExecutorService ICONS = Executors.newFixedThreadPool(4);
    private static final LruCache<String, Bitmap> SEEN = new LruCache<>(8 << 20) {
        @Override
        protected int sizeOf(String k, Bitmap b) {
            return b.getByteCount();
        }
    };

    private final Ui ui;
    private final Handler main = new Handler(Looper.getMainLooper());
    private Instance it;
    private String type = "mod", query = "";
    private int cat, sort, offset, asked;
    private final List<Mods.Hit> hits = new ArrayList<>();
    private LinearLayout results, row;
    private TextView info;
    private Button more;

    Store(Ui ui) {
        this.ui = ui;
    }

    void use(Instance i) {
        boolean other = it == null || !it.home.equals(i.home) || !it.version().equals(i.version());
        it = i;
        if (other) hits.clear();
    }

    void type(String t) {
        if (!t.equals(type)) {
            type = t;
            cat = 0;
            hits.clear();
        }
    }

    /** Monta a loja dentro de {@code c} e mostra o que já tinha achado, ou busca. */
    void draw(LinearLayout c) {
        LinearLayout kinds = ui.line();
        List<Button> bs = new ArrayList<>();
        for (int i = 0; i < NAMES.length; i++) {
            String t = Mods.TYPES[i];
            Button b = ui.button(ui.getString(NAMES[i]), Ui.CARD, Ui.CREAM, null);
            b.setOnClickListener(v -> {
                type = t;
                cat = 0;
                paint(bs);
                hits.clear();
                filters(c);
                search(false);
            });
            bs.add(b);
            b.setPadding(ui.dp(4), 0, ui.dp(4), 0);
            kinds.addView(b, ui.weight());
        }
        paint(bs);
        c.addView(kinds);

        EditText q = ui.input(query, false);
        q.setHint(R.string.search_modrinth);
        q.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        Runnable go = () -> {
            query = q.getText().toString().trim();
            sort = query.isEmpty() ? 0 : 1;
            ui.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(q.getWindowToken(), 0);
            filters(c);
            search(false);
        };
        q.setOnEditorActionListener((v, a, e) -> {
            go.run();
            return true;
        });
        LinearLayout s = ui.line();
        s.addView(q, ui.weight());
        s.addView(ui.button(ui.getString(R.string.find), Ui.ACCENT, Color.WHITE, v -> go.run()));
        c.addView(s);
        row = null;
        filters(c);

        info = ui.text("", 14, Ui.MUTED, false);
        info.setPadding(0, ui.dp(6), 0, 0);
        c.addView(info);
        results = ui.column();
        c.addView(results);
        more = ui.button(ui.getString(R.string.more_results), Ui.CARD_H, Ui.CREAM, v -> search(true));
        more.setVisibility(android.view.View.GONE);
        c.addView(more);
        if (hits.isEmpty()) search(false);
        else show(offset % Mods.PAGE == 0);
    }

    private void paint(List<Button> bs) {
        for (int i = 0; i < bs.size(); i++) {
            boolean on = Mods.TYPES[i].equals(type);
            ui.paint(bs.get(i), on ? Ui.GOLD : Ui.CARD, on ? 0xFF2A1500 : Ui.CREAM);
        }
    }

    /** As categorias só valem para mods e data packs; a ordem, para tudo. */
    private void filters(LinearLayout c) {
        LinearLayout r = ui.line();
        if (type.equals("mod") || type.equals("datapack"))
            r.addView(ui.spinner(ui.getResources().getStringArray(R.array.categories), cat, i -> {
                cat = i;
                search(false);
            }), ui.weight());
        r.addView(ui.spinner(ui.getResources().getStringArray(R.array.sorts), sort, i -> {
            sort = i;
            search(false);
        }), ui.weight());
        if (row == null) c.addView(r);
        else {
            int at = c.indexOfChild(row);
            c.removeViewAt(at);
            c.addView(r, at);
        }
        row = r;
    }

    private void search(boolean next) {
        int me = ++asked, from = next ? offset : 0;
        more.setVisibility(android.view.View.GONE);
        if (!next) {
            hits.clear();
            results.removeAllViews();
        }
        if (type.equals("mod") && !it.modded()) {
            info.setText("");
            plain();
            return;
        }
        info.setText(R.string.loading);
        Instance i = it;
        String t = type, q = query, k = CATS[cat], o = SORTS[sort];
        new Thread(() -> {
            List<Mods.Hit> got = null;
            try {
                got = Mods.search(q, i.mc(), i.loader(), t, k, o, from);
            } catch (Exception ignored) {
            }
            List<Mods.Hit> r = got;
            main.post(() -> {
                if (me != asked || ui.isDestroyed()) return;        // já começou outra busca
                if (r == null) {
                    info.setText(R.string.store_offline);
                    more.setVisibility(android.view.View.VISIBLE);
                    more.setText(R.string.retry);
                    more.setOnClickListener(v -> search(next));
                    return;
                }
                offset = from + r.size();
                for (Mods.Hit h : r) if (hits.stream().noneMatch(x -> x.id().equals(h.id()))) hits.add(h);
                show(r.size() == Mods.PAGE);
            });
        }, "loja").start();
    }

    /** Instância sem carregador de mods: dá para pôr um aqui mesmo, sem perder os mundos. */
    private void plain() {
        LinearLayout k = ui.card(results);
        k.addView(ui.text(ui.getString(R.string.no_mods_here), 17, Ui.CREAM, true));
        boolean shared = !it.info.optString("dir").isEmpty();
        k.addView(ui.text(ui.getString(shared ? R.string.no_mods_shared : R.string.no_mods_note), 14, Ui.MUTED, false));
        if (shared) return;
        k.addView(ui.button(ui.getString(R.string.enable_mods), Ui.GOLD, 0xFF2A1500, v -> {
            String[] n = java.util.Arrays.copyOfRange(Loaders.NAMES, 1, Loaders.NAMES.length);
            ui.choose(ui.getString(R.string.loader), n, i -> enable(Loaders.KINDS[i + 1]));
        }));
    }

    private void enable(String loader) {
        if (!ui.closed()) return;
        if (DownloadService.active()) {
            ui.toast(ui.getString(R.string.busy));
            return;
        }
        DownloadService.start(ui, new DownloadService.Task(new Mojang.Version(it.mc(), "release", "", "", ""), loader,
                it.name(), it.home.getName()));
        ui.startActivity(new Intent(ui, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .putExtra("home", true));
    }

    private void show(boolean again) {
        results.removeAllViews();
        info.setText(hits.isEmpty() ? ui.getString(R.string.nothing)
                : ui.getString(R.string.store_for, it.name(), it.mc() + (type.equals("mod") ? " " + Loaders.name(it.loader()) : "")));
        more.setText(R.string.more_results);
        more.setOnClickListener(v -> search(true));
        more.setVisibility(again ? android.view.View.VISIBLE : android.view.View.GONE);
        int cols = Math.max(1, Math.min(3, ui.getResources().getConfiguration().screenWidthDp / 340));
        Set<String> have = type.equals("datapack") ? new HashSet<>() : Mods.have(it.game(), type);
        LinearLayout line = null;
        for (int i = 0; i < hits.size(); i++) {
            if (i % cols == 0) {
                line = ui.line();
                line.setGravity(Gravity.TOP);
                results.addView(line);
            }
            LinearLayout cell = ui.column();
            line.addView(cell, ui.weight());
            card(ui.card(cell), hits.get(i), have.contains(hits.get(i).id()));
        }
        for (int i = hits.size(); line != null && i % cols != 0; i++) line.addView(new android.view.View(ui), ui.weight());
    }

    private void card(LinearLayout k, Mods.Hit h, boolean has) {
        LinearLayout top = ui.line();
        ImageView icon = new ImageView(ui);
        icon.setBackground(ui.shape(Ui.CARD_H));
        icon.setClipToOutline(true);
        top.addView(icon, new LinearLayout.LayoutParams(ui.dp(52), ui.dp(52)));
        LinearLayout t = ui.column();
        t.setPadding(ui.dp(12), 0, 0, 0);
        t.addView(ui.text(h.title(), 17, Ui.CREAM, true));
        t.addView(ui.text(h.author() + "  ·  ⬇ " + count(h.downloads()), 12, Ui.MUTED, false));
        top.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        k.addView(top);
        TextView d = ui.text(h.text(), 13, Ui.CREAM, false);
        d.setMaxLines(3);
        d.setEllipsize(android.text.TextUtils.TruncateAt.END);
        d.setPadding(0, ui.dp(6), 0, ui.dp(4));
        k.addView(d);
        Button b = ui.button("", Ui.GOLD, 0, null);
        b.setOnClickListener(v -> install(h, b));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        k.addView(b, p);
        mark(b, has);
        icon(h.icon(), icon);
    }

    private void mark(Button b, boolean has) {
        b.setText(has ? R.string.installed_again : R.string.install);
        ui.paint(b, has ? Ui.CARD_H : Ui.GOLD, has ? Ui.CREAM : 0xFF2A1500);
    }

    static String count(long n) {
        return n >= 1000000 ? String.format(Locale.getDefault(), "%.1f M", n / 1e6) : n >= 1000 ? n / 1000 + " k" : "" + n;
    }

    private void icon(String url, ImageView v) {
        if (!url.startsWith("https://cdn.modrinth.com/")) return;
        Bitmap b = SEEN.get(url);
        if (b != null) {
            v.setImageBitmap(b);
            return;
        }
        int side = ui.dp(52);
        ICONS.execute(() -> {
            if (!v.isAttachedToWindow() && SEEN.get(url) == null && ui.isDestroyed()) return;
            try (InputStream in = Installer.open(url).getInputStream()) {
                ByteArrayOutputStream o = new ByteArrayOutputStream();
                byte[] buf = new byte[16384];
                for (int r; (r = in.read(buf)) > 0 && o.size() < 4 << 20; ) o.write(buf, 0, r);
                byte[] all = o.toByteArray();
                BitmapFactory.Options x = new BitmapFactory.Options();
                x.inJustDecodeBounds = true;
                BitmapFactory.decodeByteArray(all, 0, all.length, x);
                x.inSampleSize = Math.max(1, Math.min(x.outWidth, x.outHeight) / side);
                x.inJustDecodeBounds = false;
                Bitmap got = BitmapFactory.decodeByteArray(all, 0, all.length, x);
                if (got == null) return;
                SEEN.put(url, got);
                main.post(() -> v.setImageBitmap(got));
            } catch (Exception ignored) {                   // sem ícone: fica o quadrado
            }
        });
    }

    private void install(Mods.Hit h, Button b) {
        if (!ui.closed()) return;
        if (!type.equals("datapack")) {
            install(h, b, it.game());
            return;
        }
        List<File> w = Worlds.list(it.game());
        if (w.isEmpty()) {
            ui.toast(ui.getString(R.string.datapack_world));
            return;
        }
        ui.choose(ui.getString(R.string.which_world), w.stream().map(File::getName).toArray(String[]::new), i -> install(h, b, w.get(i)));
    }

    private void install(Mods.Hit h, Button b, File into) {
        Instance i = it;
        String t = type;
        ui.work(() -> Mods.install(new Installer(into, (d, x) -> { }), into, h.id(), i.mc(), i.loader(), t, DownloadService.trash(ui)), l -> {
            if (!l.isEmpty()) {
                mark(b, true);
                ui.toast(ui.getString(R.string.installed_list, String.join(", ", l)));
            } else new AlertDialog.Builder(ui).setMessage(ui.getString(R.string.no_version, h.title())).setPositiveButton("OK", null).show();
        });
    }
}
