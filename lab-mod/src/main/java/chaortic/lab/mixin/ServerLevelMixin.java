package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.BlockEventData;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.material.Fluid;
import org.spongepowered.asm.mixin.Mixin;

@Mixin(ServerLevel.class)
abstract class ServerLevelMixin {
    @WrapMethod(method = "tickBlock")
    private void lab$block(BlockPos pos, Block block, Operation<Void> original) {
        Recorder r = Lab.rec;
        long t = r == null ? 0 : System.nanoTime();
        original.call(pos, block);
        if (r != null) r.log("tick", t, (ServerLevel) (Object) this, pos, r.name(block), System.nanoTime() - t, "");
    }

    @WrapMethod(method = "tickFluid")
    private void lab$fluid(BlockPos pos, Fluid fluid, Operation<Void> original) {
        Recorder r = Lab.rec;
        long t = r == null ? 0 : System.nanoTime();
        original.call(pos, fluid);
        if (r != null) r.log("fluid", t, (ServerLevel) (Object) this, pos, BuiltInRegistries.FLUID.getKey(fluid).toString(), System.nanoTime() - t, "");
    }

    @WrapMethod(method = "doBlockEvent")
    private boolean lab$event(BlockEventData e, Operation<Boolean> original) {
        Recorder r = Lab.rec;
        long t = r == null ? 0 : System.nanoTime();
        boolean ok = original.call(e);
        if (r != null) r.log("event", t, (ServerLevel) (Object) this, e.pos(), r.name(e.block()), System.nanoTime() - t,
                e.paramA() + " " + e.paramB() + (ok ? "" : " (failed)"));
        return ok;
    }

    @WrapMethod(method = "tickNonPassenger")
    private void lab$entity(Entity entity, Operation<Void> original) {
        Recorder r = Lab.rec;
        long t = r == null ? 0 : System.nanoTime();
        original.call(entity);
        if (r != null) r.entity((ServerLevel) (Object) this, entity, t);
    }
}
