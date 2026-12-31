"""Vista 3D do mundo: blocos de verdade, com os modelos e as texturas do jogo, em isométrico.

A câmera olha na diagonal (1,1,1). Nessa direção cada bloco tapa exatamente outros blocos inteiros,
então dá para saber quem aparece só com contas de bits por camada (_visible) e desenhar, de trás
para a frente, uma figurinha pronta por bloco. Roda no processo à parte do worldmap."""
import array
import json
import math
import os
import re
import zipfile
from itertools import compress

from . import util, world
from . import worldmap as M

BG = (11, 22, 34)
HIDDEN = {"barrier", "light", "structure_void", "moving_piston", "void_air", "cave_air", "air",
          "end_portal_frame_eye"}
RENAMED = {"grass": "short_grass", "grass_path": "dirt_path", "sign": "oak_sign",
           "wall_sign": "oak_wall_sign", "chain": "iron_chain", "bed": "red_bed"}
WET_ALWAYS = {"bubble_column", "kelp", "kelp_plant", "seagrass", "tall_seagrass"}
# blocos que o jogo desenha por código (sem modelo no .jar): caixas simples, em 1/16 de bloco
BOXES = [(r"chest$", (1, 0, 1, 15, 14, 15)), (r"_bed$", (0, 3, 0, 16, 9, 16)),
         (r"shulker_box$", (0, 0, 0, 16, 16, 16)), (r"(_head|_skull)$", (4, 0, 4, 12, 8, 12)),
         (r"_wall_(hanging_)?sign$|_wall_banner$", (0, 4, 0, 16, 12, 2)),
         (r"_hanging_sign$", (1, 0, 7, 15, 10, 9)), (r"_sign$", (0, 8, 7, 16, 16, 9)),
         (r"_banner$", (1, 0, 7, 15, 16, 9)), (r"decorated_pot$", (1, 0, 1, 15, 16, 15)),
         (r"conduit$", (5, 5, 5, 11, 11, 11)), (r"golem_statue$", (4, 0, 4, 12, 14, 12)),
         (r"end_(portal|gateway)$", (0, 6, 0, 16, 12, 16))]
SS = 4                          # cada figurinha é feita 4x maior e reduzida


def _corners(face, x0, y0, z0, x1, y1, z1):
    """Cantos na ordem da textura: cima-esquerda, baixo-esquerda, baixo-direita, cima-direita."""
    return {"up": ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)),
            "down": ((x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)),
            "south": ((x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1)),
            "north": ((x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0)),
            "west": ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
            "east": ((x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0))}[face]


def _uv(face, x0, y0, z0, x1, y1, z1):
    return {"up": (x0, z0, x1, z1), "down": (x0, 16 - z1, x1, 16 - z0),
            "south": (x0, 16 - y1, x1, 16 - y0), "north": (16 - x1, 16 - y1, 16 - x0, 16 - y0),
            "west": (z0, 16 - y1, z1, 16 - y0), "east": (16 - z1, 16 - y1, 16 - z0, 16 - y0)}[face]


class Pack:
    """Estados, modelos e texturas dos .jar (jogo e mods)."""

    def __init__(self, jars):
        self.where, self.tex, self.models, self.blockstates = {}, {}, {}, {}
        for j in jars:
            try:
                z = zipfile.ZipFile(j)
            except (OSError, zipfile.BadZipFile):
                continue
            for n in z.namelist():
                if n.startswith("assets/") and n.endswith((".json", ".png")) and (
                        "/blockstates/" in n or "/models/" in n or "/textures/" in n):
                    self.where.setdefault(n, z)

    def _json(self, path):
        z = self.where.get(path)
        if z is None:
            return None
        try:
            d = json.loads(z.read(path).decode("utf-8-sig"))
            return d if isinstance(d, dict) else None
        except (ValueError, OSError, zipfile.BadZipFile):
            return None

    @staticmethod
    def _split(ref):
        ns, s, p = ref.partition(":")
        return (ns, p) if s else ("minecraft", ns)

    def texture(self, ref):
        """Imagem RGBA (só o primeiro quadro das animadas) ou None."""
        if ref not in self.tex:
            from PIL import Image
            ns, p = self._split(ref)
            n, im = f"assets/{ns}/textures/{p}.png", None
            if n in self.where:
                try:
                    im = Image.open(self.where[n].open(n)).convert("RGBA")
                    if im.height > im.width:
                        im = im.crop((0, 0, im.width, im.width))
                except Exception:
                    im = None
            self.tex[ref] = im
        return self.tex[ref]

    def model(self, ref):
        """(elementos, texturas) com os pais já juntados."""
        if ref not in self.models:
            elements, tex, at, seen = None, {}, ref, set()
            while at and at not in seen:
                seen.add(at)
                ns, p = self._split(at)
                d = self._json(f"assets/{ns}/models/{p}.json")
                if d is None:
                    break
                for k, v in (d.get("textures") or {}).items():
                    tex.setdefault(k, v.get("sprite") if isinstance(v, dict) else v)
                if elements is None and isinstance(d.get("elements"), list):
                    elements = d["elements"]
                at = d.get("parent")
            self.models[ref] = elements or [], tex
        return self.models[ref]

    @staticmethod
    def _when(w, props):
        if "OR" in w:
            return any(Pack._when(x, props) for x in w["OR"])
        if "AND" in w:
            return all(Pack._when(x, props) for x in w["AND"])
        return all(props.get(k, "") in str(v).lower().split("|") for k, v in w.items())

    def parts(self, name, props):
        """[[variante, ...], ...]: uma lista de opções por parte do bloco."""
        ns, b = self._split(name)
        d = self.blockstates.get(name)
        if d is None:
            d = self._json(f"assets/{ns}/blockstates/{b}.json") or {}
            self.blockstates[name] = d
        out = []
        if isinstance(d.get("multipart"), list):
            for p in d["multipart"]:
                if not p.get("when") or self._when(p["when"], props):
                    out.append(p.get("apply"))
        elif isinstance(d.get("variants"), dict):
            best, score = None, -1
            for k, v in d["variants"].items():
                want = [x.split("=", 1) for x in k.split(",") if "=" in x]
                hit = sum(props.get(a) == c for a, c in want)
                if any(a in props and props[a] != c for a, c in want):
                    continue
                if hit > score:
                    best, score = v, hit
            out.append(best)
        return [p if isinstance(p, list) else [p] for p in out if p]


def _rot_element(p, r):
    """Rotação do elemento do modelo (as plantas em X usam 45 graus)."""
    if not r:
        return p
    o = r.get("origin", (8, 8, 8))
    turns = [(r["axis"], r.get("angle", 0))] if "axis" in r else [
        (a, r[a]) for a in "xyz" if r.get(a)]
    for axis, ang in turns:
        t = math.radians(ang)
        c, s = math.cos(t), math.sin(t)
        x, y, z = (p[i] - o[i] for i in range(3))
        k = 1 / max(abs(c), abs(s)) if r.get("rescale") else 1
        if axis == "x":
            y, z = (y * c - z * s) * k, (y * s + z * c) * k
        elif axis == "y":
            x, z = (x * c + z * s) * k, (z * c - x * s) * k
        else:
            x, y = (x * c - y * s) * k, (x * s + y * c) * k
        p = x + o[0], y + o[1], z + o[2]
    return p


def _quarter(p, xr, yr, turn):
    x, y, z = p[0] - 8, p[1] - 8, p[2] - 8
    for _ in range(int(xr) // 90 % 4):
        y, z = z, -y
    for _ in range(int(yr) // 90 % 4):
        x, z = -z, x
    for _ in range(turn):
        x, z = z, -x
    return x + 8, y + 8, z + 8


class Block:
    """O que se sabe de um estado: tipo (tapa? água?) e as faces de cada variante."""
    __slots__ = ("name", "id", "props", "opaque", "water", "lava", "clear", "quads", "tint",
                 "leaves", "level", "drawn")


class Art:
    """Transforma estados em figurinhas."""

    def __init__(self, pack, colors, turn, u):
        self.pack, self.colors, self.turn, self.u = pack, colors, turn, u
        self.memo = {}

    # -------------------------------------------------------------- estado -> faces
    def block(self, name, props):
        ns, _, b = name.partition(":")
        if not _:
            ns, b = "minecraft", ns
        b = RENAMED.get(b, b)
        k = Block()
        k.name, k.id, k.props = f"{ns}:{b}", b, props
        k.water = b == "water" or b in WET_ALWAYS or props.get("waterlogged") == "true"
        k.lava = b == "lava"
        k.leaves = b.endswith("_leaves")
        k.level = int(props.get("level", 0)) if b in ("water", "lava") and str(
            props.get("level", 0)).isdigit() else 0
        k.tint = None
        k.quads = [[]]
        if b not in ("water", "lava", "bubble_column"):
            k.quads = self._variants(k)
            if any(q[3] for v in k.quads for q in v):
                k.tint = self._tint_kind(b)
        k.opaque = not k.lava and self._is_cube(k.quads[0], k.leaves)
        k.drawn = bool(k.quads[0])
        k.clear = not k.opaque and ("glass" in b or b in ("ice", "slime_block", "honey_block",
                                                          "frosted_ice")) and "pane" not in b
        return k

    @staticmethod
    def _tint_kind(b):
        if b == "redstone_wire":
            return "wire"
        if b.endswith("_leaves"):
            return {"spruce_leaves": 0x619961, "birch_leaves": 0x80A755}.get(b, "leaves")
        if b == "vine":
            return "leaves"
        if b in ("melon_stem", "pumpkin_stem", "attached_melon_stem", "attached_pumpkin_stem"):
            return 0x9CB82C
        if b == "lily_pad":
            return 0x208030
        return "water" if "cauldron" in b else "grass"

    def _variants(self, k):
        parts = self.pack.parts(k.name, k.props)
        n = min(4, max((len(p) for p in parts), default=1))
        out = []
        for i in range(n):
            quads = []
            for p in parts:
                quads += self._model(p[i % len(p)])
            if not quads:
                break
            out.append(quads)
        return out or [self._fallback(k)]

    def _fallback(self, k):
        c = self.colors.get(k.name, "minecraft:plains")
        for rx, b in BOXES:
            if re.search(rx, k.id):
                box = b
                break
        else:
            if k.name in self.pack.blockstates and self.pack.blockstates[k.name]:
                return []                               # existe e não tem forma (ex.: portal)
            box = (0, 0, 0, 16, 16, 16)
        yr = {"south": 0, "west": 90, "north": 180, "east": 270}.get(k.props.get("facing"), 0)
        return self._box(box, f"#{c:06x}", yr)

    def _box(self, box, tex, yr=0, tint=False):
        out = []
        for f in ("up", "south", "east", "north", "west", "down"):
            ps = [_quarter(p, 0, yr, self.turn) for p in _corners(f, *box)]
            self._add(out, ps, tex, (0, 0, 16, 16) if tex[0] == "#" else _uv(f, *box), 0, tint,
                      True)
        return out

    def _model(self, v):
        if not isinstance(v, dict) or not isinstance(v.get("model"), str):
            return []
        elements, tex = self.pack.model(v["model"])
        out = []
        for e in elements:
            try:
                box = *map(float, e["from"]), *map(float, e["to"])
                for name, f in e.get("faces", {}).items():
                    ref, seen = f.get("texture", ""), 0
                    while isinstance(ref, str) and seen < 8 and (ref[:1] == "#" or ref in tex):
                        ref, seen = tex.get(ref.lstrip("#")), seen + 1
                    if not isinstance(ref, str) or self.pack.texture(ref) is None:
                        continue
                    ps = [_quarter(_rot_element(p, e.get("rotation")), v.get("x", 0),
                                   v.get("y", 0), self.turn) for p in _corners(name, *box)]
                    self._add(out, ps, ref, f.get("uv") or _uv(name, *box), f.get("rotation", 0),
                              f.get("tintindex", -1) >= 0, e.get("shade", True))
            except (KeyError, TypeError, ValueError):
                continue
        return out

    @staticmethod
    def _add(out, ps, tex, uv, rot, tint, shade):
        """Guarda a face se ela está virada para a câmera."""
        a = [ps[1][i] - ps[0][i] for i in range(3)]
        b = [ps[3][i] - ps[0][i] for i in range(3)]
        n = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        size = math.sqrt(sum(v * v for v in n))
        if size < 1e-6 or sum(n) / size < 1e-3:
            return
        ny, nz, nx = n[1] / size, n[2] / size, n[0] / size
        light = nx * nx * .6 + nz * nz * .8 + ny * ny if shade else 1
        side = 0 if ny > .9 else 1 if nz > .9 else 2 if nx > .9 else 3
        out.append((ps, tex, (tuple(uv), int(rot) // 90 % 4), tint, round(light, 3), side))

    def _is_cube(self, quads, leaves):
        """As três faces visíveis fecham o cubo inteiro, sem furos?"""
        got = set()
        for ps, tex, _uvr, _t, _l, side in quads:
            if side == 3:
                continue
            axis = (1, 2, 0)[side]
            if any(abs(p[axis] - 16) > .01 for p in ps) or any(
                    min(p[i] for p in ps) > .01 or max(p[i] for p in ps) < 15.99
                    for i in range(3) if i != axis):
                continue
            if leaves or tex[0] == "#" or self.pack.texture(tex).getextrema()[3][0] == 255:
                got.add(side)
        return len(got) == 3

    # -------------------------------------------------------------- figurinha
    def sprite(self, quads, tint, dim, wet, leaves=False, faces=7):
        """(imagem, dx, dy) a partir da ponta de cima do cubo. dim: 0..2 sombra; wet: 0..3 fundo."""
        from PIL import Image
        u, k = self.u, self.u * SS / 16
        size = 4 * self.u * SS
        ox, oy = size // 2, self.u * SS             # onde fica o canto (0,16,0)
        big = Image.new("RGBA", (size, size))
        order = sorted((q for q in quads if q[5] == 3 or faces >> q[5] & 1),
                       key=lambda q: sum(map(sum, q[0])))
        for ps, tex, (uv, rot), tinted, light, _side in order:
            if tex[0] == "#":
                src = Image.new("RGBA", (4, 4), tex + "ff")
            else:
                src = self.pack.texture(tex)
                s = src.width / 16
                u0, u1 = sorted((uv[0], uv[2]))
                v0, v1 = sorted((uv[1], uv[3]))
                a, b = int(max(0, u0) * s), int(max(0, v0) * s)
                src = src.crop((a, b, max(a + 1, min(src.width, math.ceil(u1 * s))),
                                max(b + 1, min(src.height, math.ceil(v1 * s)))))
                if uv[0] > uv[2]:
                    src = src.transpose(Image.FLIP_LEFT_RIGHT)
                if uv[1] > uv[3]:
                    src = src.transpose(Image.FLIP_TOP_BOTTOM)
                if rot:
                    src = src.transpose((None, Image.ROTATE_270, Image.ROTATE_180,
                                         Image.ROTATE_90)[rot])
            mul = [light * (1.14, .98, .7)[dim]] * 3
            if tinted and tint is not None:
                mul = [m * (tint >> sh & 255) / 255 for m, sh in zip(mul, (16, 8, 0))]
            if wet:
                f = (0, .8, .55, .35)[wet]
                mul = [mul[0] * f * .7, mul[1] * f * .85, mul[2] * f]
            r, g, b, al = src.split()
            if leaves:                              # folhas sem furos, com o fundo mais escuro
                hole = al.point(lambda v: 255 if v < 128 else 0)
                for ch in (r, g, b):
                    px = [v for v, h in zip(ch.getdata(), hole.getdata()) if not h] or [90]
                    ch.paste(int(sum(px) / len(px) * .6), mask=hole)
                al = Image.new("L", src.size, 255)
            src = Image.merge("RGBA", [c.point(lambda v, m=m: min(255, int(v * m)))
                                       for c, m in zip((r, g, b), mul)] + [al])
            pts = [((x - z) * k + ox, (x + z) * k / 2 + (16 - y) * k + oy) for x, y, z in ps]
            (px, py), (vx, vy), (ux, uy) = pts[0], pts[1], pts[3]
            ux, uy, vx, vy = ux - px, uy - py, vx - px, vy - py
            det = ux * vy - uy * vx
            if abs(det) < 1e-6:
                continue
            w, h = src.size
            co = (vy * w / det, -vx * w / det, (vx * py - vy * px) * w / det,
                  -uy * h / det, ux * h / det, (uy * px - ux * py) * h / det)
            big.alpha_composite(src.transform((size, size), Image.AFFINE, co, Image.NEAREST))
        if big.getbbox() is None:
            return None
        top = big.getextrema()[3][1]
        im = big.convert("RGBa").resize((size // SS, size // SS), Image.BOX).convert("RGBA")
        # borda firme: sem isso ficariam riscos entre um bloco e outro
        al = im.getchannel("A")
        solid = al.point(lambda v: top if v >= top * .34 else 0)
        im.putalpha(solid if top < 250 else
                    al.point(lambda v: 255 if v >= 86 else 0))
        box = im.getbbox()
        if box is None:
            return None
        return im.crop(box), box[0] - 2 * u, box[1] - u

    def get(self, k, i, variant, tint, dim, wet, faces):
        key = i, variant, tint, dim, wet, faces
        if key not in self.memo:
            self.memo[key] = self.sprite(k.quads[variant], tint, dim, wet, k.leaves, faces)
        return self.memo[key]

    def fluid(self, lava, level, full, tint, dim, faces):
        key = "lava" if lava else "water", level, full, tint, dim, faces
        if key not in self.memo:
            h = 16 if full or level >= 8 else (8 - level) / 9 * 16
            tex = "minecraft:block/lava_still" if lava else "minecraft:block/water_still"
            if self.pack.texture(tex) is None:
                tex = "#d96415" if lava else "#3f76e4"
            self.memo[key] = self.sprite(self._box((0, 0, 0, 16, h, 16), tex, tint=not lava),
                                         None if tex[0] == "#" else tint, 0 if lava else dim, 0,
                                         faces=faces)
        return self.memo[key]


# ------------------------------------------------------------------ leitura
def _states(c, sy):
    """(paleta [(nome, props)], 4096 índices ou None se for um bloco só) ou None."""
    g = c.secs.get(sy)
    if g is None:
        return None
    b = c.b
    if b"Blocks" in g:
        at = g[b"Blocks"][1] + 4
        raw = b[at:at + 4096]
        used = sorted(set(raw))
        pos = {v: n for n, v in enumerate(used)}
        return [(M.OLD_IDS.get(v, "stone") if v else "air", {}) for v in used], [
            pos[v] for v in raw]
    if b"block_states" in g:
        q = M._fields(b, g[b"block_states"][1], {b"palette", b"data"})
        pal, data = q.get(b"palette"), q.get(b"data")
    else:
        pal, data = g.get(b"Palette"), g.get(b"BlockStates")
    if not pal:
        return None
    names = [world.state(t) for t in M._tag(b, pal).value]
    if not data or len(names) == 1:
        return names, None
    bits = max(4, (len(names) - 1).bit_length())
    return names, world.unpack_longs(M._longs(b, data), 4096, bits, c.spanning)


def _tops(c, layer):
    """Altura do chão em alguns pontos do chunk (para saber até onde vale mostrar)."""
    hm = c.hm.get(b"OCEAN_FLOOR") or c.hm.get(b"WORLD_SURFACE")
    if hm and layer is None:
        return [c.min_y + v - 1 for v in hm[::5] if v > 0]
    top = max(c.secs, default=0) * 16 + 15
    got = [c.down(x, z, top if layer is None else min(top, layer), layer is not None)
           for x in range(1, 16, 5) for z in range(1, 16, 5)]
    return [y for y in got if y is not None]


# ------------------------------------------------------------------ quem aparece
def _visible(opaque, there, n, S, ys):
    """{y: bytes 0/1 por casa}. Um byte por casa num inteiro gigante: a camada toda de uma vez.

    Cada bloco aparece como 6 triângulos; o raio de cada um passa, em direção à câmera, por um
    vizinho, pelo vizinho do vizinho e pelo bloco da diagonal, e assim por diante."""
    X, Z = 8, 8 * S
    full = int.from_bytes(b"\1" * n, "little")
    # a coluna e a linha que sobram na borda ficam sempre vazias (senão um lado taparia o outro)
    inside = int.from_bytes((b"\1" * (S - 1) + b"\0") * (n // S - 1) + bytes(S), "little")
    hid = [0] * 6
    above = 0
    out = {}
    for y in reversed(ys):
        o = opaque[y]
        ox, oz, oy = o >> X, o >> Z, above
        oxz, oxy, ozy = o >> (X + Z), above >> X, above >> Z
        diag = above >> (X + Z)
        new = []
        for i, (a, b) in enumerate(((ox, oxy), (ox, oxz), (oz, oxz), (oz, ozy), (oy, oxy),
                                    (oy, ozy))):
            new.append((a | b | diag | hid[i] >> (X + Z)) & inside)
        hid = new
        every = hid[0] & hid[1] & hid[2] & hid[3] & hid[4] & hid[5]
        out[y] = (there[y] & (full ^ (every & full))).to_bytes(n, "little")
        above = o
    return out


def render(region_dir, x0, z0, x1, z1, turn, jars, layer=None, ymax=None, depth=12, say=None,
           alive=lambda: True, u=None):
    """Imagem da área, ou None se nada foi gerado ali."""
    from PIL import Image, ImageChops, ImageFilter
    say = say or (lambda **k: None)
    w, d = x1 - x0, z1 - z0
    # 1) chunks
    chunks, regs, tops = {}, {}, []
    for cz in range(z0 >> 4, (z1 - 1 >> 4) + 1):
        if not alive():
            return None
        for cx in range(x0 >> 4, (x1 - 1 >> 4) + 1):
            rk = cx >> 5, cz >> 5
            if rk not in regs:
                regs[rk] = world.Region(os.path.join(region_dir, f"r.{rk[0]}.{rk[1]}.mca"))
            i = (cz & 31) * 32 + (cx & 31)
            if i not in regs[rk].chunks:
                continue
            try:
                c = M.FastChunk(regs[rk].raw(i))
            except Exception:
                continue
            if c.ready:
                chunks[cx, cz] = c
                tops += _tops(c, layer)
    if not chunks:
        return None
    tops.sort()
    cap = min([v for v in (layer, ymax) if v is not None], default=None)
    lo = (tops[len(tops) // 50] if tops else 0) - depth
    if cap is not None:
        lo = min(lo, cap - depth)
    floor_y = min(min(c.secs) for c in chunks.values()) * 16
    lo = max(lo, floor_y)
    # 2) camadas (já giradas)
    W2, D2 = (d, w) if turn % 2 else (w, d)
    S = W2 + 1
    n = S * (D2 + 1)
    if u is None:
        u = 16 if max(w, d) <= 128 else 8
    colors = M.Colors(jars)
    art = Art(Pack(jars), colors, turn, u)
    ids, blocks, layers = {}, [None], {}
    empty = array.array("H", bytes(2 * n))

    def number(name, props):
        key = name, tuple(sorted(props.items()))
        if key not in ids:
            ids[key] = 0
            if name.rpartition(":")[2] not in HIDDEN:
                k = art.block(name, props)
                if k.drawn or k.water or k.lava:
                    ids[key] = len(blocks)
                    blocks.append(k)
        return ids[key]
    done = 0
    for (cx, cz), c in chunks.items():
        if not alive():
            return None
        done += 1
        if done % 16 == 0:
            say(progress=.05 + .55 * done / len(chunks))
        bx, bz = cx * 16 - x0, cz * 16 - z0
        xa, xb = max(0, -bx), min(16, w - bx)
        for sy in c.secs:
            if sy * 16 + 15 < lo or cap is not None and sy * 16 > cap:
                continue
            try:
                got = _states(c, sy)
            except Exception:
                continue
            if got is None:
                continue
            pal = [number(*s) for s in got[0]]
            if not any(pal):
                continue
            data = array.array("H", [pal[0]]) * 4096 if got[1] is None else array.array(
                "H", [pal[v] if v < len(pal) else 0 for v in got[1]])
            for yy in range(16):
                y = sy * 16 + yy
                if y < lo or cap is not None and y > cap:
                    continue
                lay = layers.get(y)
                if lay is None:
                    lay = layers[y] = empty[:]
                for zz in range(max(0, -bz), min(16, d - bz)):
                    at = yy << 8 | zz << 4
                    x, z = bx + xa, bz + zz
                    if turn == 0:
                        i, step = x + z * S, 1
                    elif turn == 1:
                        i, step = z + (w - 1 - x) * S, -S
                    elif turn == 2:
                        i, step = (w - 1 - x) + (d - 1 - z) * S, -1
                    else:
                        i, step = (d - 1 - z) + x * S, S
                    end = i + step * (xb - xa)
                    lay[slice(i, end if end >= 0 else None, step)] = data[at + xa:at + xb]
    used = [y for y in layers if any(layers[y])]
    if not used:
        return None
    ys = list(range(min(used), max(used) + 1))
    # 3) quem aparece
    is_op = bytes(1 if k and k.opaque else 0 for k in blocks)
    is_wa = bytes(1 if k and k.water else 0 for k in blocks)
    is_on = bytes(1 if k else 0 for k in blocks)

    def bits(lay, table):
        return int.from_bytes(bytes(map(table.__getitem__, lay)), "little")
    opaque, there, water = {}, {}, {}
    for y in ys:
        lay = layers.setdefault(y, empty)
        opaque[y], there[y], water[y] = bits(lay, is_op), bits(lay, is_on), bits(lay, is_wa)
    vis = _visible(opaque, there, n, S, ys)
    # luz: coberto por cima = mais escuro; encostado num bloco mais alto = um pouco mais escuro
    full = int.from_bytes(b"\1" * n, "little")
    shade, under, roof, sea = {}, {}, 0, 0
    zero = bytes(n)
    for y in reversed(ys):
        up = opaque.get(y + 1, 0)
        roof |= up
        sea |= water.get(y + 1, 0)
        near = (up << 8 | up << 8 * S) & full
        shade[y] = (near | roof * 2).to_bytes(n, "little") if roof or near else zero
        under[y] = (sea + water.get(y + 6, 0) + water.get(y + 15, 0)).to_bytes(n, "little") \
            if sea else zero
    say(progress=.65)
    # 4) cor dos biomas por coluna, com transição suave como no jogo
    ref = tops[len(tops) // 2] if tops else 64
    maps = [Image.new("RGB", (w, d), tuple(t >> s & 255 for s in (16, 8, 0)))
            for t in (0x8EB971, 0x71A74D, 0x3F76E4)]
    for (cx, cz), c in chunks.items():
        surf = c.hm.get(b"WORLD_SURFACE")
        for qz in range(0, 16, 4):
            for qx in range(0, 16, 4):
                y = c.min_y + surf[(qz + 1) * 16 + qx + 1] - 1 if surf and layer is None else ref
                bio = c.biome(qx, y, qz)
                p = cx * 16 + qx - x0, cz * 16 + qz - z0
                for m, im in enumerate(maps):
                    t = M.tint(bio, m)
                    im.paste((t >> 16, t >> 8 & 255, t & 255), (*p, p[0] + 4, p[1] + 4))
    tints = []
    for im in maps:
        im = im.filter(ImageFilter.BoxBlur(3))
        if turn:
            im = im.transpose((None, Image.ROTATE_90, Image.ROTATE_180, Image.ROTATE_270)[turn])
        px = im.load()
        tints.append([((px[x, z][0] & 0xFC) << 16 | (px[x, z][1] & 0xFC) << 8 | px[x, z][2] & 0xFC)
                      if x < W2 and z < D2 else 0 for z in range(D2 + 1) for x in range(S)])
    which = {"grass": tints[0], "leaves": tints[1], "water": tints[2]}
    # 5) pintar de trás para a frente
    lo, hi = ys[0], ys[-1]
    img = Image.new("RGB", ((W2 + D2) * u, (W2 + D2) * u // 2 + (hi - lo + 1) * u + 2 * u), BG)
    paste, cells = img.paste, range(n)
    half = u // 2
    nothing = array.array("H", bytes(2 * n))
    for step, y in enumerate(ys):
        if step % 8 == 0:
            if not alive():
                return None
            say(progress=.65 + .33 * step / len(ys))
        lay, sh, un = layers[y], shade[y], under[y]
        up = layers.get(y + 1, nothing)
        base = (hi - y) * u + u
        for i in compress(cells, vis[y]):
            t = lay[i]
            k = blocks[t]
            z, x = divmod(i, S)
            px, py = (x - z + D2) * u, (x + z) * half + base
            s = sh[i]
            edge = x == W2 - 1 or z == D2 - 1
            dim = 0 if edge and s > 1 else 2 if s > 1 else s
            if k.drawn:
                faces = 7
                if k.clear:                             # vidro com vidro: sem a parede do meio
                    faces = (up[i] != t) | (z == D2 - 1 or lay[i + S] != t) << 1 | (
                        x == W2 - 1 or lay[i + 1] != t) << 2
                c = k.tint
                if c is not None and c.__class__ is str:
                    if c == "wire":
                        c = 0x4B0000 + (int(k.props.get("power", 0)) * 12 << 16)
                    else:
                        c = which[c][i]
                v = len(k.quads)
                got = art.get(k, t, (x * 7 + y * 13 + z * 31 >> 1) % v if v > 1 else 0, c, dim,
                              un[i], faces) if faces else None
                if got:
                    paste(got[0], (px + got[1], py + got[2]), got[0])
            if k.water or k.lava:
                same = is_wa if k.water else None

                def fluid(j):
                    return same[j] if same else j and blocks[j].lava
                a = fluid(up[i])
                faces = (not a) | (z == D2 - 1 or not fluid(lay[i + S])) << 1 | (
                    x == W2 - 1 or not fluid(lay[i + 1])) << 2
                if faces:
                    got = art.fluid(k.lava, k.level, bool(a), None if k.lava else tints[2][i],
                                    0 if edge else dim, faces)
                    if got:
                        paste(got[0], (px + got[1], py + got[2]), got[0])
    box = ImageChops.difference(img, Image.new("RGB", img.size, BG)).getbbox()
    return img.crop(box) if box else None


def run(job, say, alive):
    """Tarefa "3d" do worldmap.Job: salva a imagem em job['out']."""
    im = render(job["regions"], *job["box"], job["turn"],
                [j for j in job["jars"] if j and os.path.isfile(j)], job.get("layer"),
                job.get("ymax"), job.get("depth", 12), say, alive)
    if not alive():
        return
    if im is None:
        say(empty=True)
        return
    im.save(job["out"], "PNG", compress_level=1)
    if alive():
        say(image=job["out"])
    else:                                               # desistiram enquanto gravava
        os.remove(job["out"])
