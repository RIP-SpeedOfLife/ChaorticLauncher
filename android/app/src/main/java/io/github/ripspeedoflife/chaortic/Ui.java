package io.github.ripspeedoflife.chaortic;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.util.List;
import java.util.concurrent.Callable;
import java.util.function.Consumer;

/** As peças de tela que todas as páginas usam. */
abstract class Ui extends Activity {
    static final int ACCENT = 0xFFC8141E, GOLD = 0xFFF5BE14, CARD = 0xFF2A0F08, CARD_H = 0xFF4A2015,
            CREAM = 0xFFFFF4C8, MUTED = 0xFFC9B7AC;

    /** Deixa livre o espaço da barra do sistema, do recorte da câmera e do teclado. */
    void insets(View all) {
        all.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = in.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(i.left, i.top, i.right, i.bottom);
            } else v.setPadding(in.getSystemWindowInsetLeft(), in.getSystemWindowInsetTop(),
                    in.getSystemWindowInsetRight(), in.getSystemWindowInsetBottom());
            return in;
        });
    }

    boolean gameAlive() {
        List<ActivityManager.RunningAppProcessInfo> l = getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (l != null) for (ActivityManager.RunningAppProcessInfo p : l) if (p.processName.endsWith(":game")) return true;
        return false;
    }

    /** Mundos e mods não podem mudar com o jogo aberto. */
    boolean closed() {
        if (gameAlive()) toast(getString(R.string.close_game));
        return !gameAlive();
    }

    /** Faz fora da thread da tela, com um aviso de espera, e depois mostra o resultado. */
    <T> void work(Callable<T> what, Consumer<T> then) {
        AlertDialog wait = new AlertDialog.Builder(this).setMessage(R.string.wait).setCancelable(false).show();
        new Thread(() -> {
            T r = null;
            Throwable bad = null;
            try {
                r = what.call();
            } catch (Throwable e) {
                bad = e;
            }
            T got = r;
            Throwable e = bad;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                wait.dismiss();
                if (e != null) toast(why(e));
                else then.accept(got);
            });
        }, "work").start();
    }

    String why(Throwable e) {
        if (e instanceof Installer.NoSpace n) return getString(R.string.no_space, n.mb);
        if (e instanceof Loaders.Missing) return getString(R.string.no_loader, e.getMessage());
        if (e instanceof java.net.SocketException || e instanceof java.net.UnknownHostException
                || e instanceof java.net.SocketTimeoutException || e instanceof javax.net.ssl.SSLException)
            return getString(R.string.net_error);
        return String.valueOf(e.getMessage() == null ? e : e.getMessage());
    }

    void ask(String message, int yes, Runnable then) {
        new AlertDialog.Builder(this).setMessage(message).setNegativeButton(R.string.cancel, null)
                .setPositiveButton(yes, (d, w) -> then.run()).show();
    }

    void askText(int title, String now, Consumer<String> then) {
        EditText e = input(now, false);
        LinearLayout box = body();
        box.addView(e);
        new AlertDialog.Builder(this).setTitle(title).setView(box).setNegativeButton(R.string.cancel, null)
                .setPositiveButton("OK", (d, w) -> {
                    String s = e.getText().toString().trim();
                    if (!s.isEmpty()) then.accept(s);
                }).show();
    }

    void choose(CharSequence title, String[] items, Consumer<Integer> then) {
        new AlertDialog.Builder(this).setTitle(title).setItems(items, (d, i) -> then.accept(i)).show();
    }

    EditText input(String now, boolean number) {
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setTextColor(CREAM);
        e.setHintTextColor(MUTED);
        e.setMinHeight(dp(48));
        e.setInputType(number ? InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_SIGNED | InputType.TYPE_NUMBER_FLAG_DECIMAL
                : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        e.setText(now);
        return e;
    }

    Switch toggle(String label, boolean on, Consumer<Boolean> then) {
        Switch s = new Switch(this);
        s.setText(label);
        s.setTextColor(CREAM);
        s.setTextSize(15);
        s.setMinHeight(dp(48));
        s.setChecked(on);
        if (then != null) s.setOnCheckedChangeListener((v, now) -> then.accept(now));
        return s;
    }

    /** Uma lista que abre ao tocar. Só avisa quando a pessoa troca. */
    Spinner spinner(String[] names, int sel, Consumer<Integer> then) {
        Spinner sp = new Spinner(this);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, names);
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        sp.setMinimumHeight(dp(48));
        sp.setSelection(Math.max(0, sel), false);
        int[] last = {Math.max(0, sel)};
        sp.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> a, View v, int i, long l) {
                if (i == last[0]) return;
                last[0] = i;
                if (then != null) then.accept(i);
            }

            public void onNothingSelected(AdapterView<?> a) {
            }
        });
        return sp;
    }

    /** Nome à esquerda, controle à direita. */
    void row(LinearLayout into, String label, View control) {
        LinearLayout r = line();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.addView(text(label, 15, CREAM, false), weight());
        LinearLayout.LayoutParams p = control instanceof EditText ? weight() : new LinearLayout.LayoutParams(-2, -2);
        r.addView(control, p);
        into.addView(r);
    }

    int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    LinearLayout line() {
        LinearLayout l = new LinearLayout(this);
        l.setBaselineAligned(false);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    LinearLayout body() {
        LinearLayout l = column();
        l.setPadding(dp(16), dp(16), dp(16), dp(8));
        return l;
    }

    View scroll(View v) {
        ScrollView s = new ScrollView(this);
        s.addView(v);
        return s;
    }

    LinearLayout.LayoutParams weight() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
        p.setMargins(dp(4), dp(4), dp(4), dp(4));
        return p;
    }

    LinearLayout card(LinearLayout into) {
        LinearLayout k = column();
        k.setPadding(dp(16), dp(14), dp(16), dp(14));
        k.setBackground(shape(CARD));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.setMargins(0, dp(10), 0, dp(4));
        into.addView(k, p);
        return k;
    }

    TextView title(int id) {
        TextView t = text(getString(id), 20, GOLD, true);
        t.setPadding(0, dp(18), 0, dp(4));
        return t;
    }

    TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    Button button(String s, int color, int fg, View.OnClickListener click) {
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
        b.setMinimumWidth(dp(48));
        b.setMaxLines(1);
        if (Build.VERSION.SDK_INT >= 26)                // nome comprido em tela estreita: a letra diminui
            b.setAutoSizeTextTypeUniformWithConfiguration(10, 15, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        else b.setEllipsize(android.text.TextUtils.TruncateAt.END);
        if (click != null) b.setOnClickListener(click);
        return b;
    }

    void paint(Button b, int color, int fg) {
        b.setTextColor(fg);
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x40FFFFFF), shape(color), null));
    }

    GradientDrawable shape(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(12));
        return g;
    }

    void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }
}
