"""Instâncias: cada uma tem a própria pasta de jogo (mundos, mods, configs, prints)."""
import os
import shutil
import time

from . import util
from .util import INSTANCES

# Configurações de vídeo leves aplicadas só na criação (o jogador pode mudar depois no jogo).
FPS_OPTIONS = {
    "renderDistance": "8",
    "simulationDistance": "6",
    "graphicsMode": "0",          # Rápido
    "maxFps": "260",              # 260 = ilimitado
    "enableVsync": "false",
    "entityShadows": "false",
    "particles": "1",             # Reduzidas
    "renderClouds": "\"fast\"",
    "mipmapLevels": "2",
    "biomeBlendRadius": "1",
    "ao": "true",
}


def game_dir(name):
    """Pasta do jogo da instância: a própria (separada) ou uma externa, como a .minecraft."""
    cfg = util.read_dict(config_path(name))
    ext = cfg.get("game_dir")
    if ext:
        return ext
    return os.path.join(INSTANCES, name, ".minecraft")


def uses_shared_dir(cfg):
    return bool(cfg.get("game_dir"))


def config_path(name):
    return os.path.join(INSTANCES, name, "instance.json")


def list_instances():
    out = []
    for n in sorted(os.listdir(INSTANCES), key=str.lower):
        cfg = get(n)
        if cfg:
            out.append(cfg)
    out.sort(key=lambda c: c.get("last_played", 0), reverse=True)
    return out


def get(name):
    """Configuração da instância, ou None se não existir ou estiver fora do formato."""
    cfg = util.read_dict(config_path(name))
    if not isinstance(cfg.get("mc_version"), str):
        return None
    cfg.setdefault("loader", "vanilla")
    cfg["name"] = name
    return cfg


def update(name, **changes):
    """Muda só estes campos do arquivo atual (quem chama pode ter uma cópia velha na memória).
    Uma instância excluída ou renomeada não é recriada: devolve None."""
    cfg = get(name)
    if cfg:
        cfg.update(changes)
        save(cfg)
    return cfg


def save(cfg):
    data = {k: v for k, v in cfg.items() if k != "name"}
    util.write_json(config_path(cfg["name"]), data)


def unique_name(name, current=None):
    """Nome livre. 'current': instância que está sendo renomeada (o nome dela não conta)."""
    name = util.safe_name(name)
    if current and os.path.normcase(name) == os.path.normcase(current):
        return name                       # igual, ou só trocou maiúsculas
    base, i = name, 2
    while os.path.exists(os.path.join(INSTANCES, name)):
        name = f"{base} ({i})"
        i += 1
    return name


def create(name, mc_version, loader="fabric", ram_mb=None, fps_options=True, source="dados",
           version_id=None, shared_dir=None, jvm_extra=""):
    """source: "dados" (arquivos do jogo na pasta do launcher) ou "minecraft" (usa versions/
    libraries/assets da .minecraft). shared_dir: pasta do jogo externa (ex.: a própria .minecraft,
    com os mundos e mods de lá); None = pasta separada da instância."""
    name = unique_name(name)
    os.makedirs(os.path.join(INSTANCES, name), exist_ok=True)
    if ram_mb is None:
        ram_mb = recommended_ram()
    cfg = {
        "name": name,
        "mc_version": mc_version,
        "loader": loader,            # vanilla | fabric | forge | neoforge | quilt | optifine | horizon
        "source": source,
        "version_id": version_id,    # Fabric: preenchido na primeira execução
        "game_dir": shared_dir,
        "ram_mb": ram_mb,
        "jvm_extra": jvm_extra or "",
        "width": 1280, "height": 720, "fullscreen": False,
        "created": time.time(),
        "last_played": 0,
        "play_seconds": 0,
    }
    save(cfg)
    gd = game_dir(name)
    if not shared_dir:
        for sub in ("saves", "mods", "resourcepacks", "shaderpacks", "screenshots", "config"):
            os.makedirs(os.path.join(gd, sub), exist_ok=True)
        if fps_options:
            write_fps_options(name)
    return cfg


def write_fps_options(name):
    path = os.path.join(game_dir(name), "options.txt")
    if os.path.exists(path):
        return
    with open(path, "w", encoding="utf-8") as f:
        for k, v in FPS_OPTIONS.items():
            f.write(f"{k}:{v}\n")
        f.write("lang:pt_br\n")


def recommended_ram():
    total = util.total_ram_mb()
    if total >= 16000:
        return 6144
    if total >= 12000:
        return 4096
    if total >= 8000:
        return 3072
    return 2048


def delete(name):
    """Apaga só a pasta da instância dentro de dados/instances. Uma pasta de jogo externa
    (ex.: a .minecraft) NUNCA é apagada."""
    root = os.path.abspath(os.path.join(INSTANCES, name))
    if os.path.dirname(root) != os.path.abspath(INSTANCES) or not name.strip():
        raise ValueError("Nome de instância inválido.")
    if not os.path.isdir(root):
        return
    # muda de nome antes: com algum arquivo em uso isto falha e nada é apagado pela metade
    gone = os.path.join(util.DATA, "lixeira", f"excluindo-{int(time.time() * 1000)}")
    os.makedirs(os.path.dirname(gone), exist_ok=True)
    util.move_whole(root, gone)
    shutil.rmtree(gone, ignore_errors=True)


def rename(old, new):
    new = unique_name(new, old)
    os.rename(os.path.join(INSTANCES, old), os.path.join(INSTANCES, new))
    return new


def duplicate(name, new_name=None):
    new = unique_name(new_name or f"{name} cópia")
    shutil.copytree(os.path.join(INSTANCES, name), os.path.join(INSTANCES, new),
                    ignore=shutil.ignore_patterns("natives"))
    update(new, horizon_twin=None)        # a cópia do Horizon é da original
    return new


# ---------------------------------------------------------------- mods da instância
def mods_dir(name):
    d = os.path.join(game_dir(name), "mods")
    os.makedirs(d, exist_ok=True)
    return d


def list_mods(name):
    d = mods_dir(name)
    out = []
    for f in sorted(os.listdir(d), key=str.lower):
        if f.endswith(".jar") or f.endswith(".jar.disabled"):
            out.append({"file": f, "enabled": f.endswith(".jar"),
                        "size": os.path.getsize(os.path.join(d, f))})
    return out


def toggle_mod(name, filename):
    d = mods_dir(name)
    from . import modmanager
    modmanager.set_enabled({"path": os.path.join(d, filename), "file": filename},
                           filename.endswith(".disabled"))


def remove_mod(name, filename):
    """Não apaga: move para dados/lixeira (dá para recuperar)."""
    util.to_trash(os.path.join(mods_dir(name), filename), "mods")


def add_mod_files(name, paths):
    """Copia jars para a pasta de mods. A cópia que já existir do mesmo mod vai para a lixeira."""
    from . import modmanager
    d = mods_dir(name)
    for p in paths:
        dst = os.path.join(d, os.path.basename(p))
        if os.path.exists(dst) and os.path.samefile(p, dst):
            continue                       # já é o arquivo da própria pasta
        tmp = dst + ".baixando"
        try:
            shutil.copy2(p, tmp)
            modmanager.put_jar(tmp, dst)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


# ---------------------------------------------------------------- mundos
def list_worlds(name):
    d = os.path.join(game_dir(name), "saves")
    if not os.path.isdir(d):
        return []
    return sorted([w for w in os.listdir(d) if os.path.isdir(os.path.join(d, w))], key=str.lower)


def official_minecraft_dir():
    """A pasta .minecraft em uso (launcher oficial / TLauncher)."""
    return util.minecraft_dir()


def importable_worlds(exclude=None):
    """Mundos do .minecraft padrão e das pastas por versão do TLauncher (versions/<v>/saves)."""
    root = official_minecraft_dir()
    found = []
    candidates = [("(.minecraft)", os.path.join(root, "saves"))]
    vdir = os.path.join(root, "versions")
    if os.path.isdir(vdir):
        for v in os.listdir(vdir):
            candidates.append((v, os.path.join(vdir, v, "saves")))
    for origin, sdir in candidates:
        if exclude and os.path.normcase(os.path.abspath(sdir)) == os.path.normcase(
                os.path.abspath(exclude)):
            continue
        if os.path.isdir(sdir):
            for w in os.listdir(sdir):
                if os.path.isfile(os.path.join(sdir, w, "level.dat")):
                    found.append((origin, w, os.path.join(sdir, w)))
    return found


def import_world(name, world_path):
    dst_root = os.path.join(game_dir(name), "saves")
    base = os.path.basename(world_path.rstrip("\\/"))
    dst, i = os.path.join(dst_root, base), 2
    while os.path.exists(dst):
        dst = os.path.join(dst_root, f"{base} ({i})")
        i += 1
    shutil.copytree(world_path, dst)  # cópia: o original continua intacto
    return os.path.basename(dst)


# ---------------------------------------------------------------- versões do Minecraft oficial
def minecraft_versions():
    """Todas as versões instaladas na .minecraft: [(id, loader, versão base do jogo)]."""
    from . import mojang
    lay = mojang.layout_minecraft()
    out = []
    for vid in mojang.installed_versions(lay):
        try:
            out.append((vid, mojang.detect_loader(vid, lay), mojang.base_game_version(vid, lay)))
        except Exception:
            pass
    return out


def minecraft_profiles():
    """Perfis do launcher_profiles.json (nome, versão, pasta do jogo, argumentos do Java)."""
    from . import mojang
    root = util.minecraft_dir()
    data = util.read_json(os.path.join(root, "launcher_profiles.json"), {}) or {}
    have = set(mojang.installed_versions(mojang.layout_minecraft()))
    out = []
    for key, p in (data.get("profiles") or {}).items():
        vid = p.get("lastVersionId")
        if p.get("type") in ("latest-release", "latest-snapshot") or not vid or vid not in have:
            continue
        out.append({"name": p.get("name") or vid, "version": vid,
                    "game_dir": p.get("gameDir") or root, "java_args": p.get("javaArgs") or "",
                    "last_used": p.get("lastUsed", "")})
    out.sort(key=lambda x: x["last_used"], reverse=True)
    return out


def _strip_mem(args):
    return " ".join(a for a in (args or "").split() if not a.startswith(("-Xmx", "-Xms")))


def version_game_dir(version_id):
    """A pasta do jogo que o TLauncher separa para a versão (versions/<nome>, com mods e mundos
    dela), ou None. No launcher oficial ali só ficam o .json e o .jar."""
    d = os.path.join(util.minecraft_dir(), "versions", version_id)

    def used(sub):
        try:
            return bool(os.listdir(os.path.join(d, sub)))
        except OSError:
            return False
    if used("mods") or used("saves") or os.path.isfile(os.path.join(d, "options.txt")):
        return d
    return None


def wrong_folder():
    """Instâncias importadas antes da 2.2.4 que abrem na .minecraft geral, mas cuja versão tem a
    própria pasta: [(nome, pasta certa)]."""
    root = os.path.normcase(os.path.abspath(util.minecraft_dir()))
    out = []
    for c in list_instances():
        if c.get("source") != "minecraft" or not c.get("version_id") or c.get("folder_asked") or \
                os.path.normcase(os.path.abspath(c.get("game_dir") or ".")) != root:
            continue
        d = version_game_dir(c["version_id"])
        if d:
            out.append((c["name"], d))
    return out


def use_version_folders(items, yes):
    """Só troca a pasta em que a instância abre: nenhum arquivo sai do lugar. A cópia do Horizon
    feita com a pasta errada deixa de ser usada (ela continua na lista)."""
    for name, d in items:
        if yes:
            update(name, game_dir=d, horizon_twin=None, folder_asked=True)
        else:
            update(name, folder_asked=True)


def create_from_minecraft(version_id, name=None, shared=True, game_dir_path=None, java_args=""):
    """Cria uma instância que roda uma versão da .minecraft (qualquer uma: vanilla, snapshot,
    Fabric, Forge, NeoForge, OptiFine...). shared=True usa a .minecraft (ou a pasta do perfil)
    como pasta do jogo — os mesmos mundos, mods e configs do launcher oficial."""
    from . import mojang
    lay = mojang.layout_minecraft()
    loader = mojang.detect_loader(version_id, lay)
    base = mojang.base_game_version(version_id, lay)
    shared_dir = (game_dir_path or version_game_dir(version_id) or util.minecraft_dir()) \
        if shared else None
    return create(name or version_id, base, loader, fps_options=not shared, source="minecraft",
                  version_id=version_id, shared_dir=shared_dir, jvm_extra=_strip_mem(java_args))


# ---------------------------------------------------------------- Java pela conta do Horizon
def create_horizon_java(name, mc_version, loader="fabric", loader_version=None,
                        copy_from_minecraft=("mods", "config"), ram_mb=None):
    """Cria a instância Java dentro do Horizon (que joga com a conta Microsoft logada nele) e o
    card correspondente aqui. Copia (não move) as pastas pedidas da .minecraft."""
    from . import horizon
    name = unique_name(name)
    info = horizon.create_java_instance(name, mc_version, loader, loader_version)
    return adopt_horizon_java(info, copy_from_minecraft, ram_mb)


COPY_DIRS = ("mods", "config", "resourcepacks", "shaderpacks", "saves")
COPY_FILES = ("options.txt", "optionsof.txt", "servers.dat")


def horizon_twin(name):
    """A cópia desta instância que abre pelo Horizon, se já foi feita."""
    twin = (get(name) or {}).get("horizon_twin")
    cfg = get(twin) if isinstance(twin, str) and twin else None
    return cfg if cfg and cfg.get("engine") == "horizon" else None


def through_horizon(name, worlds=True):
    """Copia a instância para uma que o Horizon abre com a conta Microsoft. A original fica igual."""
    cfg = get(name)
    if cfg["loader"] not in ("vanilla", "fabric", "forge", "neoforge", "quilt"):
        raise RuntimeError("O Horizon não abre instâncias com OptiFine. Crie uma com Fabric.")
    if cfg.get("source") == "minecraft" and cfg.get("version_id"):
        from . import mojang                    # versões antigas do launcher guardavam o nome do perfil
        base = mojang.base_game_version(cfg["version_id"], mojang.layout_minecraft())
        if base != cfg["mc_version"]:
            cfg = update(name, mc_version=base)
    src = game_dir(name)
    subs = [d for d in COPY_DIRS if (worlds or d != "saves") and os.path.isdir(os.path.join(src, d))]
    need = sum(os.path.getsize(os.path.join(r, f)) for d in subs
               for r, _, fs in os.walk(os.path.join(src, d)) for f in fs)
    if need + (1 << 30) > shutil.disk_usage(util.DATA).free:
        raise RuntimeError("Falta espaço no disco para copiar a instância.")
    new = create_horizon_java(f"{name} (Microsoft)", cfg["mc_version"], cfg["loader"],
                              copy_from_minecraft=(), ram_mb=cfg.get("ram_mb"))
    dst = game_dir(new["name"])
    for d in subs:
        shutil.copytree(os.path.join(src, d), os.path.join(dst, d), dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("session.lock"))
    for f in COPY_FILES:
        if os.path.isfile(os.path.join(src, f)):
            shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
    update(name, horizon_twin=new["name"])      # só no fim: se a cópia falhar, tenta de novo
    return new


def adopt_horizon_java(info, copy_from_minecraft=(), ram_mb=None):
    """Cria o card para uma instância Java que já existe no Horizon (dict de `instance list`)."""
    from . import horizon
    name = unique_name(info["name"])
    home = info["home"]
    java = info.get("java") or {}
    mc_version = java.get("minecraft", "?")
    loader = ((java.get("loader") or {}).get("kind")) or "vanilla"
    src = util.minecraft_dir()
    for sub in copy_from_minecraft or ():
        s_, d_ = os.path.join(src, sub), os.path.join(home, sub)
        if os.path.isdir(s_) and not os.path.exists(d_):
            shutil.copytree(s_, d_)
    ram_mb = ram_mb or recommended_ram()
    try:
        horizon.set_java_options(info["name"], ram_mb)
    except Exception:
        pass
    cfg = create(name, mc_version, loader, ram_mb, fps_options=False, source="horizon",
                 shared_dir=home)
    cfg["engine"] = "horizon"
    cfg["horizon_instance"] = info["name"]
    save(cfg)
    return cfg
