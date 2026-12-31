package chaortic.lab;

import chaortic.lab.mixin.ChunkMapAccessor;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ChunkHolder;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.util.profiling.ProfilerFiller;
import net.minecraft.util.profiling.metrics.MetricCategory;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.item.FallingBlockEntity;
import net.minecraft.world.entity.item.PrimedTnt;
import net.minecraft.world.entity.projectile.Projectile;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.phys.Vec3;

import java.io.IOException;
import java.io.Writer;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.Supplier;
import java.util.zip.GZIPOutputStream;

/**
 * One recording: gzip with one JSON object per line. The first line is the header, then one line per tick:
 * {"t": game time, "ns": total, "tree": [name, ns, count, [children]], "n": {counters}, "ev": [[kind, µs, ...]], "cut": n}.
 */
public final class Recorder implements ProfilerFiller {
    private static final int MAX_EVENTS = 20000;

    private static final class Node {
        final String name;
        final Map<String, Node> kids = new LinkedHashMap<>();
        Node parent;
        long ns, start;
        int count;

        Node(String name, Node parent) {
            this.name = name;
            this.parent = parent;
        }
    }

    private final MinecraftServer server;
    private final Thread thread;
    private final Path file, tmp;
    private final Writer out;
    private final String dim;
    private final BlockPos center;
    private final int radius;
    private final Consumer<Path> done;
    private final Map<Block, String> names = new java.util.IdentityHashMap<>();
    private final Map<String, Integer> counters = new java.util.TreeMap<>();
    private final StringBuilder ev = new StringBuilder();
    private int left, events, cut;
    private long tickStart;
    private Node root, at;

    Recorder(MinecraftServer server, int ticks, String dim, BlockPos center, int radius, Consumer<Path> done) throws IOException {
        this.server = server;
        this.thread = Thread.currentThread();
        this.left = ticks;
        this.dim = dim;
        this.center = center;
        this.radius = radius;
        this.done = done;
        Path folder = server.getServerDirectory().resolve("chaortic-lab");
        Files.createDirectories(folder);
        String stamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyy-MM-dd_HH-mm-ss"));
        Path f = folder.resolve(stamp + ".lab.gz");
        for (int i = 2; Files.exists(f); i++) f = folder.resolve(stamp + "_" + i + ".lab.gz");
        file = f;
        tmp = folder.resolve(f.getFileName() + ".tmp");
        out = new OutputStreamWriter(new GZIPOutputStream(Files.newOutputStream(tmp)), StandardCharsets.UTF_8);
        out.write("{\"lab\":1,\"mc\":" + quote(server.getServerVersion()) + ",\"dim\":" + quote(dim) + ",\"center\":["
                + center.getX() + "," + center.getY() + "," + center.getZ() + "],\"radius\":" + radius + ",\"chunks\":" + chunks() + "}\n");
    }

    /** Which chunks tick what: 3 = entities, 2 = blocks only ("lazy"), 1 = border (loaded, nothing ticks). */
    private String chunks() {
        StringBuilder b = new StringBuilder("{");
        for (ServerLevel level : server.getAllLevels()) {
            if (b.length() > 1) b.append(',');
            b.append(quote(level.dimension().identifier().toString())).append(":[");
            boolean first = true;
            for (Map.Entry<Long, ChunkHolder> e : ((ChunkMapAccessor) level.getChunkSource().chunkMap).lab$visible().long2ObjectEntrySet()) {
                int s = e.getValue().getFullStatus().ordinal();
                if (s == 0) continue;
                if (!first) b.append(',');
                first = false;
                long p = e.getKey();
                b.append('[').append(ChunkPos.getX(p)).append(',').append(ChunkPos.getZ(p)).append(',').append(s).append(']');
            }
            b.append(']');
        }
        return b.append('}').toString();
    }

    // ------------------------------------------------------------ tick
    public void tickBegin() {
        root = at = new Node("tick", null);
        counters.clear();
        ev.setLength(0);
        events = cut = 0;
        tickStart = root.start = System.nanoTime();
    }

    public void tickEnd() {
        if (root == null) return;                 // the recording started in the middle of this tick
        long ns = System.nanoTime() - tickStart;
        while (at != null && at != root) pop();
        root.ns = ns;
        root.count = 1;
        StringBuilder b = new StringBuilder("{\"t\":").append(server.overworld().getGameTime()).append(",\"ns\":").append(ns).append(",\"tree\":");
        write(b, root);
        b.append(",\"n\":{");
        boolean first = true;
        for (Map.Entry<String, Integer> e : counters.entrySet()) {
            if (!first) b.append(',');
            first = false;
            b.append(quote(e.getKey())).append(':').append(e.getValue());
        }
        b.append("},\"ev\":[").append(ev).append("],\"cut\":").append(cut).append("}\n");
        root = at = null;
        try {
            out.write(b.toString());
        } catch (IOException e) {
            left = 1;
        }
        if (--left <= 0) finish();
    }

    private static void write(StringBuilder b, Node n) {
        b.append('[').append(quote(n.name)).append(',').append(n.ns).append(',').append(n.count).append(",[");
        boolean first = true;
        for (Node k : n.kids.values()) {
            if (!first) b.append(',');
            first = false;
            write(b, k);
        }
        b.append("]]");
    }

    public void finish() {
        Lab.rec = null;
        root = at = null;
        try {
            out.close();
            Files.move(tmp, file);
            done.accept(file);
        } catch (IOException e) {
            System.err.println("[Chaortic Lab] " + e);
        }
    }

    // ------------------------------------------------------------ events
    /** Ready to write an event at this place? Counts it either way. */
    private boolean want(String kind, Level level, int x, int y, int z) {
        if (root == null || Thread.currentThread() != thread) return false;
        counters.merge(kind, 1, Integer::sum);
        if (radius > 0 && (Math.abs(x - center.getX()) > radius || Math.abs(z - center.getZ()) > radius
                || level != null && !level.dimension().identifier().toString().equals(dim))) return false;
        if (events >= MAX_EVENTS) {
            cut++;
            return false;
        }
        events++;
        return true;
    }

    private StringBuilder event(String kind, long startNs, Level level, BlockPos p) {
        if (!ev.isEmpty()) ev.append(',');
        return ev.append("[\"").append(kind).append("\",").append((startNs - tickStart) / 1000).append(',')
                .append(level == null ? "\"\"" : quote(level.dimension().identifier().toString())).append(',')
                .append(p.getX()).append(',').append(p.getY()).append(',').append(p.getZ());
    }

    /** kind, µs since the tick began, dimension, x, y, z, name, duration ns, extra. */
    public void log(String kind, long startNs, Level level, BlockPos p, String name, long ns, String extra) {
        if (want(kind, level, p.getX(), p.getY(), p.getZ()))
            event(kind, startNs, level, p).append(',').append(quote(name)).append(',').append(ns).append(',').append(quote(extra)).append(']');
    }

    public String name(Block b) {
        return names.computeIfAbsent(b, k -> BuiltInRegistries.BLOCK.getKey(k).toString());
    }

    public void entity(ServerLevel level, Entity e, long start) {
        long ns = System.nanoTime() - start;
        Vec3 p = e.position(), v = e.getDeltaMovement();
        // projectiles and TNT: exact position and speed; the others only when expensive
        boolean exact = e instanceof PrimedTnt || e instanceof FallingBlockEntity || e instanceof Projectile;
        if (!exact && ns < 50_000) {
            counters.merge("entity", 1, Integer::sum);
            return;
        }
        log("entity", start, level, e.blockPosition(), BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).toString(), ns,
                exact ? "#" + e.getId() + " pos " + p.x + " " + p.y + " " + p.z + " vel " + v.x + " " + v.y + " " + v.z : "#" + e.getId());
    }

    static String quote(String s) {
        StringBuilder b = new StringBuilder(s.length() + 2).append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 32) b.append(' ');
            else b.append(c);
        }
        return b.append('"').toString();
    }

    // ------------------------------------------------------------ the game's own profiler sections
    private boolean off() {
        return at == null || Thread.currentThread() != thread;
    }

    @Override
    public void startTick() {
    }

    @Override
    public void endTick() {
    }

    @Override
    public void push(String name) {
        if (off()) return;
        Node n = at.kids.get(name);
        if (n == null) at.kids.put(name, n = new Node(name, at));
        n.count++;
        n.start = System.nanoTime();
        at = n;
    }

    @Override
    public void push(Supplier<String> name) {
        if (!off()) push(name.get());
    }

    @Override
    public void pop() {
        if (off() || at == root) return;
        at.ns += System.nanoTime() - at.start;
        at = at.parent;
    }

    @Override
    public void popPush(String name) {
        pop();
        push(name);
    }

    @Override
    public void popPush(Supplier<String> name) {
        pop();
        push(name);
    }

    @Override
    public void markForCharting(MetricCategory category) {
    }

    @Override
    public void incrementCounter(String name, int n) {
        if (!off()) counters.merge("#" + name, n, Integer::sum);
    }

    @Override
    public void incrementCounter(Supplier<String> name, int n) {
        if (!off()) incrementCounter(name.get(), n);
    }
}
