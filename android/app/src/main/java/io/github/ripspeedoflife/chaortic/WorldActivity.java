package io.github.ripspeedoflife.chaortic;

import android.app.AlertDialog;
import android.graphics.Color;
import android.os.Bundle;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Spinner;
import android.widget.Switch;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Editar um mundo com o jogo fechado: configurações, regras e jogadores. O original de cada mudança fica guardado. */
public final class WorldActivity extends Ui {
    private static final long[] HOURS = {-1, 1000, 6000, 13000, 18000};
    private static final String[] DIMS = {"minecraft:overworld", "minecraft:the_nether", "minecraft:the_end"};
    private File dir;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        dir = new File(getIntent().getStringExtra("world"));
        show();
    }

    private void show() {
        LinearLayout c = body(), all = column();
        insets(all);
        LinearLayout top = line();
        top.addView(button("←", CARD_H, CREAM, v -> finish()));
        top.getChildAt(0).setContentDescription(getString(R.string.back));
        c.addView(top);
        try {
            if (!Worlds.undos(Worlds.undoDir(dir)).isEmpty()) top.addView(button(getString(R.string.undo_last), CARD_H, CREAM, v -> {
                if (closed()) ask(getString(R.string.undo_ask), R.string.undo, () -> run(() -> Worlds.undo(dir)));
            }), weight());
            fill(c, new World(dir));
        } catch (IOException | RuntimeException e) {
            c.addView(text(getString(R.string.world_bad, why(e)), 16, CREAM, false));
        }
        all.addView(scroll(c), new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(all);
    }

    private interface Job {
        void run() throws IOException;
    }

    private void run(Job j) {
        try {
            j.run();
            toast(getString(R.string.saved));
        } catch (IOException | RuntimeException e) {
            toast(why(e));
        }
        show();
    }

    private static double num(EditText e, double or) {
        try {
            return Double.parseDouble(e.getText().toString().trim().replace(',', '.'));
        } catch (NumberFormatException x) {
            return or;
        }
    }

    private void fill(LinearLayout c, World w) throws IOException {
        List<Job> jobs = new ArrayList<>();                 // cada campo sabe se gravar
        c.addView(text(w.text("name", dir.getName()), 22, CREAM, true));
        String seed = w.text("seed", "");
        c.addView(text((w.version() + (seed.isEmpty() ? "" : "\n" + getString(R.string.seed, seed))).trim(), 14, MUTED, false));

        LinearLayout k = card(c);
        if (w.has("name")) {
            EditText e = input(w.text("name", ""), false);
            row(k, getString(R.string.name), e);
            jobs.add(() -> {
                String s = e.getText().toString().trim();
                if (!s.isEmpty()) w.set("name", s);
            });
        }
        if (w.has("mode")) {
            Spinner s = spinner(getResources().getStringArray(R.array.modes), (int) w.number("mode", 0), null);
            row(k, getString(R.string.mode_new), s);
            jobs.add(() -> w.set("mode", s.getSelectedItemPosition()));
        }
        if (w.has("difficulty")) {
            Spinner s = spinner(getResources().getStringArray(R.array.difficulties), w.difficulty(), null);
            row(k, getString(R.string.difficulty), s);
            jobs.add(() -> w.difficulty(s.getSelectedItemPosition()));
        }
        flag(k, w, jobs, "commands", R.string.commands);
        flag(k, w, jobs, "hardcore", R.string.hardcore);
        flag(k, w, jobs, "locked", R.string.locked);
        if (w.has("raining")) {
            Spinner s = spinner(getResources().getStringArray(R.array.weathers), w.weather(), null);
            row(k, getString(R.string.weather), s);
            jobs.add(() -> w.weather(s.getSelectedItemPosition()));
        }
        if (w.has("day")) {
            Spinner s = spinner(getResources().getStringArray(R.array.hours), 0, null);
            row(k, getString(R.string.hour), s);
            jobs.add(() -> {                                // o dia do mundo não volta: vai para a próxima vez dessa hora
                long now = w.number("day", 0), to = HOURS[s.getSelectedItemPosition()];
                if (to >= 0) w.set("day", now + Math.floorMod(to - now, 24000L));
            });
        }
        int[] at = w.spawn();
        if (at != null) {
            EditText[] e = xyz(k, R.string.spawn, new double[]{at[0], at[1], at[2]});
            jobs.add(() -> w.spawn(new int[]{(int) num(e[0], at[0]), (int) num(e[1], at[1]), (int) num(e[2], at[2])}));
        }
        c.addView(saveButton(w, jobs));

        Map<String, Object> rules = w.rules();
        if (!rules.isEmpty()) {
            c.addView(title(R.string.rules));
            LinearLayout r = card(c);
            for (Map.Entry<String, Object> x : rules.entrySet()) {
                String n = x.getKey(), label = n.replace("minecraft:", "").replace('_', ' ');
                if (x.getValue() instanceof Boolean on) {
                    Switch s = toggle(label, on, null);
                    r.addView(s);
                    jobs.add(() -> w.rule(n, s.isChecked()));
                } else if (x.getValue() instanceof Long old) {
                    EditText e = input("" + old, true);
                    row(r, label, e);
                    jobs.add(() -> w.rule(n, (long) num(e, old)));
                }
            }
            c.addView(saveButton(w, jobs));
        }

        List<Player> players = Player.all(dir);
        c.addView(title(R.string.players));
        if (players.isEmpty()) c.addView(text(getString(R.string.no_players), 15, MUTED, false));
        for (Player p : players) player(c, p);
    }

    private android.view.View saveButton(World w, List<Job> jobs) {
        return button(getString(R.string.save), ACCENT, Color.WHITE, v -> {
            if (closed()) run(() -> {
                for (Job j : jobs) j.run();
                w.save(Worlds.undoDir(dir));
            });
        });
    }

    private void flag(LinearLayout k, World w, List<Job> jobs, String key, int label) throws IOException {
        if (!w.has(key)) return;
        Switch s = toggle(getString(label), w.number(key, 0) != 0, null);
        k.addView(s);
        jobs.add(() -> w.set(key, s.isChecked() ? 1 : 0));
    }

    private EditText[] xyz(LinearLayout k, int label, double[] at) {
        k.addView(text(getString(label), 15, CREAM, false));
        LinearLayout r = line();
        EditText[] e = new EditText[3];
        for (int i = 0; i < 3; i++) {
            double v = Math.round(at[i] * 100) / 100.0;
            r.addView(e[i] = input(v == Math.rint(v) ? "" + (long) v : "" + v, true), weight());
            e[i].setContentDescription(getString(label) + " " + "XYZ".charAt(i));
        }
        k.addView(r);
        return e;
    }

    // ---------- jogadores ----------
    private void player(LinearLayout c, Player p) {
        LinearLayout k = card(c);
        k.addView(text(p.uuid.isEmpty() ? getString(R.string.solo) : p.uuid, 16, CREAM, true));
        List<Job> jobs = new ArrayList<>();
        Map<String, Object[]> f = new LinkedHashMap<>();
        f.put("Health", new Object[]{R.string.health, Nbt.FLOAT, 20.0, 1024.0});
        f.put("foodLevel", new Object[]{R.string.food, Nbt.INT, 20.0, 20.0});
        f.put("XpLevel", new Object[]{R.string.level, Nbt.INT, 0.0, 1e6});
        for (Map.Entry<String, Object[]> x : f.entrySet()) {
            Object[] d = x.getValue();
            double old = p.number(x.getKey(), (Double) d[2]);
            EditText e = input(old == Math.rint(old) ? "" + (long) old : "" + (float) old, true);
            row(k, getString((Integer) d[0]), e);
            jobs.add(() -> {
                double v = Math.max(0, Math.min((Double) d[3], num(e, old)));
                if (Math.abs(v - old) > 1e-3) p.number(x.getKey(), (Byte) d[1], v);
            });
        }
        int mode = (int) p.number("playerGameType", 0);
        Spinner m = spinner(getResources().getStringArray(R.array.modes), mode, null);
        row(k, getString(R.string.mode), m);
        jobs.add(() -> {
            if (m.getSelectedItemPosition() != mode) p.number("playerGameType", Nbt.INT, m.getSelectedItemPosition());
        });
        double[] at = p.pos();
        EditText[] e = xyz(k, R.string.position, at);
        String[] before = {e[0].getText().toString(), e[1].getText().toString(), e[2].getText().toString()};
        jobs.add(() -> {
            double[] to = at.clone();
            for (int i = 0; i < 3; i++) if (!e[i].getText().toString().equals(before[i])) to[i] = num(e[i], at[i]);
            if (!java.util.Arrays.equals(to, at)) p.pos(to);
        });
        int dim = java.util.Arrays.asList(DIMS).indexOf(p.dimension());
        if (dim >= 0) {
            Spinner s = spinner(getResources().getStringArray(R.array.dimensions), dim, null);
            row(k, getString(R.string.dimension), s);
            jobs.add(() -> {
                if (s.getSelectedItemPosition() != dim) p.dimension(DIMS[s.getSelectedItemPosition()]);
            });
        }
        k.addView(button(getString(R.string.save), ACCENT, Color.WHITE, v -> {
            if (closed()) run(() -> {
                for (Job j : jobs) j.run();
                p.save(Worlds.undoDir(dir));
            });
        }));
        LinearLayout r = line();
        r.addView(button(getString(R.string.inventory), CARD_H, CREAM, v -> items(p, false)), weight());
        r.addView(button(getString(R.string.ender), CARD_H, CREAM, v -> items(p, true)), weight());
        k.addView(r);
    }

    private String slot(int n) {
        for (Map.Entry<String, Integer> a : Player.ARMOR.entrySet())
            if (a.getValue() == n) return getResources().getStringArray(R.array.armor)[new ArrayList<>(Player.ARMOR.keySet()).indexOf(a.getKey())];
        return "" + n;
    }

    private void items(Player p, boolean ender) {
        List<Player.Item> l = p.items(ender);
        String[] n = new String[l.size() + 1];
        n[0] = getString(R.string.add_item);
        for (int i = 0; i < l.size(); i++)
            n[i + 1] = slot(l.get(i).slot()) + ":  " + l.get(i).id().replace("minecraft:", "") + "  ×" + l.get(i).count();
        choose(getString(ender ? R.string.ender : R.string.inventory), n, i -> {
            if (i > 0) item(p, ender, l.get(i - 1));
            else if (!p.namedItems()) toast(getString(R.string.old_items));
            else {
                int free = 0;
                while (has(l, free)) free++;
                if (free > (ender ? 26 : 35)) toast(getString(R.string.full));
                else item(p, ender, new Player.Item(free, "", 1));
            }
        });
    }

    private static boolean has(List<Player.Item> l, int slot) {
        for (Player.Item i : l) if (i.slot() == slot) return true;
        return false;
    }

    private void item(Player p, boolean ender, Player.Item now) {
        LinearLayout c = body();
        EditText id = input(now.id().replace("minecraft:", ""), false), count = input("" + now.count(), true);
        id.setHint("diamond");
        id.setEnabled(p.namedItems());
        row(c, getString(R.string.item), id);
        row(c, getString(R.string.count), count);
        AlertDialog.Builder d = new AlertDialog.Builder(this).setTitle(getString(R.string.slot, slot(now.slot()))).setView(c)
                .setNegativeButton(R.string.cancel, null).setPositiveButton(R.string.save, (x, w) -> {
                    String s = id.getText().toString().trim().toLowerCase(java.util.Locale.ROOT).replace(' ', '_');
                    if (id.isEnabled() && !s.matches("([a-z0-9_.-]+:)?[a-z0-9_./-]+")) toast(getString(R.string.bad_item));
                    else put(p, ender, now, s.equals(now.id().replace("minecraft:", "")) ? now.id() : s, (int) num(count, now.count()));
                });
        if (!now.id().isEmpty()) d.setNeutralButton(R.string.remove, (x, w) -> put(p, ender, now, "", 0));
        d.show();
    }

    private void put(Player p, boolean ender, Player.Item now, String id, int count) {
        if (closed()) run(() -> {
            p.item(ender, now.slot(), id, count);
            p.save(Worlds.undoDir(dir));
        });
    }
}
