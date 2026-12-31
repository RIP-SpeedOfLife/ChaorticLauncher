package chaortic.lab.mixin;

import chaortic.lab.Lab;
import chaortic.lab.Recorder;
import com.llamalad7.mixinextras.injector.wrapmethod.WrapMethod;
import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.ServerExplosion;
import net.minecraft.world.phys.Vec3;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Unique;

import java.util.List;

@Mixin(ServerExplosion.class)
abstract class ServerExplosionMixin {
    @Unique private long lab$rays, lab$hurt;

    @WrapMethod(method = "calculateExplodedPositions")
    private List<BlockPos> lab$rays(Operation<List<BlockPos>> original) {
        long t = System.nanoTime();
        List<BlockPos> out = original.call();
        lab$rays = System.nanoTime() - t;
        return out;
    }

    @WrapMethod(method = "hurtEntities")
    private void lab$hurt(Operation<Void> original) {
        long t = System.nanoTime();
        original.call();
        lab$hurt = System.nanoTime() - t;
    }

    @WrapMethod(method = "explode")
    private int lab$explode(Operation<Integer> original) {
        Recorder r = Lab.rec;
        long t = System.nanoTime();
        int n = original.call();
        if (r != null) {
            ServerExplosion e = (ServerExplosion) (Object) this;
            Entity src = e.getDirectSourceEntity();
            Vec3 c = e.center();
            r.log("explosion", t, e.level(), BlockPos.containing(c),
                    src == null ? "explosion" : BuiltInRegistries.ENTITY_TYPE.getKey(src.getType()).toString(), System.nanoTime() - t,
                    "blocks " + n + " rays_ns " + lab$rays + " entities_ns " + lab$hurt + " power " + e.radius());
        }
        return n;
    }
}
