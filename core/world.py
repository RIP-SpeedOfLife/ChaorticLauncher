"""Mundos do Minecraft no disco: dimensões, arquivos de região (.mca), chunks e edição.

Serve para singleplayer e servidores, do 1.2 (Anvil) até as versões 26.x. Toda edição guarda
antes uma cópia dos arquivos em dados/lixeira/mundos/<hora>/ e pode ser desfeita (undo)."""
import gzip
import os
import random
import shutil
import struct
import time
import zlib

from . import datapack, instances, nbt, server, util

TRASH = os.path.join(util.DATA, "lixeira", "mundos")
SECTOR = 4096
AIR = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:light",
       "minecraft:barrier", "minecraft:structure_void"}
DIM_NAMES = {"minecraft:overworld": "Mundo normal", "minecraft:the_nether": "Nether",
             "minecraft:the_end": "The End"}


class WorldError(Exception):
    """Mensagem pronta para o usuário."""


# ------------------------------------------------------------------ quais mundos existem
def list_worlds():
    """Mundos de todas as instâncias (singleplayer) e de todos os servidores."""
    out, seen = [], set()

    def add(path, kind, owner, mc):
        key = os.path.normcase(os.path.realpath(path))
        lvl = os.path.join(path, "level.dat")
        if key in seen or not os.path.isfile(lvl):
            return
        seen.add(key)
        out.append({"path": path, "name": os.path.basename(path.rstrip("\\/")), "kind": kind,
                    "owner": owner, "mc": mc, "mtime": os.path.getmtime(lvl)})
    for cfg in instances.list_instances():
        saves = os.path.join(instances.game_dir(cfg["name"]), "saves")
        for w in instances.list_worlds(cfg["name"]):
            add(os.path.join(saves, w), "single", cfg["name"], cfg.get("mc_version"))
    for cfg in server.list_servers():
        add(server.world_dir(cfg), "server", cfg["name"], cfg.get("mc_version"))
    return sorted(out, key=lambda w: -w["mtime"])


def is_open(world, running_servers=()):
    """Motivo (texto) para não gravar agora, ou None."""
    if world["kind"] == "server" and world["owner"] in running_servers:
        return "O servidor está ligado. Pare o servidor para editar este mundo."
    if datapack.world_open(world["path"]):
        return "Este mundo está aberto no jogo. Saia do mundo para editar."
    return None


def dimensions(world_path):
    """[{id, label, path}] — path é a pasta que tem 'region'."""
    out, seen = [], set()

    def add(did, path):
        if did not in seen and os.path.isdir(os.path.join(path, "region")):
            seen.add(did)
            out.append({"id": did, "label": DIM_NAMES.get(did, did), "path": path})
    root = os.path.join(world_path, "dimensions")
    for name in ("overworld", "the_nether", "the_end"):          # 26.x
        add(f"minecraft:{name}", os.path.join(root, "minecraft", name))
    add("minecraft:overworld", world_path)
    # Paper/Spigot separam as dimensões em pastas vizinhas (mundo_nether/DIM-1)
    for did, sub, suffix in (("minecraft:the_nether", "DIM-1", "_nether"),
                             ("minecraft:the_end", "DIM1", "_the_end")):
        add(did, os.path.join(world_path, sub))
        add(did, os.path.join(world_path + suffix, sub))
    if os.path.isdir(root):
        for d, subs, _files in os.walk(root):
            if "region" in subs:
                rel = os.path.relpath(d, root).replace(os.sep, "/").split("/", 1)
                if len(rel) == 2:
                    add(f"{rel[0]}:{rel[1]}", d)
                subs[:] = []
    return out


# ------------------------------------------------------------------ arquivos de região
def region_path(dim_path, rx, rz, kind="region"):
    return os.path.join(dim_path, kind, f"r.{rx}.{rz}.mca")


def regions(dim_path):
    """{(rx, rz): caminho} das regiões que existem (arquivos vazios ficam de fora)."""
    out, d = {}, os.path.join(dim_path, "region")
    try:
        for e in os.scandir(d):
            p = e.name.split(".")
            if len(p) == 4 and p[0] == "r" and p[3] == "mca" and e.stat().st_size >= 8192:
                try:
                    out[int(p[1]), int(p[2])] = e.path
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def unpack_chunk(comp, body):
    if comp == 2:
        return zlib.decompress(body)
    if comp == 1:
        return gzip.decompress(body)
    if comp == 3:
        return body
    raise WorldError("Este mundo usa uma compressão que o launcher não lê (LZ4).")


class Region:
    """Um .mca inteiro na memória. chunks: índice -> (hora, compressão+dados), sem mexer no que
    não foi mudado."""

    def __init__(self, path):
        self.path = path
        self.chunks = {}
        b = b""
        if os.path.isfile(path):
            with open(path, "rb") as f:
                b = f.read()
        if len(b) < 2 * SECTOR:
            return
        for i in range(1024):
            off = int.from_bytes(b[i * 4:i * 4 + 3], "big") * SECTOR
            if off < 2 * SECTOR or off + 5 > len(b):
                continue
            n = int.from_bytes(b[off:off + 4], "big")
            if n < 1 or off + 4 + n > len(b):
                continue                               # cortado: o jogo também ignora
            stamp = int.from_bytes(b[SECTOR + i * 4:SECTOR + i * 4 + 4], "big")
            self.chunks[i] = (stamp, b[off + 4:off + 4 + n])

    def _mcc(self, i):
        rx, rz = (int(v) for v in os.path.basename(self.path).split(".")[1:3])
        return os.path.join(os.path.dirname(self.path),
                            f"c.{rx * 32 + i % 32}.{rz * 32 + i // 32}.mcc")

    def raw(self, i):
        """bytes do NBT do chunk, ou None."""
        got = self.chunks.get(i)
        if not got:
            return None
        body = got[1]
        if body[0] & 128:                              # grande demais: fica num .mcc ao lado
            try:
                with open(self._mcc(i), "rb") as f:
                    return unpack_chunk(body[0] & 127, f.read())
            except OSError:
                return None
        return unpack_chunk(body[0], body[1:])

    def get(self, i):
        raw = self.raw(i)
        return nbt.loads(raw)[1] if raw else None

    def set(self, i, tag):
        body = b"\x02" + zlib.compress(nbt.dumps(tag))
        if len(body) + 4 > 255 * SECTOR:
            with open(self._mcc(i), "wb") as f:
                f.write(body[1:])
            body = bytes([2 | 128])
        self.chunks[i] = (int(time.time()), body)

    def save(self):
        head, stamps, data = bytearray(SECTOR), bytearray(SECTOR), bytearray()
        at = 2
        for i, (stamp, body) in sorted(self.chunks.items()):
            blob = struct.pack(">I", len(body)) + body
            n = -(-len(blob) // SECTOR)
            head[i * 4:i * 4 + 4] = at.to_bytes(3, "big") + bytes([n])
            stamps[i * 4:i * 4 + 4] = (stamp & 0xFFFFFFFF).to_bytes(4, "big")
            data += blob + bytes(n * SECTOR - len(blob))
            at += n
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(head + stamps + data)
        os.replace(tmp, self.path)


# ------------------------------------------------------------------ blocos de um chunk
def _bits(n, least):
    return max(least, (n - 1).bit_length())


def unpack_longs(longs, count, bits, spanning):
    """spanning: até o 1.15 um valor podia ficar dividido entre dois longs."""
    mask, out = (1 << bits) - 1, []
    if spanning:
        big = 0
        for k, v in enumerate(longs):
            big |= (v & 0xFFFFFFFFFFFFFFFF) << (64 * k)
        raw = big.to_bytes(len(longs) * 8 + 8, "little")
        for i in range(count):
            b = i * bits
            out.append(int.from_bytes(raw[b >> 3:(b >> 3) + 4], "little") >> (b & 7) & mask)
        return out
    per = 64 // bits
    for v in longs:
        v &= 0xFFFFFFFFFFFFFFFF
        for _ in range(per):
            out.append(v & mask)
            v >>= bits
    return out[:count]


def pack_longs(values, bits, spanning):
    out = []
    if spanning:
        big = 0
        for i in range(0, len(values), 64):            # em blocos: um inteiro só seria lento
            part = 0
            for j, v in enumerate(values[i:i + 64]):
                part |= v << (j * bits)
            for k in range(bits):
                out.append(part >> (64 * k) & 0xFFFFFFFFFFFFFFFF)
        del big
    else:
        per = 64 // bits
        for i in range(0, len(values), per):
            w = 0
            for j, v in enumerate(values[i:i + per]):
                w |= v << (j * bits)
            out.append(w)
    return [v - (1 << 64) if v >> 63 else v for v in out]


def state(tag):
    """Bloco da paleta -> (nome, {propriedade: valor}). Até a 26.2 é {Name, Properties}; na 26.3
    é só o texto 'minecraft:stone' ou {id, properties}, e numa lista misturada o texto vem
    embrulhado em {"": texto}."""
    if tag.type == nbt.STRING:
        return tag.value, {}
    if tag.type != nbt.COMPOUND:
        return "minecraft:air", {}
    if tag.get("") is not None:
        return state(tag[""])
    n = tag.get("Name") or tag.get("id")
    p = tag.get("Properties") or tag.get("properties")
    return (n.value if n is not None else "minecraft:air",
            {k: v.value for k, v in p.value.items()} if p is not None else {})


def _new_style(palette):
    """A paleta está no formato da 26.3?"""
    return any(t.type == nbt.STRING or t.get("") is not None or t.get("id") is not None
               for t in palette)


def _palette_tag(states, new_style):
    """[(nome, props)] -> Tag lista, no formato pedido."""
    out = []
    for name, props in states:
        p = nbt.Tag(nbt.COMPOUND, {k: nbt.Tag(nbt.STRING, str(v)) for k, v in props.items()})
        s = nbt.Tag(nbt.STRING, name)
        if new_style:
            out.append(nbt.Tag(nbt.COMPOUND, {"id": s, "properties": p}) if props else s)
        else:
            out.append(nbt.Tag(nbt.COMPOUND, dict({"Name": s}, **({"Properties": p} if props
                                                                 else {}))))
    if len({t.type for t in out}) > 1:
        out = [nbt.Tag(nbt.COMPOUND, {"": t}) if t.type == nbt.STRING else t for t in out]
    return nbt.Tag(nbt.LIST, out, out[0].type)


class Chunk:
    """Acesso aos blocos por cima do NBT, em qualquer formato a partir do 1.13."""

    def __init__(self, root):
        self.root = root
        self.body = root.get("Level") or root             # até o 1.17 tudo ficava em Level
        dv = root.get("DataVersion")
        self.dv = dv.value if dv is not None else 0
        self.modern = self.body.get("sections") is not None
        secs = self.body.get("sections") or self.body.get("Sections")
        self.sections = {s["Y"].value: s for s in (secs.value if secs else []) if s.get("Y")}
        self.spanning = self.dv < 2529

    def pos(self):
        return self.body["xPos"].value, self.body["zPos"].value

    def flat(self):
        """Antes do 1.13 (blocos numéricos): só leitura do mapa."""
        return self.dv < 1451

    def blocks(self, sy):
        """(paleta [(nome, props)], lista de 4096 índices) da seção, ou None."""
        s = self.sections.get(sy)
        if s is None:
            return None
        if self.modern:
            bs = s.get("block_states")
            if bs is None:
                return None
            pal, data = bs.get("palette"), bs.get("data")
        else:
            pal, data = s.get("Palette"), s.get("BlockStates")
        if pal is None or not pal.value:
            return None
        self.style = _new_style(pal.value)
        names = [state(t) for t in pal.value]
        if data is None or not data.value:
            return names, [0] * 4096
        bits = _bits(len(names), 4)
        return names, unpack_longs(data.value, 4096, bits, self.spanning)

    def set_blocks(self, sy, palette, idx):
        used, new, remap = {}, [], {}
        for i in set(idx):                                # tira repetidos e os que sobraram
            key = (palette[i][0], tuple(sorted(palette[i][1].items())))
            if key not in used:
                used[key] = len(new)
                new.append(palette[i])
            remap[i] = used[key]
        idx = [remap[i] for i in idx]
        pal = _palette_tag(new, self.style)
        s = self.sections[sy]
        data = None
        if len(new) > 1 or not self.modern:
            data = nbt.Tag(nbt.LONG_ARRAY, pack_longs(idx, _bits(len(new), 4), self.spanning))
        if self.modern:
            bs = {"palette": pal}
            if data:
                bs["data"] = data
            s.value["block_states"] = nbt.Tag(nbt.COMPOUND, bs)
        else:
            s.value["Palette"], s.value["BlockStates"] = pal, data

    def dirty(self):
        """Depois de mudar blocos: o jogo refaz a luz e as alturas sozinho."""
        self.body.value.pop("Heightmaps", None)
        light = "isLightOn"
        if self.body.get(light) is not None:
            self.body[light].value = 0
        for s in self.sections.values():
            s.value.pop("SkyLight", None)
            s.value.pop("BlockLight", None)

    def block_entities(self):
        t = self.body.get("block_entities") or self.body.get("TileEntities")
        return t.value if t is not None else []


# ------------------------------------------------------------------ cópia de segurança e desfazer
class Backup:
    """Guarda os arquivos antes de mudá-los. manifest.json diz como voltar."""

    def __init__(self, world_path, what):
        self.world = os.path.abspath(world_path)
        stamp, i = time.strftime("%Y%m%d-%H%M%S"), 2
        self.dir = os.path.join(TRASH, stamp)
        while os.path.exists(self.dir):
            self.dir, i = os.path.join(TRASH, f"{stamp}-{i}"), i + 1
        self.data = {"world": self.world, "what": what, "time": int(time.time()), "files": {}}

    def add(self, path):
        path = os.path.abspath(path)
        if path in self.data["files"]:
            return
        dest = None
        if os.path.isfile(path):
            dest = f"{len(self.data['files'])}_{os.path.basename(path)}"
            os.makedirs(self.dir, exist_ok=True)
            shutil.copy2(path, os.path.join(self.dir, dest))
        self.data["files"][path] = dest                   # None = o arquivo não existia
        util.write_json(os.path.join(self.dir, "manifest.json"), self.data)


def last_backup(world_path):
    """O último backup que ainda não foi desfeito, ou None."""
    want = os.path.normcase(os.path.abspath(world_path))
    for d in sorted(os.listdir(TRASH), reverse=True) if os.path.isdir(TRASH) else []:
        m = util.read_dict(os.path.join(TRASH, d, "manifest.json"))
        if m.get("files") and not m.get("undone") and os.path.normcase(m.get("world", "")) == want:
            return dict(m, dir=os.path.join(TRASH, d))
    return None


def undo(world_path):
    """Volta os arquivos da última edição. Devolve a descrição dela."""
    m = last_backup(world_path)
    if not m:
        raise WorldError("Não há edição para desfazer neste mundo.")
    for path, name in m["files"].items():
        if name:
            tmp = path + ".tmp"
            shutil.copy2(os.path.join(m["dir"], name), tmp)
            os.replace(tmp, path)
        elif os.path.isfile(path):                        # criado pela edição
            os.replace(path, os.path.join(m["dir"], "depois_" + os.path.basename(path)))
    d = m.pop("dir")
    util.write_json(os.path.join(d, "manifest.json"), dict(m, undone=True))
    return m["what"]


def zip_world(world, dest_dir, progress=lambda *a: None):
    """Cópia .zip do mundo inteiro (session.lock fica de fora)."""
    import zipfile
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, f"{util.safe_name(world['name'])} "
                                 f"{time.strftime('%Y-%m-%d %H-%M-%S')}.zip")
    files = [os.path.join(d, f) for d, _s, fs in os.walk(world["path"]) for f in fs
             if f != "session.lock"]
    base = os.path.dirname(os.path.abspath(world["path"]))
    tmp = out + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for i, f in enumerate(files):
                if i % 20 == 0:
                    progress(f"Copiando o mundo ({i}/{len(files)})", i / max(1, len(files)))
                z.write(f, os.path.relpath(f, base))
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out


# ------------------------------------------------------------------ edição por área
def _by_region(area):
    """area = (cx0, cz0, cx1, cz1) em chunks, inclusive -> {(rx, rz): [(índice, cx, cz)]}"""
    x0, z0, x1, z1 = area
    out = {}
    for cz in range(min(z0, z1), max(z0, z1) + 1):
        for cx in range(min(x0, x1), max(x0, x1) + 1):
            out.setdefault((cx >> 5, cz >> 5), []).append(((cx & 31) + (cz & 31) * 32, cx, cz))
    return out


def delete_chunks(world_path, dim_path, area, progress=lambda *a: None):
    """Apaga os chunks: o jogo gera de novo ao passar por lá."""
    bak, n = Backup(world_path, "Regenerar chunks"), 0
    groups = _by_region(area)
    for k, ((rx, rz), items) in enumerate(groups.items()):
        progress("Apagando os chunks...", k / len(groups))
        for kind in ("region", "entities", "poi"):
            p = region_path(dim_path, rx, rz, kind)
            if not os.path.isfile(p):
                continue
            r = Region(p)
            hit = [i for i, _x, _z in items if i in r.chunks]
            if hit:
                bak.add(p)
                for i in hit:
                    del r.chunks[i]
                r.save()
                n += len(hit) if kind == "region" else 0
    return n


def _edit(world_path, dim_path, area, what, fn, progress):
    """fn(Chunk) -> quantos mudou. Só regrava os chunks que mudaram."""
    bak, total, groups = Backup(world_path, what), 0, _by_region(area)
    count = max(1, sum(len(v) for v in groups.values()))
    done = 0
    for (rx, rz), items in groups.items():
        p = region_path(dim_path, rx, rz)
        done += len(items)
        if not os.path.isfile(p):
            continue
        r, changed = Region(p), 0
        for j, (i, _cx, _cz) in enumerate(items):
            if j % 16 == 0:
                progress(f"Editando os chunks ({done - len(items) + j}/{count})",
                         (done - len(items) + j) / count)
            tag = r.get(i)
            if tag is None:
                continue
            c = Chunk(tag)
            if c.flat():
                raise WorldError("Mundos de antes do 1.13 só dá para ver, não editar.")
            got = fn(c)
            if got:
                if not changed:
                    bak.add(p)
                old = r._mcc(i)
                if os.path.isfile(old):
                    bak.add(old)
                r.set(i, tag)
                changed += got
        if changed:
            r.save()
            total += changed
    return total


def parse_state(text):
    """'oak_log[axis=x]' -> (nome, {propriedade: valor})."""
    text = text.strip().lower()
    name, _, props = text.partition("[")
    name = name.strip()
    if ":" not in name:
        name = "minecraft:" + name
    ok = "abcdefghijklmnopqrstuvwxyz0123456789_.-/:"
    if name.count(":") != 1 or name.endswith(":") or any(ch not in ok for ch in name):
        raise WorldError(f"Bloco inválido: {text}")
    p = {}
    for part in props.rstrip("] ").split(","):
        if part.strip():
            k, eq, v = part.partition("=")
            if not eq or not k.strip() or not v.strip():
                raise WorldError(f"Bloco inválido: {text}")
            p[k.strip()] = v.strip()
    return name, p


def _matches(have, want):
    return have[0] == want[0] and all(str(have[1].get(k)) == v for k, v in want[1].items())


def replace_blocks(world_path, dim_path, area, old, new, y0=-2048, y1=2048,
                   progress=lambda *a: None):
    """Troca o bloco old por new na área, entre as alturas y0 e y1. Devolve quantos blocos."""
    old_t, new_t = parse_state(old), parse_state(new)

    def fn(c):
        n, gone = 0, set()
        for sy in list(c.sections):
            if sy * 16 > y1 or sy * 16 + 15 < y0:
                continue
            got = c.blocks(sy)
            if not got:
                continue
            pal, idx = got
            hit = {i for i, s in enumerate(pal) if _matches(s, old_t)}
            if not hit:
                continue
            target, m = len(pal), 0
            for k, v in enumerate(idx):
                if v in hit and y0 <= sy * 16 + (k >> 8) <= y1:
                    idx[k] = target
                    gone.add((k & 15, sy * 16 + (k >> 8), k >> 4 & 15))
                    m += 1
            if m:
                c.set_blocks(sy, pal + [new_t], idx)
                n += m
        if n:
            for key in ("block_entities", "TileEntities"):     # baú trocado: sai o conteúdo
                t = c.body.get(key)
                if t is not None:
                    t.value = [e for e in t.value if not (
                        e.get("x") and (e["x"].value & 15, e["y"].value, e["z"].value & 15)
                        in gone)]
            c.dirty()
        return n
    return _edit(world_path, dim_path, area, f"Trocar {old} por {new}", fn, progress)


def set_biome(world_path, dim_path, area, biome, progress=lambda *a: None):
    """Muda o bioma da área inteira (1.18 ou mais novo). Devolve quantos chunks."""
    biome = parse_state(biome)[0]

    def fn(c):
        if c.dv < 2844:
            raise WorldError("Trocar o bioma só funciona em mundos 1.18 ou mais novos.")
        for s in c.sections.values():
            if s.get("biomes") is not None:
                s.value["biomes"] = nbt.Tag(nbt.COMPOUND, {"palette": nbt.Tag(
                    nbt.LIST, [nbt.Tag(nbt.STRING, biome)], nbt.STRING)})
        return 1
    return _edit(world_path, dim_path, area, f"Trocar o bioma para {biome}", fn, progress)


def _shift_entity(e, dx, dz, new_uuid):
    pos = e.get("Pos")
    if pos is not None and len(pos.value) == 3:
        pos.value[0].value += dx
        pos.value[2].value += dz
    for a, b in (("TileX", "TileZ"),):                    # quadros e molduras
        if e.get(a) is not None and e.get(b) is not None:
            e[a].value += dx
            e[b].value += dz
    bp = e.get("block_pos")
    if bp is not None and bp.type == nbt.INT_ARRAY and len(bp.value) == 3:
        bp.value = [bp.value[0] + dx, bp.value[1], bp.value[2] + dz]
    if new_uuid and e.get("UUID") is not None:
        e["UUID"].value = [random.randint(-2 ** 31, 2 ** 31 - 1) for _ in range(4)]
    for p in (e.get("Passengers").value if e.get("Passengers") is not None else []):
        _shift_entity(p, dx, dz, new_uuid)


def copy_chunks(src_dim, area, world_path, dst_dim, to, progress=lambda *a: None):
    """Copia a área de src_dim para dst_dim (pode ser outro mundo). to = (cx, cz) do canto.
    Devolve quantos chunks."""
    x0, z0 = min(area[0], area[2]), min(area[1], area[3])
    dx, dz = to[0] - x0, to[1] - z0
    same = os.path.normcase(os.path.abspath(src_dim)) == os.path.normcase(os.path.abspath(dst_dim))
    loaded = {}                                           # lê tudo antes: origem e destino podem
    groups = _by_region(area)                             # se cruzar no mesmo arquivo
    if sum(len(v) for v in groups.values()) > 4096:
        raise WorldError("Área grande demais para copiar de uma vez (máximo: 4096 chunks).")
    for k, ((rx, rz), items) in enumerate(groups.items()):
        progress("Lendo os chunks...", k / len(groups) / 2)
        for kind in ("region", "entities"):
            p = region_path(src_dim, rx, rz, kind)
            r = Region(p) if os.path.isfile(p) else None
            for i, cx, cz in items:
                tag = r.get(i) if r else None
                if tag is not None:
                    loaded[kind, cx + dx, cz + dz] = tag
    chunks = [Chunk(t) for (kind, _x, _z), t in loaded.items() if kind == "region"]
    if not chunks:
        raise WorldError("Não há nenhum chunk gerado na área escolhida.")
    if min(c.dv for c in chunks) < 2844:
        raise WorldError("Copiar chunks só funciona em mundos 1.18 ou mais novos.")
    probe = _any_chunk(dst_dim)
    if probe:
        if probe.dv < max(c.dv for c in chunks):
            raise WorldError("O mundo de destino é de uma versão mais antiga que o de origem.")
        if _min_y(probe) != _min_y(chunks[0]):
            raise WorldError("As duas dimensões têm alturas diferentes; não dá para copiar.")
    bak, by = Backup(world_path, "Colar chunks"), {}
    for (kind, cx, cz), tag in loaded.items():
        by.setdefault((kind, cx >> 5, cz >> 5), []).append((cx, cz, tag))
    for (kind, cx, cz) in list(loaded):                   # o que estava no destino sai junto
        by.setdefault(("poi", cx >> 5, cz >> 5), [])
        by.setdefault(("entities", cx >> 5, cz >> 5), [])
    targets = {(cx, cz) for kind, cx, cz in loaded if kind == "region"}
    for k, ((kind, rx, rz), items) in enumerate(by.items()):
        progress("Gravando os chunks...", .5 + k / len(by) / 2)
        p = region_path(dst_dim, rx, rz, kind)
        if not items and not os.path.isfile(p):
            continue
        r = Region(p)
        bak.add(p)
        if kind != "region":
            for cx, cz in targets:
                if (cx >> 5, cz >> 5) == (rx, rz):
                    r.chunks.pop((cx & 31) + (cz & 31) * 32, None)
        for cx, cz, tag in items:
            if kind == "region":
                tag["xPos"].value, tag["zPos"].value = cx, cz
                for key in ("block_entities", "block_ticks", "fluid_ticks"):
                    for e in (tag.get(key).value if tag.get(key) is not None else []):
                        if e.get("x") is not None:
                            e["x"].value += dx * 16
                            e["z"].value += dz * 16
                tag.value["structures"] = nbt.Tag(nbt.COMPOUND, {
                    "References": nbt.Tag(nbt.COMPOUND, {}), "starts": nbt.Tag(nbt.COMPOUND, {})})
            else:
                if tag.get("Position") is not None:
                    tag["Position"].value = [cx, cz]
                for e in (tag.get("Entities").value if tag.get("Entities") is not None else []):
                    _shift_entity(e, dx * 16, dz * 16, same)
            i = (cx & 31) + (cz & 31) * 32
            if os.path.isfile(r._mcc(i)):
                bak.add(r._mcc(i))
            r.set(i, tag)
        r.save()
    return len(targets)


def _min_y(c):
    y = c.body.get("yPos")
    return y.value if y is not None else min(c.sections, default=0)


def _any_chunk(dim_path):
    for p in list(regions(dim_path).values())[:3]:
        r = Region(p)
        for i in r.chunks:
            c = Chunk(r.get(i))
            if c.sections:
                return c
    return None


def chunk_file(dim_path, cx, cz, kind="region"):
    """(raiz, info) do chunk para o editor NBT; grave com save_chunk."""
    i = (cx & 31) + (cz & 31) * 32
    path = region_path(dim_path, cx >> 5, cz >> 5, kind)
    tag = Region(path).get(i)
    if tag is None:
        raise WorldError("Este chunk ainda não foi gerado.")
    return tag, {"name": "", "compression": "zlib", "path": path, "chunk": i}


def save_chunk(world_path, root, info):
    r = Region(info["path"])
    bak = Backup(world_path, "Editar o NBT de um chunk")
    bak.add(info["path"])
    r.set(info["chunk"], root)
    r.save()
    return bak.dir


# ------------------------------------------------------------------ level.dat e regras
GAMEMODES = {0: "Sobrevivência", 1: "Criativo", 2: "Aventura", 3: "Espectador"}
DIFFS = ["peaceful", "easy", "normal", "hard"]


class Settings:
    """Configurações do mundo nas três gerações: até 1.21.10 (GameRules em texto), 1.21.11
    (game_rules com tipo) e 26.x (cada coisa em data/minecraft/*.dat)."""

    def __init__(self, world_path):
        self.world = world_path
        self.files = {}
        self.level, _ = self._open("level.dat")
        self.data = self.level["Data"]
        self.changed = set()

    def _open(self, rel):
        if rel not in self.files:
            p = os.path.join(self.world, *rel.split("/"))
            self.files[rel] = nbt.load(p) if os.path.isfile(p) else (None, None)
        return self.files[rel]

    def _data_file(self, name):
        root, _ = self._open(f"data/minecraft/{name}.dat")
        d = root.get("data") if root is not None else None
        return d if d is not None and d.type == nbt.COMPOUND else None

    def _slot(self, key):
        """Onde fica cada valor: (arquivo, compound, chave) ou None."""
        d, new = self.data, self._data_file
        diff = d.get("difficulty_settings")
        spots = {"name": [("level.dat", d, "LevelName")], "mode": [("level.dat", d, "GameType")],
                 "commands": [("level.dat", d, "allowCommands")],
                 "hardcore": [("level.dat", diff, "hardcore"), ("level.dat", d, "hardcore")],
                 "locked": [("level.dat", diff, "locked"), ("level.dat", d, "DifficultyLocked")],
                 "difficulty": [("level.dat", diff, "difficulty"), ("level.dat", d, "Difficulty")],
                 "seed": [("data/minecraft/world_gen_settings.dat", new("world_gen_settings"),
                           "seed"), ("level.dat", d.get("WorldGenSettings"), "seed"),
                          ("level.dat", d, "RandomSeed")]}
        clocks = new("world_clocks")
        spots["day"] = [("data/minecraft/world_clocks.dat",
                         clocks.get("minecraft:overworld") if clocks else None, "total_ticks"),
                        ("level.dat", d, "DayTime")]
        w = new("weather")
        for k, a, b in (("raining", "raining", "raining"), ("thundering", "thundering",
                                                            "thundering"),
                        ("rain_time", "rain_time", "rainTime"),
                        ("thunder_time", "thunder_time", "thunderTime"),
                        ("clear_time", "clear_weather_time", "clearWeatherTime")):
            spots[k] = [("data/minecraft/weather.dat", w, a), ("level.dat", d, b)]
        for rel, comp, k in spots[key]:
            if comp is not None and comp.type == nbt.COMPOUND and comp.get(k) is not None:
                return rel, comp, k
        return None

    def get(self, key, default=None):
        s = self._slot(key)
        if not s:
            return default
        v = s[1][s[2]].value
        if key == "difficulty" and isinstance(v, int):
            v = DIFFS[max(0, min(3, v))]
        return v

    def has(self, key):
        return self._slot(key) is not None

    def set(self, key, value):
        s = self._slot(key)
        if not s:
            raise WorldError("Este mundo não guarda essa opção.")
        rel, comp, k = s
        tag = comp[k]
        if key == "difficulty" and tag.type != nbt.STRING:
            value = DIFFS.index(value)
        if tag.value != value:
            tag.value = value
            self.changed.add(rel)

    def spawn(self):
        sp = self.data.get("spawn")
        if sp is not None and sp.get("pos") is not None:
            return list(sp["pos"].value)
        if self.data.get("SpawnX") is not None:
            return [self.data[k].value for k in ("SpawnX", "SpawnY", "SpawnZ")]
        return None

    def set_spawn(self, pos):
        sp = self.data.get("spawn")
        if sp is not None and sp.get("pos") is not None:
            sp["pos"].value = [int(v) for v in pos]
            if sp.get("dimension") is not None:
                sp["dimension"].value = "minecraft:overworld"
        else:
            for k, v in zip(("SpawnX", "SpawnY", "SpawnZ"), pos):
                self.data[k].value = int(v)
        self.changed.add("level.dat")

    # regras: {nome: True/False, número ou texto}
    def _rules(self):
        new = self._data_file("game_rules")
        if new is not None:
            return "data/minecraft/game_rules.dat", new
        for k in ("game_rules", "GameRules"):
            if self.data.get(k) is not None:
                return "level.dat", self.data[k]
        return None, None

    def rules(self):
        _rel, comp = self._rules()
        out = {}
        for k, t in (comp.value.items() if comp is not None else ()):
            v = t.value
            if t.type == nbt.STRING:
                v = {"true": True, "false": False}.get(v, v)
                if isinstance(v, str) and v.lstrip("-").isdigit():
                    v = int(v)
            elif t.type == nbt.BYTE:
                v = bool(v)
            out[k] = v
        return dict(sorted(out.items()))

    def set_rule(self, name, value):
        rel, comp = self._rules()
        t = comp[name]
        if t.type == nbt.STRING:
            value = str(value).lower() if isinstance(value, bool) else str(value)
        else:
            lo, hi = nbt.RANGES[t.type]
            value = max(lo, min(hi, int(value)))
        if t.value != value:
            t.value = value
            self.changed.add(rel)

    def save(self):
        if not self.changed:
            return None
        bak = Backup(self.world, "Configurações do mundo")
        for rel in sorted(self.changed):
            bak.add(os.path.join(self.world, *rel.split("/")))
        for rel in sorted(self.changed):
            root, info = self.files[rel]
            nbt.save(root, info, backup=False)
        self.changed.clear()
        return bak.dir


# ------------------------------------------------------------------ jogadores
def players(world):
    """[{name, uuid, path, sub}] — sub: o jogador do singleplayer antigo mora no level.dat."""
    root = (server.server_dir(world["owner"]) if world["kind"] == "server" else
            instances.game_dir(world["owner"]))
    names = server.names_by_uuid(root)
    if world["kind"] != "server":
        from . import auth
        for a in auth.settings().get("accounts", []) or []:
            u = str(a.get("uuid", "")).lower().replace("-", "")
            if len(u) == 32 and a.get("name"):
                names[f"{u[:8]}-{u[8:12]}-{u[12:16]}-{u[16:20]}-{u[20:]}"] = a["name"]
    out = []
    try:
        data = nbt.load(os.path.join(world["path"], "level.dat"))[0]["Data"]
        if data.get("Player") is not None:
            out.append({"name": "Você (singleplayer)", "uuid": "",
                        "path": os.path.join(world["path"], "level.dat"),
                        "sub": ["Data", "Player"]})
    except Exception:
        util.log_error()
    for f in server.player_files(world["path"]):
        u = os.path.splitext(os.path.basename(f))[0]
        out.append({"name": names.get(u.lower(), u), "uuid": u, "path": f, "sub": []})
    return out


class Player:
    """Dados de um jogador, com a mesma cara em todas as versões."""
    ARMOR = {"feet": 100, "legs": 101, "chest": 102, "head": 103, "offhand": -106}

    def __init__(self, path, sub=()):
        self.path, self.sub = path, list(sub)
        self.root, self.info = nbt.load(path)
        self.tag = self.root
        for k in self.sub:
            self.tag = self.tag[k]
        dv = self.tag.get("DataVersion") or self.root.get("DataVersion") or (
            self.root["Data"].get("DataVersion") if self.root.get("Data") else None)
        self.dv = dv.value if dv is not None else 0

    def num(self, key, default=0):
        t = self.tag.get(key)
        return t.value if t is not None and isinstance(t.value, (int, float)) else default

    def set_num(self, key, value, kind):
        t = self.tag.get(key)
        kind = t.type if t is not None and t.type in nbt._NUM else kind
        value = float(value) if kind in (nbt.FLOAT, nbt.DOUBLE) else int(value)
        self.tag.value[key] = nbt.Tag(kind, value)

    def pos(self):
        t = self.tag.get("Pos")
        return [v.value for v in t.value] if t is not None and len(t.value) == 3 else [0, 0, 0]

    def set_pos(self, xyz):
        self.tag.value["Pos"] = nbt.Tag(nbt.LIST, [nbt.Tag(nbt.DOUBLE, float(v)) for v in xyz],
                                        nbt.DOUBLE)

    def dim(self):
        t = self.tag.get("Dimension")
        v = t.value if t is not None else "minecraft:overworld"
        return {0: "minecraft:overworld", -1: "minecraft:the_nether",
                1: "minecraft:the_end"}.get(v, v)

    def set_dim(self, did):
        t = self.tag.get("Dimension")
        if t is not None and t.type == nbt.INT:
            old = {"minecraft:overworld": 0, "minecraft:the_nether": -1, "minecraft:the_end": 1}
            if did not in old:
                raise WorldError("Esta versão não aceita essa dimensão.")
            self.tag.value["Dimension"] = nbt.Tag(nbt.INT, old[did])
        else:
            self.tag.value["Dimension"] = nbt.Tag(nbt.STRING, did)

    # --- itens: slot -> Tag do item
    def _list(self, ender):
        key = "EnderItems" if ender else "Inventory"
        if self.tag.get(key) is None:
            self.tag.value[key] = nbt.Tag(nbt.LIST, [], nbt.COMPOUND)
        return self.tag[key]

    def items(self, ender=False):
        out = {}
        for it in self._list(ender).value:
            if it.get("Slot") is not None:
                out[it["Slot"].value] = it
        eq = self.tag.get("equipment")
        if eq is not None and not ender:
            for k, slot in self.ARMOR.items():
                if eq.get(k) is not None:
                    out[slot] = eq[k]
        return out

    @staticmethod
    def item_info(it):
        c = it.get("count") or it.get("Count")
        i = it.get("id")
        return (str(i.value) if i is not None else "?"), int(c.value) if c is not None else 1

    def set_item(self, slot, iid, count, ender=False):
        """iid vazio tira o item. Trocar só a quantidade mantém encantamentos e nome."""
        old = self.items(ender).get(slot)
        lst = self._list(ender)
        name = next((k for k, s in self.ARMOR.items() if s == slot), None)
        in_eq = not ender and name and (self.dv >= 4325 or self.tag.get("equipment") is not None)
        lst.value = [i for i in lst.value if not (i.get("Slot") and i["Slot"].value == slot)]
        if in_eq and self.tag.get("equipment") is not None:
            self.tag["equipment"].value.pop(name, None)
        if not iid or count < 1:
            return
        iid = iid if ":" in iid else "minecraft:" + iid
        it = old if old is not None and self.item_info(old)[0] == iid else \
            nbt.Tag(nbt.COMPOUND, {"id": nbt.Tag(nbt.STRING, iid)})
        if self.dv >= 3837:                               # 1.20.5
            it.value["count"] = nbt.Tag(nbt.INT, min(99, int(count)))
        else:
            it.value["Count"] = nbt.Tag(nbt.BYTE, min(64, int(count)))
        if in_eq:
            it.value.pop("Slot", None)
            if self.tag.get("equipment") is None:
                self.tag.value["equipment"] = nbt.Tag(nbt.COMPOUND, {})
            self.tag["equipment"].value[name] = it
        else:
            it.value["Slot"] = nbt.Tag(nbt.BYTE, slot)
            lst.value.append(it)
            lst.elem = nbt.COMPOUND

    def save(self, world_path):
        bak = Backup(world_path, "Editar jogador")
        bak.add(self.path)
        nbt.save(self.root, self.info, backup=False)
        return bak.dir


def nbt_files(world_path):
    """Arquivos NBT soltos do mundo (level.dat, dados, jogadores, estruturas...)."""
    out = []
    for d, subs, files in os.walk(world_path):
        subs[:] = [s for s in subs if s not in ("region", "entities", "poi", "datapacks", "voxy")]
        out += [os.path.join(d, f) for f in files
                if f.endswith((".dat", ".dat_old", ".nbt", ".schem", ".litematic"))]
    return sorted(out, key=lambda p: (p.count(os.sep), p.lower()))[:3000]
