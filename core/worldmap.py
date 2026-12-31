"""Desenho do mapa e busca no mundo. Roda num processo à parte (main.py --mundo tarefa.json):
são milhões de blocos, e no mesmo processo a janela ia engasgar.

A tarefa é um .json; o resultado aparece aos poucos ao lado dele (imagens no cache, linhas em
<tarefa>.out). Apagar o .json cancela."""
import array
import glob
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time
import zipfile
import zlib

from . import nbt, util, world

VERSION = 4                     # muda quando o desenho muda: o cache antigo deixa de valer
CACHE = os.path.join(util.CACHE, "mapas")
NONE = -32768                   # altura de um lugar que não foi gerado

# cores de reserva (sem o .jar do jogo por perto) e do que a textura não diz bem
BASE = {"water": 0x3F76E4, "lava": 0xD96415, "grass_block": 0x91BD59, "dirt": 0x866043,
        "stone": 0x7D7D7D, "sand": 0xDBCFA3, "red_sand": 0xBE6621, "gravel": 0x837F7E,
        "snow": 0xF9FEFE, "snow_block": 0xF9FEFE, "ice": 0x91B7FD, "packed_ice": 0x8DB4FA,
        "blue_ice": 0x74A7FD, "deepslate": 0x505052, "netherrack": 0x612626,
        "soul_sand": 0x513E32, "end_stone": 0xDBDE9E, "bedrock": 0x555555, "obsidian": 0x0F0A18,
        "clay": 0xA0A6B3, "mycelium": 0x6F6265, "podzol": 0x5B3F18, "terracotta": 0x985E43,
        "farmland": 0x8F6646, "dirt_path": 0x947A41, "glowstone": 0xAB8354,
        "basalt": 0x49484D, "blackstone": 0x2A2329, "crimson_nylium": 0x821F1F,
        "warped_nylium": 0x2B7265, "moss_block": 0x596D2D, "cobblestone": 0x7F7F7F,
        "fire": 0xD98A2B, "nether_portal": 0x8432C8, "end_portal": 0x0B1420,
        "pale_moss_block": 0x6A706A, "chest": 0x8F6A2E, "red_bed": 0x8E2020}
# biomas: (grama, folhas, água)
TINTS = [("badlands", 0x90814D, 0x9E814D, None), ("desert", 0xBFB755, 0xAEA42A, 0x32A598),
         ("savanna", 0xBFB755, 0xAEA42A, None), ("swamp", 0x6A7039, 0x6A7039, 0x617B64),
         ("jungle", 0x59C93C, 0x30BB0B, 0x14A2C5), ("dark_forest", 0x507A32, 0x59AE30, None),
         ("pale_garden", 0x778272, 0x878D76, 0x76889D), ("cherry", 0xB6DB61, 0xB6DB61, 0x5DB7EF),
         ("mushroom", 0x55C93F, 0x2BBB0F, None), ("birch", 0x88BB67, 0x6BA941, None),
         ("snowy", 0x80B497, 0x60A17B, 0x3D57D6), ("frozen", 0x80B497, 0x60A17B, 0x3938C9),
         ("taiga", 0x86B783, 0x68A464, None), ("warm_ocean", 0x8EB971, 0x71A74D, 0x43D5EE),
         ("cold_ocean", 0x8EB971, 0x71A74D, 0x3D57D6), ("forest", 0x79C05A, 0x59AE30, None),
         ("plains", 0x91BD59, 0x77AB2F, None)]
GRASSY = {"grass_block", "short_grass", "grass", "tall_grass", "fern", "large_fern",
          "sugar_cane"}
FIXED_LEAVES = {"cherry_leaves", "azalea_leaves", "flowering_azalea_leaves", "spruce_leaves",
                "birch_leaves", "pale_oak_leaves"}
# blocos de antes do 1.13 (números)
OLD_IDS = {1: "stone", 2: "grass_block", 3: "dirt", 4: "cobblestone", 5: "oak_planks",
           7: "bedrock", 8: "water", 9: "water", 10: "lava", 11: "lava", 12: "sand",
           13: "gravel", 14: "gold_ore", 15: "iron_ore", 16: "coal_ore", 17: "oak_log",
           18: "oak_leaves", 19: "sponge", 20: "glass", 21: "lapis_ore", 22: "lapis_block",
           24: "sandstone", 31: "short_grass", 32: "dead_bush", 35: "white_wool",
           37: "dandelion", 38: "poppy", 41: "gold_block", 42: "iron_block",
           43: "smooth_stone", 44: "smooth_stone", 45: "bricks", 46: "tnt", 47: "bookshelf",
           48: "mossy_cobblestone", 49: "obsidian", 50: "torch", 51: "fire",
           53: "oak_planks", 54: "chest", 55: "redstone_block", 56: "diamond_ore",
           57: "diamond_block", 58: "crafting_table", 59: "wheat", 60: "farmland",
           61: "furnace", 62: "furnace", 64: "oak_planks", 65: "ladder", 66: "rail",
           67: "cobblestone", 73: "redstone_ore", 78: "snow", 79: "ice", 80: "snow_block",
           81: "cactus", 82: "clay", 83: "sugar_cane", 85: "oak_planks", 86: "pumpkin",
           87: "netherrack", 88: "soul_sand", 89: "glowstone", 91: "jack_o_lantern",
           98: "stone_bricks", 99: "brown_mushroom_block", 100: "red_mushroom_block",
           102: "glass", 103: "melon", 106: "vine", 109: "stone_bricks", 110: "mycelium",
           111: "lily_pad", 112: "nether_bricks", 121: "end_stone", 126: "oak_planks",
           128: "sandstone", 133: "emerald_block", 134: "spruce_planks", 135: "birch_planks",
           136: "jungle_planks", 141: "carrots", 142: "potatoes", 152: "redstone_block",
           155: "quartz_block", 159: "white_terracotta", 161: "acacia_leaves",
           162: "acacia_log", 165: "slime_block", 169: "sea_lantern", 170: "hay_block",
           171: "white_wool", 172: "terracotta", 173: "coal_block", 174: "packed_ice",
           175: "sunflower", 179: "red_sandstone", 208: "dirt_path"}


# ------------------------------------------------------------------ cores dos blocos
def game_jar(mc=None):
    """O .jar do Minecraft para as texturas: o da versão pedida, senão o mais novo instalado."""
    found = {}
    for root in (util.VERSIONS, os.path.join(util.minecraft_dir(), "versions")):
        for p in glob.glob(os.path.join(glob.escape(root), "*", "*.jar")):
            v = os.path.splitext(os.path.basename(p))[0]
            if re.fullmatch(r"\d+(\.\d+)+", v) and os.path.getsize(p) > 5_000_000:
                found.setdefault(tuple(int(x) for x in v.split(".")), p)
    if mc and re.fullmatch(r"\d+(\.\d+)+", mc) and tuple(map(int, mc.split("."))) in found:
        return found[tuple(map(int, mc.split(".")))]
    new = {v: p for v, p in found.items() if v >= (1, 13)}
    return new[max(new)] if new else None


def texture_colors(jars):
    """{'ns:textura': cor média} de todas as texturas de bloco dos .jar (jogo e mods)."""
    from PIL import Image
    key = hashlib.sha1(repr([(j, os.path.getmtime(j)) for j in jars]).encode()).hexdigest()[:16]
    cache = os.path.join(CACHE, f"cores-{key}.json")
    got = util.read_json(cache)
    if isinstance(got, dict) and got:
        return got
    out, rx = {}, re.compile(r"assets/([^/]+)/textures/blocks?/(.+)\.png$")
    for j in jars:
        try:
            with zipfile.ZipFile(j) as z:
                for n in z.namelist():
                    m = rx.match(n)
                    if not m:
                        continue
                    try:
                        im = Image.open(z.open(n)).convert("RGBA")
                        w = im.width
                        im = im.crop((0, 0, w, min(w, im.height))).resize((8, 8), Image.BOX)
                        px = [p for p in im.getdata() if p[3] > 60]
                    except Exception:
                        continue
                    if px:
                        c = [sum(p[k] for p in px) // len(px) for k in range(3)]
                        out.setdefault(f"{m[1]}:{m[2]}", c[0] << 16 | c[1] << 8 | c[2])
        except (OSError, zipfile.BadZipFile):
            pass
    if out:
        util.write_json(cache, out)
    return out


SUFFIXES = ("_stairs", "_slab", "_wall", "_fence_gate", "_fence", "_button", "_pressure_plate",
            "_carpet", "_wall_banner", "_banner", "_bed", "_shulker_box", "_wall_sign",
            "_wall_hanging_sign", "_hanging_sign", "_sign", "_pane", "_shelf")


def block_color(name, tex):
    """Cor de 'ns:bloco' sem o tom do bioma."""
    ns, _, b = name.partition(":")
    if ns == "minecraft" and b in BASE and b not in ("grass_block",):
        return BASE[b]
    tries = [b + "_top", b, b + "_side", b + "_0", b + "_stage0", b + "_front"]
    for pre in ("waxed_", "infested_", "potted_"):
        if b.startswith(pre):
            tries += [b[len(pre):], b[len(pre):] + "_top"]
    for s in SUFFIXES:
        if b.endswith(s):
            k = b[:-len(s)]
            tries += [k, k + "_top", k + "s", k + "_planks", k + "_block", k + "_wool",
                      k + "_block_side"]
    if b.endswith("_block"):
        tries += [b[:-6], b[:-6] + "_top"]
    if b.endswith("_wood") or b.endswith("_hyphae"):
        tries += [b.replace("_wood", "_log").replace("_hyphae", "_stem")]
    for t in tries:
        for n in (ns, "minecraft"):
            if f"{n}:{t}" in tex:
                return tex[f"{n}:{t}"]
    if b in BASE:
        return BASE[b]
    if "leaves" in b:
        return 0x9A9A9A
    h = zlib.crc32(name.encode())                       # bloco de mod sem textura conhecida
    return (0x60 + h % 0x50) << 16 | (0x60 + (h >> 8) % 0x50) << 8 | 0x60 + (h >> 16) % 0x50


def tint(biome, what):
    b = biome.partition(":")[2]
    for key, grass, leaves, water in TINTS:
        if key in b:
            return (grass, leaves, water or 0x3F76E4)[what]
    return (0x8EB971, 0x71A74D, 0x3F76E4)[what]


def _mul(c, t):
    return ((c >> 16) * (t >> 16) // 255) << 16 | ((c >> 8 & 255) * (t >> 8 & 255) // 255) << 8 \
        | (c & 255) * (t & 255) // 255


class Colors:
    def __init__(self, jars):
        self.tex, self.memo = texture_colors(jars) if jars else {}, {}

    def get(self, name, biome):
        k = (name, biome)
        c = self.memo.get(k)
        if c is None:
            b = name.partition(":")[2]
            if b in ("water", "bubble_column", "kelp", "kelp_plant", "seagrass",
                     "tall_seagrass"):
                c = tint(biome, 2)
            elif b in GRASSY:
                c = _mul(0xE6E6E6, tint(biome, 0))
            elif b.endswith("_leaves") or b == "vine":
                c = block_color(name, self.tex)
                if b in ("spruce_leaves",):
                    c = _mul(c, 0x619961)
                elif b == "birch_leaves":
                    c = _mul(c, 0x80A755)
                elif b not in FIXED_LEAVES:
                    c = _mul(c, tint(biome, 1))
            else:
                c = block_color(name, self.tex)
            self.memo[k] = c
        return c


# ------------------------------------------------------------------ leitura rápida do chunk
_FIX = {1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8}
WATER = ("water", "bubble_column", "kelp", "kelp_plant", "seagrass", "tall_seagrass")


def _skip(b, i, t):
    """Posição depois do valor de tipo t que começa em i."""
    if t in _FIX:
        return i + _FIX[t]
    if t == 8:
        return i + 2 + (b[i] << 8 | b[i + 1])
    if t in (7, 11, 12):
        return i + 4 + int.from_bytes(b[i:i + 4], "big") * (1 if t == 7 else 4 if t == 11 else 8)
    if t == 9:
        e, n = b[i], int.from_bytes(b[i + 1:i + 5], "big", signed=True)
        i += 5
        if e in _FIX:
            return i + _FIX[e] * max(0, n)
        for _ in range(max(0, n)):
            i = _skip(b, i, e)
        return i
    if t == 10:
        while True:
            t2 = b[i]
            if t2 == 0:
                return i + 1
            i = _skip(b, i + 3 + (b[i + 1] << 8 | b[i + 2]), t2)
    raise ValueError("NBT inválido")


def _fields(b, i, want):
    """Campos pedidos de um compound: {nome: (tipo, posição)}. Pula o resto."""
    out = {}
    while True:
        t = b[i]
        if t == 0:
            return out
        n = b[i + 1] << 8 | b[i + 2]
        name = b[i + 3:i + 3 + n]
        i += 3 + n
        if name in want:
            out[name] = (t, i)
            if len(out) == len(want):
                return out
        i = _skip(b, i, t)


def _tag(b, at):
    r = nbt._Reader(b)
    r.i = at[1]
    return r.payload(at[0])


def _longs(b, at):
    n = int.from_bytes(b[at[1]:at[1] + 4], "big")
    return struct.unpack_from(f">{n}Q", b, at[1] + 4)


ROOT = {b"DataVersion", b"Level", b"sections", b"Heightmaps", b"yPos", b"Status"}
LEVEL = {b"Sections", b"Heightmaps", b"Status", b"HeightMap", b"Biomes"}


class FastChunk:
    """Só o que o mapa precisa: alturas, blocos por posição e bioma da superfície."""

    def __init__(self, raw):
        b = self.b = raw
        i = 3 + (b[1] << 8 | b[2])
        f = _fields(b, i, ROOT)
        self.dv = _tag(b, f[b"DataVersion"]).value if b"DataVersion" in f else 0
        self.min_y = _tag(b, f[b"yPos"]).value * 16 if b"yPos" in f else 0
        if b"Level" in f:
            f = _fields(b, f[b"Level"][1], LEVEL)
        st = _tag(b, f[b"Status"]).value if b"Status" in f else "full"
        self.ready = st.rpartition(":")[2] in ("full", "postprocessed", "fullchunk", "heightmaps",
                                               "spawn", "mobs_spawned", "finalized")
        self.spanning = self.dv < 2529
        self.secs = {}
        s = f.get(b"sections") or f.get(b"Sections")
        if not s or b[s[1]] != 10:
            self.ready = False
            return
        n, p = int.from_bytes(b[s[1] + 1:s[1] + 5], "big"), s[1] + 5
        for _ in range(n):
            g = _fields(b, p, {b"Y", b"block_states", b"Palette", b"BlockStates", b"biomes",
                               b"Blocks"})
            if b"Y" in g:
                self.secs[_tag(b, g[b"Y"]).value] = g
            p = _skip(b, p, 10)
        self.hm, self.old_hm, self.memo, self.bio = {}, None, {}, {}
        if b"Heightmaps" in f:
            h = _fields(b, f[b"Heightmaps"][1], {b"WORLD_SURFACE", b"OCEAN_FLOOR"})
            for k, at in h.items():
                v = _longs(b, at)
                if len(v) >= 32:
                    bits = len(v) // 4 if self.spanning else 64 // -(-256 // len(v))
                    self.hm[k] = world.unpack_longs(v, 256, bits, self.spanning)
        elif b"HeightMap" in f and f[b"HeightMap"][0] == 11:
            self.old_hm = _tag(b, f[b"HeightMap"]).value

    def section(self, sy):
        """(nomes da paleta, função índice->nome) ou None se vazia."""
        if sy in self.memo:
            return self.memo[sy]
        g, out = self.secs.get(sy), None
        if g is not None:
            b = self.b
            if b"Blocks" in g:
                at = g[b"Blocks"][1] + 4
                out = lambda k: OLD_IDS.get(b[at + k], "stone") if b[at + k] else None
            else:
                if b"block_states" in g:
                    q = _fields(b, g[b"block_states"][1], {b"palette", b"data"})
                    pal, data = q.get(b"palette"), q.get(b"data")
                else:
                    pal, data = g.get(b"Palette"), g.get(b"BlockStates")
                if pal:
                    names = []
                    for t in _tag(b, pal).value:
                        nm = world.state(t)[0]
                        names.append(None if nm in world.AIR else nm)
                    if not any(names):
                        out = None
                    elif not data or len(names) == 1:
                        out = lambda k, n=names[0]: n
                    else:
                        v = _longs(b, data)
                        bits = max(4, (len(names) - 1).bit_length())
                        mask = (1 << bits) - 1
                        if self.spanning:
                            ix = world.unpack_longs(v, 4096, bits, True)
                            out = lambda k: names[ix[k]]
                        else:
                            per = 64 // bits
                            out = lambda k: names[v[k // per] >> (k % per) * bits & mask]
        self.memo[sy] = out
        return out

    def block(self, x, y, z):
        s = self.section(y >> 4)
        n = s((y & 15) << 8 | z << 4 | x) if s else None
        return n if n is None or ":" in n else "minecraft:" + n

    def biome(self, x, y, z):
        sy = y >> 4
        got = self.bio.get(sy)
        if got is None:
            got = ("minecraft:plains",)
            g = self.secs.get(sy)
            if g is not None and b"biomes" in g:
                q = _fields(self.b, g[b"biomes"][1], {b"palette", b"data"})
                if b"palette" in q:
                    names = [t.value for t in _tag(self.b, q[b"palette"]).value]
                    if len(names) > 1 and b"data" in q:
                        bits = (len(names) - 1).bit_length()
                        ix = world.unpack_longs(_longs(self.b, q[b"data"]), 64, bits, False)
                        got = tuple(names[i] for i in ix)
                    elif names:
                        got = (names[0],)
            self.bio[sy] = got
        return got[0] if len(got) == 1 else got[(y & 15) >> 2 << 4 | z >> 2 << 2 | x >> 2]

    def down(self, x, z, y, cave):
        """Primeiro bloco de y para baixo; cave: antes atravessa o teto até achar ar."""
        lo = min(self.secs, default=0) * 16
        while cave and y >= lo:
            s = self.section(y >> 4)
            if s is None or s((y & 15) << 8 | z << 4 | x) is None:
                break
            y -= 1
        while y >= lo:
            s = self.section(y >> 4)
            if s is None:
                y = (y >> 4) * 16 - 1
                continue
            if s((y & 15) << 8 | z << 4 | x) is not None:
                return y
            y -= 1
        return None


def draw_region(path, colors, layer=None):
    """(imagem RGB 512x512 em bytes, alturas int16). layer: olha a partir dessa altura (cavernas,
    Nether)."""
    r = world.Region(path)
    px, hs = array.array("I", bytes(512 * 512 * 4)), array.array("h", [NONE]) * (512 * 512)
    for ci in list(r.chunks):
        try:
            c = FastChunk(r.raw(ci))
        except Exception:
            continue
        if not c.ready:
            continue
        top = max(c.secs, default=0) * 16 + 15
        surf, floor = c.hm.get(b"WORLD_SURFACE"), c.hm.get(b"OCEAN_FLOOR")
        ox, oz = ci % 32 * 16, ci // 32 * 16
        for z in range(16):
            row = (oz + z) * 512 + ox
            for x in range(16):
                k = z << 4 | x
                if layer is not None:
                    y = c.down(x, z, min(layer, top), True)
                elif surf:
                    y = c.min_y + surf[k] - 1
                    if c.block(x, y, z) is None:         # barreira, luz...
                        y = c.down(x, z, y, False)
                else:
                    y = c.down(x, z, top, False)
                if y is None or y < c.min_y - 1:
                    continue
                name = c.block(x, y, z)
                if name is None:
                    continue
                col = colors.get(name, c.biome(x, y, z))
                if name.rpartition(":")[2] in WATER:
                    deep = y - (c.min_y + floor[k] - 1) if floor and layer is None else 6
                    f = max(110, 235 - deep * 6)
                    col = ((col >> 16) * f >> 8) << 16 | ((col >> 8 & 255) * f >> 8) << 8 | \
                        (col & 255) * f >> 8
                    y = -10000 - y                       # água não faz sombra de relevo
                px[row + x], hs[row + x] = col, y
    # relevo: mais claro se sobe em relação ao bloco do norte
    out = bytearray(512 * 512 * 3)
    for i in range(512 * 512):
        y = hs[i]
        if y == NONE:
            continue
        col = px[i]
        if y <= -5000:
            f, hs[i] = 256, -10000 - y
        else:
            n = hs[i - 512] if i >= 512 else y
            f = 234 if n == NONE or n == y else 256 if n < y else max(176, 214 - (n - y) * 5)
        j = i * 3
        out[j], out[j + 1], out[j + 2] = (col >> 16) * f >> 8, (col >> 8 & 255) * f >> 8, \
            (col & 255) * f >> 8
    return bytes(out), hs


# ------------------------------------------------------------------ cache e processo
def tile_dir(dim_path, layer):
    key = f"{VERSION}|{os.path.normcase(os.path.abspath(dim_path))}|{layer}"
    return os.path.join(CACHE, hashlib.sha1(key.encode()).hexdigest()[:20])


def tile_file(folder, rx, rz):
    return os.path.join(folder, f"{rx}.{rz}.png")


def fresh(folder, rx, rz, region_file):
    """A imagem guardada ainda corresponde ao arquivo do mundo?"""
    try:
        return int(os.path.getmtime(tile_file(folder, rx, rz))) == int(
            os.path.getmtime(region_file))
    except OSError:
        return False


def heights(folder, rx, rz):
    try:
        with open(os.path.join(folder, f"{rx}.{rz}.h"), "rb") as f:
            a = array.array("h")
            a.frombytes(zlib.decompress(f.read()))
            return a
    except (OSError, zlib.error):
        return None


class Job:
    """Uma tarefa em outro processo. poll() -> lista de resultados novos; done quando acaba."""

    def __init__(self, data):
        os.makedirs(CACHE, exist_ok=True)
        self.file = os.path.join(CACHE, f"tarefa-{os.getpid()}-{time.time_ns()}.json")
        util.write_json(self.file, data)
        self.at, self.done = 0, False
        if getattr(sys, "frozen", False):
            cmd, env = [sys.executable, "--mundo", self.file], dict(
                os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        else:
            main = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "main.py")
            cmd, env = [sys.executable, main, "--mundo", self.file], dict(os.environ)
        env["CHAORTIC_DATA"] = util.DATA
        flags = 0x08000000 | 0x00004000 if util.os_name() == "windows" else 0  # sem console, leve
        self.proc = subprocess.Popen(cmd, env=env, creationflags=flags,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)

    def poll(self):
        out = []
        ended = self.proc.poll() is not None
        try:
            with open(self.file + ".out", "rb") as f:
                f.seek(self.at)
                data = f.read()
            whole = data[:data.rfind(b"\n") + 1]
            self.at += len(whole)
            out = [json.loads(ln) for ln in whole.splitlines() if ln.strip()]
        except OSError:
            pass
        if ended and not self.done:
            self.done = True
            self.cancel()
        return out

    def cancel(self):
        for p in (self.file, self.file + ".out"):
            try:
                os.remove(p)
            except OSError:
                pass


def run(path):
    """O outro processo."""
    job = util.read_json(path) or {}
    out = open(path + ".out", "ab")

    def say(**k):
        out.write(json.dumps(k).encode() + b"\n")
        out.flush()

    def alive():
        return os.path.exists(path)
    try:
        if job.get("kind") == "map":
            _run_map(job, say, alive)
        elif job.get("kind") == "3d":
            from . import world3d
            world3d.run(job, say, alive)
        elif job.get("kind") == "find":
            _run_find(job, say, alive)
        say(end=True)
    except Exception as e:
        util.log_error()
        say(error=str(e))
    finally:
        out.close()
        if not alive():
            try:
                os.remove(path + ".out")
            except OSError:
                pass


def _run_map(job, say, alive):
    from PIL import Image
    folder, layer = job["folder"], job["layer"]
    os.makedirs(folder, exist_ok=True)
    colors = Colors([j for j in job["jars"] if j and os.path.isfile(j)])
    for rx, rz, src in job["regions"]:
        if not alive():
            return
        try:
            stamp = os.path.getmtime(src)
            rgb, hs = draw_region(src, colors, layer)
        except Exception:
            util.log_error()
            say(bad=[rx, rz])
            continue
        dst = tile_file(folder, rx, rz)
        with open(os.path.join(folder, f"{rx}.{rz}.h"), "wb") as f:
            f.write(zlib.compress(hs.tobytes(), 1))
        tmp = f"{dst}.{os.getpid()}.tmp"
        Image.frombytes("RGB", (512, 512), rgb).save(tmp, "PNG", compress_level=1)
        os.utime(tmp, (stamp, stamp))
        os.replace(tmp, dst)
        say(tile=[rx, rz])


# ------------------------------------------------------------------ procurar no mundo
def _texts(tag, out, depth=0):
    if depth > 40:
        return
    if tag.type == nbt.STRING:
        out.append(tag.value)
    elif tag.type == nbt.COMPOUND:
        for k, v in tag.value.items():
            out.append(k)
            _texts(v, out, depth + 1)
    elif tag.type == nbt.LIST:
        for v in tag.value:
            _texts(v, out, depth + 1)


def _count(tag, want):
    """Quantos itens com esse id há aqui dentro (caixas e bolsas também)."""
    n = 0
    if tag.type == nbt.COMPOUND:
        i = tag.get("id")
        c = tag.get("count") or tag.get("Count")
        if i is not None and i.type == nbt.STRING and want in i.value.lower() and (
                c is not None or tag.get("Slot") is not None):
            n += c.value if c is not None else 1
        n += sum(_count(v, want) for v in tag.value.values())
    elif tag.type == nbt.LIST and tag.elem in (nbt.COMPOUND, nbt.LIST):
        n += sum(_count(v, want) for v in tag.value)
    return n


def _run_find(job, say, alive):
    """Baús, placas, spawners, entidades e blocos que contêm o texto."""
    want = job["text"].strip().lower()
    raw_want = want.encode("utf-8")
    dims, mode = job["dims"], job["mode"]
    files = [(d, kind, p) for d, path in dims for kind in ("region", "entities")
             for p in sorted(glob.glob(os.path.join(glob.escape(path), kind, "r.*.mca")))]
    hits = 0
    for n, (dim, kind, p) in enumerate(files):
        if not alive():
            return
        say(progress=n / max(1, len(files)))
        r = world.Region(p)
        for i in list(r.chunks):
            try:
                raw = r.raw(i)
                if raw is None or raw_want not in raw.lower():
                    continue
                root = nbt.loads(raw)[1]
            except Exception:
                continue
            c = world.Chunk(root)
            if mode == "block":
                if kind != "region" or c.flat():
                    continue
                for sy in sorted(c.sections):
                    got = c.blocks(sy)
                    if not got:
                        continue
                    for pi, s in enumerate(got[0]):
                        nm = s[0]
                        if want in nm.lower():
                            ks = [k for k, v in enumerate(got[1]) if v == pi]
                            if ks:
                                cx, cz = c.pos()
                                k = ks[0]
                                say(hit={"dim": dim, "pos": [cx * 16 + (k & 15), sy * 16 +
                                                             (k >> 8), cz * 16 + (k >> 4 & 15)],
                                         "what": nm, "n": len(ks)})
                                hits += 1
            else:
                ents = root.get("Entities") or c.body.get("Entities")
                things = (c.block_entities() if kind == "region" else []) + (
                    ents.value if ents is not None else [])
                for e in things:
                    texts = []
                    _texts(e, texts)
                    if not any(want in t.lower() for t in texts):
                        continue
                    pos = [e[k].value for k in "xyz"] if e.get("x") is not None else \
                        [int(v.value // 1) for v in e["Pos"].value] if e.get("Pos") else None
                    if pos is None:
                        continue
                    say(hit={"dim": dim, "pos": pos, "what": e["id"].value if e.get("id") else "?",
                             "n": _count(e, want)})
                    hits += 1
            if hits >= 5000:
                say(full=True)
                return
