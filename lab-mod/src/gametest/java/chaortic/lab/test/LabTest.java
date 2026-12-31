package chaortic.lab.test;

import chaortic.lab.Lab;
import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.world.entity.EntityTypes;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.piston.PistonBaseBlock;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.zip.GZIPInputStream;

public class LabTest {
    @GameTest(maxTicks = 200)
    public void records(GameTestHelper h) throws Exception {
        Path[] saved = new Path[1];
        BlockPos piston = new BlockPos(1, 1, 1);
        h.setBlock(piston, Blocks.PISTON.defaultBlockState().setValue(PistonBaseBlock.FACING, Direction.EAST));
        h.setBlock(piston.east(), Blocks.STONE);
        h.setBlock(new BlockPos(1, 1, 4), Blocks.HOPPER);
        for (int i = 0; i < 4; i++) h.setBlock(new BlockPos(3 + i, 1, 6), Blocks.STONE);
        Lab.begin(h.getLevel().getServer(), 100, h.getLevel().dimension().identifier().toString(), h.absolutePos(piston), 0, p -> saved[0] = p);
        h.runAfterDelay(2, () -> h.setBlock(piston.north(), Blocks.REDSTONE_BLOCK));
        h.runAfterDelay(3, () -> h.spawn(EntityTypes.TNT, new BlockPos(4, 3, 6)));
        h.runAfterDelay(120, () -> {
            h.assertTrue(saved[0] != null && Files.exists(saved[0]), "recording not saved");
            try (GZIPInputStream in = new GZIPInputStream(Files.newInputStream(saved[0]))) {
                String all = new String(in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8);
                h.assertTrue(all.lines().count() == 101, "lines: " + all.lines().count());
                for (String k : new String[]{"[\"event\"", "[\"set\"", "[\"update\"", "[\"blockentity\"", "[\"explosion\"", "[\"entity\"", "\"entities\""})
                    h.assertTrue(all.contains(k), "missing " + k);
            } catch (java.io.IOException e) {
                throw new RuntimeException(e);
            }
            h.succeed();
        });
    }
}
