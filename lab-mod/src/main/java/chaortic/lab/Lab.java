package chaortic.lab;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;

import java.io.IOException;
import java.nio.file.Path;

/**
 * /lab start [ticks] [radius], /lab stop. While nothing is being recorded, every hook is a single null check.
 */
public final class Lab implements ModInitializer {
    public static final int DEFAULT_TICKS = 200, MAX_TICKS = 12000;
    /** The recording in progress, or null. Only touched by the server thread. */
    public static volatile Recorder rec;

    @Override
    public void onInitialize() {
        CommandRegistrationCallback.EVENT.register((d, registries, env) -> d.register(Commands.literal("lab")
                .requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS))
                .then(Commands.literal("start").executes(c -> start(c.getSource(), DEFAULT_TICKS, 0))
                        .then(Commands.argument("ticks", IntegerArgumentType.integer(1, MAX_TICKS))
                                .executes(c -> start(c.getSource(), IntegerArgumentType.getInteger(c, "ticks"), 0))
                                .then(Commands.argument("radius", IntegerArgumentType.integer(1, 10000))
                                        .executes(c -> start(c.getSource(), IntegerArgumentType.getInteger(c, "ticks"),
                                                IntegerArgumentType.getInteger(c, "radius"))))))
                .then(Commands.literal("stop").executes(c -> {
                    if (rec == null) {
                        c.getSource().sendFailure(Component.literal("Chaortic Lab: nothing is being recorded."));
                        return 0;
                    }
                    rec.finish();
                    return 1;
                }))));
        ServerLifecycleEvents.SERVER_STOPPING.register(s -> {
            if (rec != null) rec.finish();
        });
    }

    private static int start(CommandSourceStack src, int ticks, int radius) {
        if (rec != null) {
            src.sendFailure(Component.literal("Chaortic Lab: already recording. /lab stop"));
            return 0;
        }
        try {
            begin(src.getServer(), ticks, src.getLevel().dimension().identifier().toString(),
                    BlockPos.containing(src.getPosition()), radius,
                    path -> src.sendSuccess(() -> Component.literal("Chaortic Lab: saved " + path.getFileName()
                            + ". Open it in Chaortic Launcher (Laboratory)."), false));
        } catch (IOException e) {
            src.sendFailure(Component.literal("Chaortic Lab: " + e.getMessage()));
            return 0;
        }
        src.sendSuccess(() -> Component.literal("Chaortic Lab: recording " + ticks + " ticks"
                + (radius > 0 ? " within " + radius + " blocks" : "") + "..."), false);
        return 1;
    }

    /** radius 0 = the whole world. It only filters the event list; times always cover everything. */
    public static void begin(MinecraftServer server, int ticks, String dim, BlockPos center, int radius,
                             java.util.function.Consumer<Path> done) throws IOException {
        rec = new Recorder(server, ticks, dim, center, radius, done);
    }
}
