"""Datapacking Editor — núcleo: destinos (mundos/workspace), packs, dados da versão,
templates, importar do Minecraft oficial e recarregar no jogo.

Dados da versão: o servidor oficial da Mojang tem um "gerador de dados" que exporta a lista
real de comandos (commands.json), registros (itens, blocos, entidades…), estados de blocos e a
estrutura de pastas de datapack. Rodamos uma vez por versão (~15 s) e guardamos em
dados/cache/datapack/<versão>/. O .jar do servidor também serve de fonte dos arquivos vanilla
(receitas, loot tables, worldgen…) para importar/modificar.
"""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile

from . import instances, mojang, server, util

CACHE = os.path.join(util.CACHE, "datapack")
WORKSPACE = os.path.join(util.DATA, "datapack_workspace")
TRASH = os.path.join(util.DATA, "lixeira", "datapacks")
NO_WINDOW = 0x08000000 if util.os_name() == "windows" else 0

# formato de data pack conhecido (quando ainda não deu para ler do jar)
# Fonte: "pack_version" do version.json dentro do client.jar oficial de cada versão (o 1.13 não
# tem o arquivo; vale o da Minecraft Wiki). (maior, menor) quando o formato tem parte decimal.
KNOWN_FORMATS = {
    "1.13": 4, "1.14": 4, "1.15": 5, "1.16": 5, "1.16.1": 5, "1.16.2": 6, "1.17": 7, "1.18": 8,
    "1.18.2": 9, "1.19": 10, "1.19.4": 12, "1.20": 15, "1.20.2": 18, "1.20.3": 26, "1.20.5": 41,
    "1.21": 48, "1.21.2": 57, "1.21.4": 61, "1.21.5": 71, "1.21.6": 80, "1.21.7": 81,
    "1.21.9": 88, "1.21.11": (94, 1), "26.1": (101, 1), "26.2": (107, 1), "26.3": 121,
    "26.4": 129,
}
# pastas que viraram singular no 1.21 (formato 45)
PLURAL = {"functions": "function", "recipes": "recipe", "loot_tables": "loot_table",
          "advancements": "advancement", "structures": "structure", "predicates": "predicate",
          "item_modifiers": "item_modifier", "tags/blocks": "tags/block",
          "tags/items": "tags/item", "tags/functions": "tags/function",
          "tags/entity_types": "tags/entity_type", "tags/fluids": "tags/fluid",
          "tags/game_events": "tags/game_event"}
NAME_RE = re.compile(r"^[a-z0-9_.\-/]+$")


# ------------------------------------------------------------------ versões
def _vtuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v)[:3])


def supports_datapacks(mc):
    m = re.match(r"^(\d+)\.(\d+)", mc or "")
    if not m:
        return True             # snapshot / nome estranho: deixa tentar
    a, b = int(m.group(1)), int(m.group(2))
    return a > 1 or b >= 13


def vdir(mc):
    return os.path.join(CACHE, util.safe_name(mc))


def info(mc):
    """{"format": int, "minor": int, "has_reports": bool} — sem rede."""
    meta = util.read_dict(os.path.join(vdir(mc), "version.json"))
    pv = meta.get("pack_version") or {}
    if isinstance(pv, int):                 # até o 1.16.5 era um número só
        pv = {"data": pv}
    fmt = pv.get("data_major", pv.get("data"))
    minor = pv.get("data_minor", 0) or 0
    if fmt is None:
        fmt = KNOWN_FORMATS.get(mc)
        if fmt is None:
            best = None
            for k, f in KNOWN_FORMATS.items():
                if _vtuple(k) <= _vtuple(mc) and (best is None or _vtuple(k) > _vtuple(best)):
                    best = k
            fmt = KNOWN_FORMATS.get(best or "1.21", 48)
        fmt, minor = fmt if isinstance(fmt, tuple) else (fmt, 0)
    return {"format": int(fmt), "minor": int(minor),
            "has_reports": os.path.isfile(os.path.join(vdir(mc), "commands.json"))}


def singular(fmt):
    return fmt >= 45


def _java_console(path):
    d, b = os.path.split(path)
    if b.lower() == "javaw.exe" and os.path.isfile(os.path.join(d, "java.exe")):
        return os.path.join(d, "java.exe")
    return path


def prepare(mc, progress=lambda *a: None):
    """Baixa o servidor oficial da versão e gera os relatórios (só na primeira vez)."""
    d = vdir(mc)
    if os.path.isfile(os.path.join(d, "commands.json")) and os.path.isfile(
            os.path.join(d, "vanilla.jar")):
        return d
    os.makedirs(d, exist_ok=True)
    work = os.path.join(d, "_gen")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)        # caminho longo demais pode sobrar da vez anterior
    try:
        vj = mojang.fetch_vanilla_json(mc, progress)
        srv = (vj.get("downloads") or {}).get("server")
        if not srv:
            raise RuntimeError(f"A Mojang não tem servidor oficial para {mc}.")
        jar = os.path.join(work, "server.jar")
        progress(f"Baixando dados oficiais do {mc} (só na primeira vez)…", None)
        util.download_file(srv["url"], jar, srv.get("sha1"), srv.get("size"))
        comp = vj.get("javaVersion", {}).get("component", "java-runtime-delta")
        java = _java_console(mojang.ensure_java(comp, progress))
        with zipfile.ZipFile(jar) as z:
            bundled = "META-INF/versions.list" in z.namelist()
        progress("Gerando a lista de comandos, itens e blocos…", None)
        if bundled:
            cmd = [java, "-DbundlerMainClass=net.minecraft.data.Main", "-jar", jar]
        else:
            cmd = [java, "-cp", jar, "net.minecraft.data.Main"]
        r = subprocess.run(cmd + ["--reports", "--output", "gen"], cwd=work,
                           capture_output=True, text=True, creationflags=NO_WINDOW,
                           timeout=600)
        rep = os.path.join(work, "gen", "reports")
        if not os.path.isfile(os.path.join(rep, "commands.json")):
            raise RuntimeError("O gerador de dados do Minecraft falhou:\n" +
                               (r.stderr or r.stdout)[-600:])
        for f in ("commands.json", "registries.json", "datapack.json"):
            if os.path.isfile(os.path.join(rep, f)):
                shutil.copy2(os.path.join(rep, f), os.path.join(d, f))
        # estados de blocos: só nome -> propriedades (o original tem 7 MB)
        try:
            blocks = util.read_json(os.path.join(rep, "blocks.json")) or {}
            util.write_json(os.path.join(d, "blocks.json"),
                            {k: v.get("properties", {}) for k, v in blocks.items()})
        except Exception:
            pass
        # jar com os dados vanilla
        inner = None
        if bundled:
            for root, _, files in os.walk(os.path.join(work, "versions")):
                for f in files:
                    if f.endswith(".jar"):
                        inner = os.path.join(root, f)
        shutil.copy2(inner or jar, os.path.join(d, "vanilla.jar"))
        with zipfile.ZipFile(os.path.join(d, "vanilla.jar")) as z:
            try:
                meta = json.loads(z.read("version.json"))
            except KeyError:
                meta = {}
        util.write_json(os.path.join(d, "version.json"), meta)
        progress("Dados da versão prontos!", 1.0)
        return d
    finally:
        shutil.rmtree(work, ignore_errors=True)


def prepare_again(mc, progress=lambda *a: None):
    """Baixa os dados da versão de novo. Se não der certo, ficam os que já estavam."""
    d = vdir(mc)
    old = d + ".antigo"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(d):
        os.rename(d, old)
    try:
        prepare(mc, progress)
    except Exception:
        if os.path.isdir(old):
            shutil.rmtree(d, ignore_errors=True)
            os.rename(old, d)
        raise
    shutil.rmtree(old, ignore_errors=True)
    return d


class VersionData:
    """Comandos, registros e blocos de uma versão (carregados uma vez)."""
    _cache = {}

    def __init__(self, mc):
        d = vdir(mc)
        self.mc = mc
        self.commands = util.read_json(os.path.join(d, "commands.json"))
        regs = util.read_json(os.path.join(d, "registries.json")) or {}
        self.registries = {k: set(v.get("entries", {})) for k, v in regs.items()}
        self.blocks = util.read_json(os.path.join(d, "blocks.json")) or {}
        self.structure = util.read_json(os.path.join(d, "datapack.json")) or {}
        self.jar = os.path.join(d, "vanilla.jar")
        self._vanilla = None

    @classmethod
    def get(cls, mc):
        if not mc:
            return None
        v = cls._cache.get(mc)
        if v is None or (v.commands is None and info(mc)["has_reports"]):
            v = cls._cache[mc] = VersionData(mc)
        return v

    def ok(self):
        return self.commands is not None

    def ids(self, registry):
        """Ids sem 'minecraft:' ('stone') + com, de itens/blocos/etc. e dos dados vanilla."""
        reg = registry if ":" in registry else "minecraft:" + registry
        out = set(self.registries.get(reg, ()))
        if not out:
            folder = reg.split(":", 1)[1]
            out = {"minecraft:" + p for p in self.vanilla_ids(folder)}
        return out

    # ------- arquivos vanilla dentro do jar
    def vanilla_files(self):
        if self._vanilla is None:
            self._vanilla = []
            if os.path.isfile(self.jar):
                with zipfile.ZipFile(self.jar) as z:
                    self._vanilla = [n for n in z.namelist()
                                     if n.startswith("data/") and not n.endswith("/")
                                     and "/datapacks/" not in n]
        return self._vanilla

    def vanilla_ids(self, folder):
        pre = f"data/minecraft/{folder}/"
        out = []
        for n in self.vanilla_files():
            if n.startswith(pre):
                out.append(os.path.splitext(n[len(pre):])[0])
        return out

    def read_vanilla(self, name):
        with zipfile.ZipFile(self.jar) as z:
            return z.read(name)

    def folders(self):
        """Pastas válidas dentro de data/<namespace>/ para esta versão."""
        out = set()
        for k, v in (self.structure.get("registries") or {}).items():
            p = k.split(":", 1)[1]
            if v.get("elements"):
                out.add(p)
            if v.get("tags"):
                out.add("tags/" + p)
        for k, v in (self.structure.get("others") or {}).items():
            out.add(k)
            if v.get("tags"):
                out.add("tags/" + k)
        return out


# ------------------------------------------------------------------ destinos
def targets():
    """Onde dá para editar: workspace, mundos das instâncias e dos servidores."""
    out = [{"kind": "workspace", "label": "🧪 Workspace de testes", "path": WORKSPACE,
            "mc": util.read_dict(os.path.join(WORKSPACE, "workspace.json")).get(
                "mc_version") or newest_version(), "world": None}]
    off = os.path.normcase(os.path.abspath(util.minecraft_dir()))
    for cfg in instances.list_instances():
        mc = cfg.get("mc_version")
        if not supports_datapacks(mc):
            continue
        gd = instances.game_dir(cfg["name"])
        shared = os.path.normcase(os.path.abspath(gd)).startswith(off)
        for w in instances.list_worlds(cfg["name"]):
            wp = os.path.join(gd, "saves", w)
            if os.path.isfile(os.path.join(wp, "level.dat")):
                out.append({"kind": "world", "label": f"🌍 {w}   ·   {cfg['name']} ({mc})",
                            "path": os.path.join(wp, "datapacks"), "world": wp, "mc": mc,
                            "instance": cfg["name"], "official": shared})
    try:
        for cfg in server.list_servers():
            wp = server.world_dir(cfg)
            if os.path.isdir(wp) and supports_datapacks(cfg.get("mc_version")):
                out.append({"kind": "server", "label": f"🖧 {os.path.basename(wp)}   ·   "
                                                      f"servidor {cfg['name']} "
                                                      f"({cfg.get('mc_version')})",
                            "path": os.path.join(wp, "datapacks"), "world": wp,
                            "mc": cfg.get("mc_version"), "server": cfg["name"]})
    except Exception:
        pass
    return out


def newest_version():
    vs = [os.path.basename(p) for p in (os.listdir(CACHE) if os.path.isdir(CACHE) else [])
          if os.path.isfile(os.path.join(CACHE, p, "commands.json"))]
    if vs:
        return sorted(vs, key=_vtuple)[-1]
    try:
        return instances.list_instances()[0]["mc_version"]
    except Exception:
        return "1.21.11"


def set_workspace_version(mc):
    os.makedirs(WORKSPACE, exist_ok=True)
    util.write_json(os.path.join(WORKSPACE, "workspace.json"), {"mc_version": mc})


def list_packs(target):
    d = target["path"]
    if not os.path.isdir(d):
        return []
    out = []
    for n in sorted(os.listdir(d), key=str.lower):
        p = os.path.join(d, n)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "pack.mcmeta")):
            out.append({"name": n, "path": p, "zip": False})
        elif n.lower().endswith(".zip"):
            out.append({"name": n, "path": p, "zip": True})
    return out


def pack_mcmeta(fmt, minor, description):
    pack = {"description": description}
    if fmt >= 82:
        pack["min_format"] = fmt
        pack["max_format"] = [fmt, minor] if minor else fmt
    else:
        pack["pack_format"] = fmt
    return {"pack": pack}


def create_pack(target, name, namespace, description=""):
    name = name.strip()
    if not name or re.search(r'[<>:"/\\|?*]', name):
        raise ValueError("Nome de pack inválido.")
    ns = namespace.strip().lower()
    if not re.match(r"^[a-z0-9_.\-]+$", ns) or ns == "minecraft":
        raise ValueError("O namespace só pode ter a-z, 0-9, _ . - (e não pode ser 'minecraft').")
    p = os.path.join(target["path"], name)
    if os.path.exists(p):
        raise ValueError("Já existe um pack com esse nome.")
    vi = info(target["mc"])
    os.makedirs(os.path.join(p, "data", ns), exist_ok=True)
    util.write_json(os.path.join(p, "pack.mcmeta"),
                    pack_mcmeta(vi["format"], vi["minor"], description or f"{name} — feito no "
                                                                          "Chaortic Launcher"))
    write_vscode(p)
    return p


def unzip_pack(path):
    """Datapack em .zip → pasta (para editar). O .zip vai para a lixeira."""
    dst = os.path.splitext(path)[0]
    i = 2
    while os.path.exists(dst):
        dst = f"{os.path.splitext(path)[0]} ({i})"
        i += 1
    # fora da pasta datapacks (o jogo não vê pela metade), mas no mesmo disco
    tmp = tempfile.mkdtemp(prefix=".chaortic-", dir=os.path.dirname(os.path.dirname(path)))
    try:
        with zipfile.ZipFile(path) as z:
            z.extractall(tmp)
        # o pack pode estar dentro de uma pasta do zip
        src = next((p for p in [tmp] + [os.path.join(tmp, n) for n in sorted(os.listdir(tmp))]
                    if os.path.isfile(os.path.join(p, "pack.mcmeta"))), None)
        if not src:
            raise ValueError("Esse .zip não tem um pack.mcmeta: não é um datapack.")
        util.move_whole(src, dst)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    to_trash(path)
    return dst


def export_zip(pack_path, dest):
    tmp = dest + ".tmp"
    skip = {os.path.normcase(os.path.abspath(p)) for p in (dest, tmp)}   # salvo dentro do pack
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for root, dirs, files in os.walk(pack_path):
                dirs[:] = [d for d in dirs if d not in (".vscode", ".git")]
                for f in files:
                    full = os.path.join(root, f)
                    if f.startswith(".chaortic") or \
                            os.path.normcase(os.path.abspath(full)) in skip:
                        continue
                    z.write(full, os.path.relpath(full, pack_path))
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return dest


def to_trash(path):
    """Nada é apagado de verdade: vai para dados/lixeira/datapacks/<hora>/."""
    return os.path.join(util.to_trash(path, "datapacks"), os.path.basename(path.rstrip("\\/")))


_backed_up = set()


def backup(path, again=False):
    """Cópia do arquivo em dados/lixeira/datapacks/<hora>/ antes da primeira mudança desta
    sessão (again: faz outra mesmo assim, porque o arquivo mudou por fora)."""
    key = os.path.normcase(os.path.abspath(path))
    if not os.path.isfile(path) or (key in _backed_up and not again):
        return
    stamp = os.path.join(TRASH, time.strftime("%Y%m%d-%H%M%S"))
    dest, i = stamp, 2
    while os.path.lexists(os.path.join(dest, os.path.basename(path))):
        dest, i = f"{stamp}-{i}", i + 1
    os.makedirs(dest, exist_ok=True)
    shutil.copy2(path, dest)
    _backed_up.add(key)


def write_text(path, text):
    """Grava de uma vez: se falhar no meio, o arquivo antigo continua inteiro."""
    tmp = path + ".chaortic_tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write_vscode(pack):
    """Para quem prefere editar no VS Code: recomenda a extensão de datapacks (Spyglass)."""
    d = os.path.join(pack, ".vscode")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "extensions.json")
    if not os.path.isfile(f):
        util.write_json(f, {"recommendations": ["SPGoding.datapack-language-server"]})


def namespaces(pack):
    d = os.path.join(pack, "data")
    if not os.path.isdir(d):
        return []
    return sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n)))


def resource_path(pack, ns, folder, path, ext):
    return os.path.join(pack, "data", ns, *folder.split("/"), *path.split("/")) + ext


def id_of(pack, file):
    """Arquivo → ('function', 'ns:caminho') ou None."""
    rel = os.path.relpath(file, os.path.join(pack, "data")).replace("\\", "/")
    parts = rel.split("/")
    if len(parts) < 3 or rel.startswith(".."):
        return None
    ns = parts[0]
    n = 2 if parts[1] in ("tags", "worldgen") and len(parts) > 3 else 1
    folder = "/".join(parts[1:1 + n])
    path = os.path.splitext("/".join(parts[1 + n:]))[0]
    return folder, f"{ns}:{path}"


# ------------------------------------------------------------------ templates
def _recipe_key(fmt, item):
    if item.startswith("#"):
        return item if fmt >= 57 else {"tag": item[1:]}
    return item if fmt >= 57 else {"item": item}


def _result(fmt, item, count=1):
    if fmt >= 41:
        return {"id": item, "count": count}
    return {"item": item, "count": count}


def _icon(fmt, item):
    return {"id": item} if fmt >= 41 else {"item": item}


def _fn(fmt):
    return "function" if singular(fmt) else "functions"


def _f(fmt, sing):
    if singular(fmt):
        return sing
    inv = {v: k for k, v in PLURAL.items()}
    return inv.get(sing, sing)


TEMPLATES = [
    ("basico", "⚙ Básico: load + tick",
     "Uma função que roda ao carregar o mundo e outra a cada tick (20x por segundo)."),
    ("boas_vindas", "👋 Mensagem ao entrar",
     "Mostra uma mensagem colorida para cada jogador que entra (uma vez por jogador)."),
    ("receita", "🛠 Receita de crafting nova",
     "Uma receita com formato (3x3) que você pode trocar os itens."),
    ("fornalha", "🔥 Receita de fornalha",
     "Cozinhar um item em outro (fornalha), com experiência."),
    ("conquista", "🏆 Conquista com recompensa",
     "Uma conquista nova que dá itens e XP quando o jogador consegue."),
    ("contador", "🔢 Contador (scoreboard)",
     "Conta quantas vezes cada jogador morreu e mostra na lista de jogadores."),
    ("timer", "⏱ Timer repetido (schedule)",
     "Uma função que se repete a cada X segundos, sem pesar o servidor."),
    ("loot_bloco", "💎 Bloco dropa algo a mais",
     "Copia a loot table oficial de um bloco para você mudar o drop (ex.: pedra dropar "
     "diamante às vezes)."),
    ("receita_vanilla", "📜 Mudar uma receita oficial",
     "Copia uma receita do Minecraft para o seu pack com o mesmo nome — o jogo usa a sua."),
    ("worldgen", "🌋 Mudar a geração do mundo",
     "Copia as configurações de geração do Overworld (altura do mar, cavernas, minérios…)."),
    ("tag", "🏷 Tag de blocos",
     "Uma lista de blocos com nome (ex.: #meupack:quebraveis) para usar em comandos."),
]


def apply_template(pack, ns, key, mc, opts=None):
    """Cria os arquivos do template. Retorna a lista de arquivos (o principal primeiro)."""
    opts = opts or {}
    fmt = info(mc)["format"]
    vd = VersionData.get(mc)
    fn = _fn(fmt)
    made = []

    def put(rel, data):
        """Cria o arquivo. data pode ser função: recebe o id final (ns:nome ou ns:nome_2)."""
        p = os.path.join(pack, "data", *rel.split("/"))
        if os.path.exists(p) and rel.endswith(("/load.mcfunction", "/tick.mcfunction")):
            made.append(p)
            with open(p, encoding="utf-8") as f:
                cur = f.read()
            if rel.endswith("/load.mcfunction") and data.strip() not in cur:           # junta no load que já existe, sem repetir
                backup(p)
                with open(p, "a", encoding="utf-8", newline="\n") as f:
                    f.write("\n" + data)
            return p
        if os.path.exists(p):
            base, ext = os.path.splitext(p)
            i = 2
            while os.path.exists(f"{base}_{i}{ext}"):
                i += 1
            p = f"{base}_{i}{ext}"
        if callable(data):
            data = data(id_of(pack, p)[1])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(data if isinstance(data, str) else json.dumps(data, indent=2,
                                                                  ensure_ascii=False) + "\n")
        made.append(p)
        return p

    def read_tag(which):
        p = os.path.join(pack, "data", "minecraft", "tags", _fn(fmt), which + ".json")
        if not os.path.exists(p):
            return p, {"values": []}
        try:
            with open(p, encoding="utf-8-sig") as f:
                cur = json.load(f)
            if isinstance(cur["values"], list):
                return p, cur
        except (ValueError, KeyError, TypeError):
            pass
        raise ValueError(f"O arquivo {which}.json das tags de função está com erro. Conserte (ou "
                         "exclua) esse arquivo e tente de novo.")

    def tag_fn(which, fid):
        p, cur = read_tag(which)
        if fid not in [v.get("id") if isinstance(v, dict) else v for v in cur["values"]]:
            cur["values"].append(fid)
            backup(p)
            util.write_json(p, cur)
        made.append(p)

    for which in {"basico": ("load", "tick"), "contador": ("load",),
                  "timer": ("load",)}.get(key, ()):
        read_tag(which)                 # com erro, para antes de criar qualquer arquivo

    def vanilla_copy(folder, vid, new_ns=None, new_name=None):
        if not vd or not os.path.isfile(vd.jar):
            raise RuntimeError("Os dados oficiais desta versão ainda não foram baixados.")
        src = f"data/minecraft/{folder}/{vid}.json"
        raw = vd.read_vanilla(src).decode("utf-8")
        return put(f"{new_ns or 'minecraft'}/{folder}/{new_name or vid}.json", raw)

    if key == "basico":
        put(f"{ns}/{fn}/load.mcfunction",
            f"# Roda quando o mundo carrega e a cada /reload\n"
            f"tellraw @a {{\"text\":\"[{ns}] carregado!\",\"color\":\"gold\"}}\n")
        put(f"{ns}/{fn}/tick.mcfunction",
            "# Roda 20 vezes por segundo — mantenha leve!\n")
        tag_fn("load", f"{ns}:load")
        tag_fn("tick", f"{ns}:tick")
    elif key == "boas_vindas":
        f_ = put(f"{ns}/{fn}/boas_vindas.mcfunction",
            "# Roda uma vez para cada jogador que entra pela primeira vez\n"
            "tellraw @s [{\"text\":\"Bem-vindo, \",\"color\":\"gold\"},{\"selector\":\"@s\","
            "\"color\":\"yellow\"},{\"text\":\"!\",\"color\":\"gold\"}]\n"
            "playsound minecraft:entity.player.levelup master @s\n")
        put(f"{ns}/{_f(fmt, 'advancement')}/entrou.json",
            {"criteria": {"tick": {"trigger": "minecraft:tick"}},
             "rewards": {"function": id_of(pack, f_)[1]}})
    elif key == "receita":
        out = opts.get("item", "minecraft:diamond")
        put(f"{ns}/{_f(fmt, 'recipe')}/{out.split(':')[-1]}_custom.json",
            {"type": "minecraft:crafting_shaped",
             "pattern": ["CCC", "C#C", "CCC"],
             "key": {"C": _recipe_key(fmt, "minecraft:coal_block"),
                     "#": _recipe_key(fmt, "minecraft:iron_ingot")},
             "result": _result(fmt, out, 1)})
    elif key == "fornalha":
        put(f"{ns}/{_f(fmt, 'recipe')}/carne_podre_couro.json",
            {"type": "minecraft:smelting",
             "ingredient": _recipe_key(fmt, "minecraft:rotten_flesh"),
             "result": _result(fmt, "minecraft:leather") if fmt >= 41 else "minecraft:leather",
             "experience": 0.35, "cookingtime": 200})
    elif key == "conquista":
        f_ = put(f"{ns}/{fn}/premio.mcfunction",
            "# Recompensa extra da conquista\n"
            "tellraw @a [{\"selector\":\"@s\"},{\"text\":\" ganhou a conquista secreta!\","
            "\"color\":\"light_purple\"}]\n")
        put(f"{ns}/{_f(fmt, 'advancement')}/diamante.json",
            {"display": {"icon": _icon(fmt, "minecraft:diamond"),
                         "title": {"text": "Brilhou!", "color": "aqua"},
                         "description": "Pegue um diamante", "frame": "goal",
                         "show_toast": True, "announce_to_chat": True},
             "parent": "minecraft:story/mine_diamond",
             "criteria": {"pegou": {"trigger": "minecraft:inventory_changed",
                                    "conditions": {"items": [
                                        {"items": "minecraft:diamond" if fmt >= 41 else
                                         ["minecraft:diamond"]}]}}},
             "rewards": {"experience": 50, "function": id_of(pack, f_)[1]}})
    elif key == "contador":
        put(f"{ns}/{fn}/load.mcfunction",
            "# Cria o placar de mortes (não dá erro se já existir)\n"
            "scoreboard objectives add mortes deathCount {\"text\":\"Mortes\",\"color\":\"red\"}\n"
            "scoreboard objectives setdisplay list mortes\n")
        tag_fn("load", f"{ns}:load")
    elif key == "timer":
        f_ = put(f"{ns}/{fn}/timer.mcfunction", lambda fid:
                 "# Roda a cada 30 segundos (600 ticks)\n"
                 "say Lembrete: beba água! 💧\n"
                 f"schedule function {fid} 30s\n")
        put(f"{ns}/{fn}/load.mcfunction", f"schedule function {id_of(pack, f_)[1]} 30s\n")
        tag_fn("load", f"{ns}:load")
    elif key == "loot_bloco":
        block = opts.get("block", "stone").split(":")[-1]
        vanilla_copy(f"{_f(fmt, 'loot_table')}/blocks", block)
    elif key == "receita_vanilla":
        vanilla_copy(_f(fmt, "recipe"), opts.get("recipe", "torch").split(":")[-1])
    elif key == "worldgen":
        vanilla_copy("worldgen/noise_settings", "overworld")
    elif key == "tag":
        put(f"{ns}/tags/{_f(fmt, 'block')}/quebraveis.json" if singular(fmt) else
            f"{ns}/tags/blocks/quebraveis.json",
            {"values": ["minecraft:dirt", "minecraft:sand", "#minecraft:leaves"]})
    else:
        raise ValueError("Template desconhecido.")
    write_vscode(pack)
    return made


def import_vanilla(pack, ns, vd, name, as_new=False, new_name=None):
    """Copia um arquivo oficial (data/minecraft/...) para o pack.
    as_new=False: mesmo caminho em minecraft: (substitui o vanilla).
    as_new=True: vai para o seu namespace (um novo, baseado no oficial)."""
    raw = vd.read_vanilla(name)
    rel = name.split("/", 2)[2]                       # data/minecraft/<resto>
    if as_new:
        folder, file = os.path.split(rel)
        rel = folder + "/" + (new_name or file)
        dst = os.path.join(pack, "data", ns, *rel.split("/"))
    else:
        dst = os.path.join(pack, "data", "minecraft", *rel.split("/"))
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "wb") as f:
        f.write(raw)
    return dst


# ------------------------------------------------------------------ workspace ↔ mundo
LINKS = os.path.join(WORKSPACE, ".links.json")


def links():
    return {k: v for k, v in util.read_dict(LINKS).items() if isinstance(v, str)}


def link(pack_name, world_datapacks):
    lk = links()
    lk[pack_name] = world_datapacks
    os.makedirs(WORKSPACE, exist_ok=True)
    util.write_json(LINKS, lk)


def unlink(pack_name):
    lk = links()
    lk.pop(pack_name, None)
    util.write_json(LINKS, lk)


def _tree_sig(path):
    sig = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in (".vscode", ".git")]
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))
                sig.append((os.path.relpath(os.path.join(root, f), path), st.st_mtime_ns,
                            st.st_size))
            except OSError:
                pass
    return tuple(sorted(sig))


KEEP_SYNCED = 5
_sync_lock = threading.Lock()


def sync(pack_path, dest_dir, auto=False):
    """Copia o pack do workspace para o mundo (espelho: o que sumiu no workspace some lá,
    mas vai para a lixeira). auto: sincronização de pack vinculado, que acontece a cada vez que
    se salva; dessas a lixeira guarda só as últimas."""
    name = os.path.basename(pack_path)
    dst = os.path.join(dest_dir, name)
    with _sync_lock:                    # salvar aqui e o Watcher podem chegar juntos
        if os.path.isdir(dst) and _tree_sig(pack_path) == _tree_sig(dst):
            return dst
        os.makedirs(dest_dir, exist_ok=True)
        # copia ao lado da pasta datapacks e só troca quando está completo
        tmp = os.path.join(os.path.dirname(os.path.abspath(dest_dir)), f".chaortic-{name}.novo")
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            shutil.copytree(pack_path, tmp, ignore=shutil.ignore_patterns(".vscode", ".git"))
            old = None
            if os.path.isdir(dst):
                sub = ("datapacks", "sincronizados", name) if auto else ("datapacks",)
                old = os.path.join(util.to_trash(dst, *sub), name)
            try:
                os.rename(tmp, dst)
            except OSError:
                if old:
                    util.move_whole(old, dst)
                raise
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if auto and old:
            d = os.path.dirname(os.path.dirname(old))
            copies = sorted(os.listdir(d), key=lambda n: [int(x) for x in re.findall(r"\d+", n)])
            for n in copies[:-KEEP_SYNCED]:
                shutil.rmtree(os.path.join(d, n), ignore_errors=True)
    return dst


class Watcher:
    """Vigia o workspace (o usuário pode editar fora do launcher) e sincroniza os packs
    vinculados quando algo muda."""

    def __init__(self, on_sync):
        self.on_sync = on_sync
        self.sigs, self.errors = {}, {}
        self.stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not self.stop.wait(2):
            for name, dest in list(links().items()):
                p = os.path.join(WORKSPACE, name)
                if not os.path.isdir(p) or not os.path.isdir(os.path.dirname(dest.rstrip(
                        "\\/"))):
                    continue
                try:
                    sig = _tree_sig(p)
                except OSError:
                    continue
                if name in self.sigs and self.sigs[name] != sig:
                    try:
                        sync(p, dest, auto=True)
                    except Exception as e:          # tenta de novo na próxima volta
                        if self.errors.get(name) != str(e):
                            self.errors[name] = str(e)
                            self.on_sync(name, dest, e)
                        continue
                    self.errors.pop(name, None)
                    self.on_sync(name, dest, None)
                self.sigs[name] = sig


# ------------------------------------------------------------------ recarregar no jogo
def world_open(world):
    """O Minecraft trava o session.lock enquanto o mundo está aberto."""
    f = os.path.join(world or "", "session.lock")
    if not os.path.isfile(f):
        return False
    if util.os_name() == "windows":
        try:
            with open(f, "rb") as fh:
                fh.read(1)
            return False
        except OSError:
            return True
    try:
        import fcntl
        with open(f, "r+b") as fh:
            try:
                fcntl.lockf(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.lockf(fh, fcntl.LOCK_UN)
                return False
            except OSError:
                return True
    except OSError:
        return False


def _find_game_windows():
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    res = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _l):
        if not u.IsWindowVisible(h):
            return True
        n = ctypes.create_unicode_buffer(256)
        u.GetWindowTextW(h, n, 256)
        c = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, c, 64)
        if c.value.startswith("GLFW") and n.value.startswith("Minecraft"):
            res.append((h, n.value))
        return True
    u.EnumWindows(cb, 0)
    return res


def _pause_on_lost_focus(game_dir):
    try:
        with open(os.path.join(game_dir, "options.txt"), encoding="utf-8",
                  errors="replace") as f:
            for line in f:
                if line.startswith("pauseOnLostFocus:"):
                    return line.split(":", 1)[1].strip() == "true"
    except OSError:
        pass
    return True


def _send_keys_windows(hwnd, text, esc_first):
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    ULONG_PTR = ctypes.c_size_t

    class KI(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class MI(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ULONG_PTR)]

    class U(ctypes.Union):
        _fields_ = [("ki", KI), ("mi", MI)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", U)]

    def vk(code):
        for up in (0, 2):
            i = INPUT(type=1)
            i.u.ki = KI(code, u.MapVirtualKeyW(code, 0), up, 0, 0)
            u.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))
            time.sleep(0.03)

    def uni(ch):
        for up in (4, 6):          # KEYEVENTF_UNICODE (+KEYUP)
            i = INPUT(type=1)
            i.u.ki = KI(0, ord(ch), up, 0, 0)
            u.SendInput(1, ctypes.byref(i), ctypes.sizeof(i))
            time.sleep(0.02)

    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
    u.keybd_event(0x12, 0, 0, 0)       # Alt: deixa o Windows trocar o foco
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.6)
    if u.GetForegroundWindow() != hwnd:
        return False
    if esc_first:
        vk(0x1B)                       # fecha o menu de pausa (o jogo pausa sem foco)
        time.sleep(0.4)
    vk(0x54)                           # T = abrir o chat
    time.sleep(0.35)
    for ch in text:
        uni(ch)
    time.sleep(0.1)
    vk(0x0D)
    return True


MANY_WINDOWS = "Tem mais de um Minecraft aberto. Digite /reload no chat do mundo certo."


def reload_in_game(target, apps_servers=None):
    """Recarrega os datapacks onde o mundo estiver aberto.
    Retorna (ok, mensagem)."""
    if target.get("kind") == "server":
        run = (apps_servers or {}).get(target.get("server"))
        if run and run.alive():
            run.send("reload")
            return True, "Mandei /reload para o console do servidor."
        return False, "O servidor está desligado — os datapacks carregam quando ele ligar."
    if target.get("kind") == "workspace":
        return False, "O workspace não é um mundo. Vincule o pack a um mundo para testar."
    world = target.get("world")
    if not world_open(world):
        return False, "O mundo não está aberto — as mudanças entram quando você abrir."
    if util.os_name() == "osx":
        gd = os.path.dirname(os.path.dirname(world))
        esc = "key code 53\ndelay 0.4\n" if _pause_on_lost_focus(gd) else ""
        script = ('tell application "System Events"\n'
                  'set ps to (every process whose name is "java")\n'
                  'if ps is {} then return "sem jogo"\n'
                  'set frontmost of item 1 of ps to true\n'
                  'delay 0.6\n' + esc +
                  'keystroke "t"\ndelay 0.35\nkeystroke "/reload"\ndelay 0.1\n'
                  'key code 36\nreturn "ok"\nend tell')
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if r.stdout.strip() == "ok":
            return True, "Mandei /reload no chat do jogo."
        if "not allowed" in r.stderr or "1002" in r.stderr or "-25211" in r.stderr:
            return False, ("O macOS precisa deixar o launcher controlar o teclado: Ajustes do "
                           "Sistema → Privacidade e Segurança → Acessibilidade → ligue o "
                           "Chaortic Launcher (ou o Terminal). Enquanto isso, digite /reload "
                           "no chat.")
        return False, "Não achei a janela do jogo. Digite /reload no chat."
    if util.os_name() != "windows":
        if shutil.which("xdotool"):
            r = subprocess.run(["xdotool", "search", "--name", "^Minecraft"],
                               capture_output=True, text=True)
            wins = r.stdout.split()
            if len(wins) > 1:
                return False, MANY_WINDOWS
            if wins:
                subprocess.run(["xdotool", "windowactivate", "--sync", wins[0], "key", "Escape",
                                "t", "sleep", "0.3", "type", "/reload"])
                subprocess.run(["xdotool", "key", "Return"])
                return True, "Mandei /reload no jogo."
        return False, "Abra o chat no jogo e digite /reload (instale o xdotool para o " \
                      "launcher fazer isso sozinho)."
    wins = _find_game_windows()
    if not wins:
        return False, "Não achei a janela do jogo. Digite /reload no chat."
    if len(wins) > 1:
        return False, MANY_WINDOWS
    gd = os.path.dirname(os.path.dirname(world))
    ok = _send_keys_windows(wins[0][0], "/reload", _pause_on_lost_focus(gd))
    if ok:
        return True, "Mandei /reload no chat do jogo."
    return False, "O Windows não deixou trazer o jogo para frente. Digite /reload no chat."
