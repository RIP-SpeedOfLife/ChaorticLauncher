package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.LevelAccessor;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.redstone.NeighborUpdater;
import net.minecraft.world.level.redstone.Orientation;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(NeighborUpdater.class)
interface NeighborUpdaterMixin {
    @Inject(method = "executeUpdate", at = @At("HEAD"))
    private static void lab$update(Level level, BlockState state, BlockPos pos, Block source, Orientation o, boolean moved, CallbackInfo ci) {
        Recorder r = Lab.rec;
        if (r != null && !level.isClientSide()) r.log("update", System.nanoTime(), level, pos, r.name(state.getBlock()), 0, "from " + r.name(source));
    }

    @Inject(method = "executeShapeUpdate", at = @At("HEAD"))
    private static void lab$shape(LevelAccessor level, Direction dir, BlockPos pos, BlockPos from, BlockState state, int flags, int depth, CallbackInfo ci) {
        Recorder r = Lab.rec;
        if (r != null && level instanceof Level l && !l.isClientSide())
            r.log("shape", System.nanoTime(), l, pos, r.name(state.getBlock()), 0, "from " + dir.getName());
    }
}
