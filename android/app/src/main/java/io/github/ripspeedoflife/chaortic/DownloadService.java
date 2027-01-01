package io.github.ripspeedoflife.chaortic;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import java.io.File;

/** Continua baixando com a tela apagada ou em outro app. Um download por vez. */
public final class DownloadService extends Service {
    static final int IDLE = 0, PREPARING = 1, RUNNING = 2, DONE = 3, FAILED = 4, CANCELED = 5;
    static volatile int state = IDLE;
    static volatile int percent;
    static volatile Task task;
    static volatile String step = "";               // o que está sendo baixado agora
    static volatile Throwable error;
    static Runnable listener;                       // só a tela principal usa, na thread da tela

    private static volatile Installer job;
    private final Handler ui = new Handler(Looper.getMainLooper());

    static boolean active() {
        return state == PREPARING || state == RUNNING;
    }

    /** O que baixar: a versão, com qual carregador de mods, e o nome da instância que será criada.
     *  Com {@code into}, a instância já existe (a pasta dela) e só ganha o carregador. */
    record Task(Mojang.Version version, String loader, String name, String into) {
        Task(Mojang.Version version, String loader, String name) {
            this(version, loader, name, null);
        }

        String title() {
            return loader.equals("vanilla") ? version.id() : version.id() + " " + Loaders.name(loader);
        }
    }

    /** A pasta de tudo o que é do jogo; o PC enxerga pelo cabo USB. */
    static File base(Context c) {
        File f = c.getExternalFilesDir(null);
        return f != null ? f : c.getFilesDir();
    }

    static File root(Context c) {
        return new File(base(c), "minecraft");
    }

    static File trash(Context c) {
        return new File(base(c), "lixeira");
    }

    static void start(Context c, Task t) {
        if (active()) return;
        task = t;
        step = t.title();
        error = null;
        percent = 0;
        state = PREPARING;
        Intent i = new Intent(c, DownloadService.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
        else c.startService(i);
    }

    static void cancel() {
        Installer j = job;
        if (j != null) j.cancel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        if (Build.VERSION.SDK_INT >= 26)
            getSystemService(NotificationManager.class).createNotificationChannel(
                    new NotificationChannel("dl", getString(R.string.channel), NotificationManager.IMPORTANCE_LOW));
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, note(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(1, note());
        if (task == null || job != null) return START_NOT_STICKY;
        Task t = task;
        job = new Installer(root(this), (done, total) -> {
            int p = (int) Math.max(0, Math.min(100, done * 100 / total));
            if (state != RUNNING || p != percent) {
                percent = p;
                state = RUNNING;
                changed();
            }
        });
        Installer j = job;
        new Thread(() -> {
            int end;
            try {
                work(j, t);
                end = DONE;
            } catch (Installer.Canceled e) {
                end = CANCELED;
            } catch (Exception e) {
                error = e;
                end = FAILED;
            }
            int last = end;
            ui.post(() -> {
                job = null;
                state = last;
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelf();
                if (listener != null) listener.run();
            });
        }, "download").start();
        return START_NOT_STICKY;
    }

    private void work(Installer j, Task t) throws Exception {
        File root = root(this);
        String mc = t.version().id(), id = mc;
        // primeiro descobre se existe, para não baixar o jogo à toa
        String loader = t.loader().equals("vanilla") ? "" : Loaders.best(t.loader(), mc);
        Mojang.Version v = t.version();
        if (v.url().isEmpty() && !Installer.installed(root).contains(mc)) {     // veio da loja: só sabe o número
            for (Mojang.Version o : Mojang.parseVersions(Installer.get(Mojang.manifest))) if (o.id().equals(mc)) v = o;
            if (v.url().isEmpty()) throw new java.io.IOException(mc);
        }
        if (!v.url().isEmpty()) j.install(v);
        org.json.JSONObject meta = new org.json.JSONObject(Installer.read(Mojang.jsonFile(root, mc)));
        if (Launch.playable(meta)) {
            step = "Java " + Jre.need(meta);
            Jre.install(j, getFilesDir(), Jre.need(meta), Machine.cpu(this));
        }
        if (!loader.isEmpty()) {
            step = Loaders.name(t.loader());
            state = PREPARING;
            changed();
            id = Loaders.install(j, root, t.loader(), mc, loader, (base, jar, to) -> {
                state = PREPARING;                          // aqui não há como saber a porcentagem
                changed();
                StepsService.run(this, j, base, jar, to);
            });
        }
        if (t.into() != null) {
            Instance i = Instance.open(base(this), t.into());
            i.put("loader", t.loader());
            i.put("version", id);
        } else if (t.name() != null) Instance.create(base(this), t.name(), id, mc, t.loader());
    }

    /** O Android 15 limita o tempo deste tipo de serviço: para limpo e dá para continuar depois. */
    @Override
    public void onTimeout(int startId, int type) {
        cancel();
        stopForeground(STOP_FOREGROUND_REMOVE);
    }

    private void changed() {
        ui.post(() -> {
            if (!active()) return;
            getSystemService(NotificationManager.class).notify(1, note());
            if (listener != null) listener.run();
        });
    }

    private Notification note() {
        String id = step;
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, "dl")
                : new Notification.Builder(this);
        return b.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle(state == RUNNING ? getString(R.string.downloading, id, percent)
                        : getString(R.string.preparing, id))
                .setProgress(100, percent, state != RUNNING).setOngoing(true).setOnlyAlertOnce(true)
                .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                        PendingIntent.FLAG_IMMUTABLE)).build();
    }

    @Override
    public IBinder onBind(Intent i) {
        return null;
    }
}
