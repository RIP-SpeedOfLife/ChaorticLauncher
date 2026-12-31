package io.github.ripspeedoflife.chaortic;

import android.app.Service;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Binder;
import android.os.IBinder;

import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Roda o instalador oficial do Forge/NeoForge em um processo só dele (:passos), sem tela. */
public final class StepsService extends Service {
    private static boolean started;

    static File exit(Context c) {
        return new File(c.getFilesDir(), "passos-saida.txt");
    }

    static File log(Context c) {
        return new File(c.getFilesDir(), "passos.log");
    }

    @Override
    public IBinder onBind(Intent i) {
        try {
            // se o processo cair, o Android o recria sozinho: só começa quando foi mesmo pedido
            if (!started && exit(this).isFile() && Installer.read(exit(this)).equals("go")) {
                started = true;
                File root = new File(i.getStringExtra("root"));
                List<String> o = new ArrayList<>();
                o.add("-Xmx" + i.getIntExtra("ram", 512) + "m");
                o.add("-Xss1m");
                o.add("-Xrs");
                o.add("-XX:+UseSerialGC");
                o.add("-Djava.class.path=" + i.getStringExtra("jar"));
                o.add("-Djava.awt.headless=true");
                o.add("-Djava.io.tmpdir=" + Machine.tmp(this));
                o.add("-Duser.home=" + root);
                o.add("-Dos.name=Linux");
                android.system.Os.setenv("CHAOS_PASSOS", "1", true);
                if (Machine.start(this, i.getIntExtra("java", 8), root, log(this), exit(this), o,
                        "net/minecraftforge/installer/SimpleInstaller", List.of("--installClient", root.getPath())) != 0)
                    Worlds.write(exit(this), "thread");
            }
        } catch (IOException | android.system.ErrnoException e) {
            android.util.Log.e("chaortic", "passos", e);
            android.os.Process.killProcess(android.os.Process.myPid());
        }
        return new Binder();
    }

    /** Espera terminar. Chamado pelo processo principal, fora da thread da tela. */
    static void run(Context c, Installer job, JSONObject base, File jar, File root) throws Exception {
        Machine.unpack(c);
        Worlds.write(exit(c), "go");
        CountDownLatch over = new CountDownLatch(1);
        ServiceConnection link = new ServiceConnection() {
            @Override
            public void onServiceConnected(ComponentName n, IBinder b) {
            }

            @Override
            public void onServiceDisconnected(ComponentName n) {
                over.countDown();
            }
        };
        long mb = Machine.memoryMb(c);
        Intent i = new Intent(c, StepsService.class).putExtra("jar", jar.getPath()).putExtra("root", root.getPath())
                .putExtra("java", Jre.need(base)).putExtra("ram", (int) Math.max(384, Math.min(android.os.Process.is64Bit() ? 1536 : 640, mb / 3)));
        if (!c.bindService(i, link, Context.BIND_AUTO_CREATE | Context.BIND_IMPORTANT)) throw new IOException("bind");
        try {
            for (int s = 0; !over.await(1, TimeUnit.SECONDS); s++) {
                job.check();
                if (s > 1800) throw new IOException("30 min");
            }
        } finally {
            c.unbindService(link);
            kill(c);
        }
        String code = Installer.read(exit(c)).trim();
        if (!code.equals("0")) {
            String t = Installer.read(log(c)).trim();
            throw new IOException("Forge (" + code + "): " + t.substring(Math.max(0, t.length() - 400)));
        }
    }

    private static void kill(Context c) {
        List<android.app.ActivityManager.RunningAppProcessInfo> l =
                c.getSystemService(android.app.ActivityManager.class).getRunningAppProcesses();
        if (l != null) for (android.app.ActivityManager.RunningAppProcessInfo p : l)
            if (p.processName.endsWith(":passos")) android.os.Process.killProcess(p.pid);
    }
}
