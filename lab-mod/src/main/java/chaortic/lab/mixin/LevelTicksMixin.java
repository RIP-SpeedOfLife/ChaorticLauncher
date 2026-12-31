package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.ticks.LevelTicks;
import net.minecraft.world.ticks.ScheduledTick;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(LevelTicks.class)
abstract class LevelTicksMixin {
    @Inject(method = "schedule", at = @At("HEAD"))
    private void lab$schedule(ScheduledTick<?> tick, CallbackInfo ci) {
        Recorder r = Lab.rec;
        if (r != null) r.log("schedule", System.nanoTime(), null, tick.pos(), tick.type() instanceof Block b ? r.name(b) : "fluid", 0,
                "for tick " + tick.triggerTick() + " priority " + tick.priority());
    }
}
