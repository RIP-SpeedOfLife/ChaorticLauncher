package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;
import net.minecraft.core.BlockPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.entity.TickingBlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

@Mixin(Level.class)
abstract class LevelMixin {
    @WrapOperation(method = "tickBlockEntities", at = @At(value = "INVOKE", target = "Lnet/minecraft/world/level/block/entity/TickingBlockEntity;tick()V"))
    private void lab$blockEntity(TickingBlockEntity be, Operation<Void> original) {
        Recorder r = Lab.rec;
        Level level = (Level) (Object) this;
        if (r == null || level.isClientSide()) {
            original.call(be);
            return;
        }
        BlockPos pos = be.getPos();
        String type = be.getType();
        long t = System.nanoTime();
        original.call(be);
        r.log("blockentity", t, level, pos, type, System.nanoTime() - t, "");
    }

    @WrapMethod(method = "setBlock(Lnet/minecraft/core/BlockPos;Lnet/minecraft/world/level/block/state/BlockState;II)Z")
    private boolean lab$set(BlockPos pos, BlockState state, int flags, int depth, Operation<Boolean> original) {
        Recorder r = Lab.rec;
        Level level = (Level) (Object) this;
        if (r == null || level.isClientSide()) return original.call(pos, state, flags, depth);
        long t = System.nanoTime();
        BlockState old = level.getBlockState(pos);
        boolean ok = original.call(pos, state, flags, depth);
        // the same block with another property (powered, lit...) shows the whole state
        boolean same = old.getBlock() == state.getBlock();
        r.log("set", t, level, pos, r.name(state.getBlock()), System.nanoTime() - t,
                ok ? same ? lab$props(old) + " -> " + lab$props(state) : r.name(old.getBlock()) + " ->" : "(no change)");
        return ok;
    }

    @org.spongepowered.asm.mixin.Unique
    private static String lab$props(BlockState s) {
        String t = s.toString();
        int i = t.indexOf('[');
        return i < 0 ? "" : t.substring(i);
    }
}
