package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import net.minecraft.server.MinecraftServer;
import net.minecraft.util.profiling.ProfilerFiller;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.function.BooleanSupplier;

@Mixin(MinecraftServer.class)
abstract class MinecraftServerMixin {
    @Inject(method = "createProfiler", at = @At("RETURN"), cancellable = true)
    private void lab$profiler(CallbackInfoReturnable<ProfilerFiller> ci) {
        Recorder r = Lab.rec;
        if (r != null) ci.setReturnValue(ProfilerFiller.combine(ci.getReturnValue(), r));
    }

    @Inject(method = "tickServer", at = @At("HEAD"))
    private void lab$begin(BooleanSupplier time, CallbackInfo ci) {
        Recorder r = Lab.rec;
        if (r != null) r.tickBegin();
    }

    @Inject(method = "tickServer", at = @At("RETURN"))
    private void lab$end(BooleanSupplier time, CallbackInfo ci) {
        Recorder r = Lab.rec;
        if (r != null) r.tickEnd();
    }
}
