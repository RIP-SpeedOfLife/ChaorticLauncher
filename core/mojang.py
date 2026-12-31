"""Versões oficiais da Mojang: manifesto, bibliotecas, natives, assets e Java.

Tudo funciona sobre um "Layout" (onde ficam versions/libraries/assets):
  - DADOS: a pasta dados/ do próprio launcher;
  - layout_minecraft(): a pasta .minecraft do launcher oficial (usa as versões que você já tem,
    inclusive Forge, NeoForge, OptiFine e Fabric instalados por fora).
"""
import glob
import json
import os
import re
import subprocess
import shutil
import zipfile
from collections import namedtuple

from . import util
from .util import RUNTIMES

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
RESOURCES_URL = "https://resources.download.minecraft.net/"
JAVA_ALL_URL = ("https://launchermeta.mojang.com/v1/products/java-runtime/"
                "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json")

Layout = namedtuple("Layout", "kind root versions libraries assets")
DADOS = Layout("dados", util.DATA, util.VERSIONS, util.LIBRARIES, util.ASSETS)


def layout_minecraft():
    root = util.minecraft_dir()
    return Layout("minecraft", root, os.path.join(root, "versions"),
                  os.path.join(root, "libraries"), os.path.join(root, "assets"))


def layout_for(cfg):
    return layout_minecraft() if cfg.get("source") == "minecraft" else DADOS


# Versões perdidas/arquivadas (Classic, Indev, Infdev, pre-classic, testes de combate, 2.0 de
# 1º de abril, builds da MineCon...): manifesto do projeto BetterJSONs (MCPHackers), com os
# arquivos guardados pelo Omniarchive. Só entram as que NÃO estão no manifesto da Mojang.
ARCHIVE_URL = "https://mcphackers.org/BetterJSONs/version_manifest_v2.json"
ARCHIVE_TYPES = {"release": "arquivada", "snapshot": "snapshot arquivada", "special": "especial",
                 "april-fools": "1º de abril", "old_alpha": "alpha", "old_beta": "beta"}


def archive_versions():
    """Versões que só existem no arquivo. Esconde as variantes -lwjgl3 (exceto em ARM, onde
    só elas rodam) e as cópias renomeadas de versões que a Mojang ainda oferece."""
    m = util.cached_json(MANIFEST_URL, "version_manifest.json", max_age=1800)
    official_ids = {v["id"] for v in m["versions"]}
    official_times = {v["releaseTime"][:16] for v in m["versions"]}
    a = util.cached_json(ARCHIVE_URL, "archive_manifest.json", max_age=86400)
    arm = util.os_arch() == "arm64"
    by_id = {v["id"]: v for v in a["versions"]}
    out = []
    for v in a["versions"]:
        vid = v["id"]
        if vid in official_ids or v["releaseTime"][:16] in official_times:
            continue
        lw = vid.endswith("-lwjgl3")
        if lw != arm and (vid[:-7] if lw else vid + "-lwjgl3") in by_id:
            continue
        out.append(dict(v, archived=True))
    return out


def version_list(include_snapshots=False, include_old=False, include_archive=False):
    m = util.cached_json(MANIFEST_URL, "version_manifest.json", max_age=1800)
    out = []
    for v in m["versions"]:
        t = v["type"]
        if t == "release" or (include_snapshots and t == "snapshot") or \
                (include_old and t in ("old_beta", "old_alpha")):
            out.append(v)
    if include_archive:
        try:
            out += archive_versions()
        except Exception:
            pass        # sem internet para o arquivo: segue só com as oficiais
        out.sort(key=lambda v: v["releaseTime"], reverse=True)
    return out, m["latest"]


# ---------------------------------------------------------------- regras
def _arch_ok(want):
    a = util.os_arch()
    want = want.lower()
    if want in ("x86", "i386", "i686"):
        return a == "x86"
    if want in ("x86_64", "amd64", "x64"):
        return a == "x64"
    if want in ("arm64", "aarch64"):
        return a == "arm64"
    return True


def rules_allow(rules, features=None) -> bool:
    if not rules:
        return True
    features = features or {}
    allowed = False
    for r in rules:
        match = True
        o = r.get("os")
        if o:
            if "name" in o and o["name"] != util.os_name():
                match = False
            if "arch" in o and not _arch_ok(o["arch"]):
                match = False
        f = r.get("features")
        if f:
            for k, v in f.items():
                if bool(features.get(k)) != v:
                    match = False
        if match:
            allowed = r.get("action") == "allow"
    return allowed


def _native_classifier_ok(name):
    """Bibliotecas novas trazem o SO/arquitetura no classifier (ex.: natives-windows-arm64)."""
    parts = name.split("@")[0].split(":")
    if len(parts) < 4 or not parts[3].startswith("natives-"):
        return True
    cls = parts[3][len("natives-"):]          # windows | windows-x86 | windows-arm64 | linux ...
    osn, _, arch = cls.partition("-")
    if osn in ("macos", "osx"):
        osn = "osx"
    if osn != util.os_name():
        return False
    if arch:
        return _arch_ok(arch)
    return True  # sem arquitetura = x64 (no Windows ARM roda emulado)


# ---------------------------------------------------------------- json da versão
def version_json_path(vid, lay=DADOS):
    return os.path.join(lay.versions, vid, f"{vid}.json")


def installed_versions(lay):
    """Versões que já existem na pasta (com o .json)."""
    out = []
    if not os.path.isdir(lay.versions):
        return out
    for v in os.listdir(lay.versions):
        p = version_json_path(v, lay)
        if os.path.isfile(p):
            out.append((v, os.path.getmtime(p)))
    out.sort(key=lambda x: x[1], reverse=True)
    return [v for v, _ in out]


def fetch_vanilla_json(vid, progress, lay=DADOS):
    path = version_json_path(vid, lay)
    data = util.read_json(path)
    if data:
        return data
    progress(f"Buscando informações da versão {vid}...")
    m = util.cached_json(MANIFEST_URL, "version_manifest.json", max_age=1800)
    entry = next((v for v in m["versions"] if v["id"] == vid), None)
    if entry is None:
        m = util.cached_json(MANIFEST_URL, "version_manifest.json", max_age=0)
        entry = next((v for v in m["versions"] if v["id"] == vid), None)
    if entry is None:
        a = util.cached_json(ARCHIVE_URL, "archive_manifest.json", max_age=86400)
        entry = next((v for v in a["versions"] if v["id"] == vid), None)
    if entry is None:
        raise ValueError(f"Versão {vid} não encontrada nem na pasta, nem na Mojang, nem no "
                         "arquivo de versões perdidas.")
    util.download_file(entry["url"], path, entry.get("sha1"))
    return util.read_json(path)


def merge_versions(child, parent):
    """Junta um perfil de loader (inheritsFrom) com a versão pai. Bibliotecas do filho vencem."""
    merged = dict(parent)
    for k, v in child.items():
        if k in ("libraries", "arguments", "inheritsFrom"):
            continue
        merged[k] = v
    seen = {}
    libs = []
    for lib in child.get("libraries", []) + parent.get("libraries", []):
        key = util.lib_key(lib["name"])
        # natives têm a mesma chave base, mas precisam continuar separados
        if "natives" in lib or "rules" in lib or ":natives-" in lib["name"]:
            key += "|" + lib["name"] + "|" + str(lib.get("rules")) + "|" + str(lib.get("natives"))
        if key in seen:
            continue
        seen[key] = True
        libs.append(lib)
    merged["libraries"] = libs
    if "arguments" in parent or "arguments" in child:
        pa = parent.get("arguments", {})
        ca = child.get("arguments", {})
        merged["arguments"] = {
            "game": pa.get("game", []) + ca.get("game", []),
            "jvm": pa.get("jvm", []) + ca.get("jvm", []),
            "default-user-jvm": pa.get("default-user-jvm") or ca.get("default-user-jvm") or [],
        }
        # Forge 1.12 e afins: filho com minecraftArguments sobre pai novo
        if "minecraftArguments" in child and "arguments" not in child:
            merged.pop("arguments", None)
    merged["id"] = child["id"]
    merged["_chain"] = [child["id"]] + parent.get("_chain", [parent["id"]])
    return merged


def _plain_args(items):
    """Argumentos no formato oficial. Outros launchers trocam "value" por "values" (até para os
    argumentos sem regra) e "rules" por "compatibilityRules"."""
    out = []
    for a in items if isinstance(items, list) else []:
        if isinstance(a, str):
            out.append(a)
            continue
        if not isinstance(a, dict):
            continue
        v = a.get("value") if a.get("value") is not None else a.get("values")
        v = [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
        rules = a.get("rules") or a.get("compatibilityRules")
        if v:
            out += [{"rules": rules, "value": v}] if rules else v
    return out


def normalize(data):
    """Deixa o .json de versão escrito por outro launcher igual aos da Mojang."""
    data = {k: v for k, v in data.items() if v is not None}
    if isinstance(data.get("arguments"), dict):
        data["arguments"] = {k.lower(): v if k.lower() == "default-user-jvm" else _plain_args(v)
                             for k, v in data["arguments"].items()}
    libs = []
    for lib in data.get("libraries", []):
        lib = {k: v for k, v in lib.items() if v is not None}
        dl = {k: v for k, v in (lib.get("downloads") or {}).items() if v}
        for old, new in (("artifact", "artifact"), ("classifies", "classifiers"),
                         ("classifiers", "classifiers")):
            if isinstance(lib.get(old), dict) and new not in dl:
                dl[new] = lib[old]
        if dl:
            lib["downloads"] = dl
        libs.append(lib)
    data["libraries"] = libs
    return data


def resolve_version(vid, progress, lay=DADOS):
    """Carrega o JSON final (já mesclado) de uma versão vanilla ou com loader."""
    data = util.read_json(version_json_path(vid, lay))
    if data is None:
        data = fetch_vanilla_json(vid, progress, lay)
    data = normalize(data)
    if "inheritsFrom" in data:
        parent = resolve_version(data["inheritsFrom"], progress, lay)
        data = merge_versions(data, parent)
    else:
        data["_chain"] = [data["id"]]
    data["_jar"] = _pick_jar(data, lay)
    return data


def _pick_jar(vjson, lay):
    """Igual ao launcher oficial: usa o .jar da própria pasta da versão (Forge/OptiFine colocam
    lá uma cópia); se não houver, o .jar da versão pai (vanilla)."""
    if vjson.get("jar"):
        return vjson["jar"]
    for vid in vjson.get("_chain", [vjson["id"]]):
        if os.path.isfile(os.path.join(lay.versions, vid, f"{vid}.jar")):
            return vid
    return vjson["_chain"][-1]


def base_game_version(vid, lay=DADOS):
    """Versão do Minecraft por trás de um perfil (ex.: neoforge-21.1.228 -> 1.21.1)."""
    seen = set()
    while vid not in seen:
        seen.add(vid)
        d = util.read_json(version_json_path(vid, lay))
        if not d or "inheritsFrom" not in d:
            return vid if not d or _OFFICIAL.fullmatch(vid) else _inner_version(vid, d, lay) or vid
        vid = d["inheritsFrom"]
    return vid


_OFFICIAL = re.compile(r"\d+\.\d+(\.\d+)?(-(pre|rc|snapshot)-?\d+)?|\d\dw\d\d\w+|[abc]\d[\w.-]*|rd-\w+")


def _inner_version(vid, d, lay):
    """Versão com nome próprio e tudo junto (como as do TLauncher): o número está dentro do jogo."""
    try:
        with zipfile.ZipFile(os.path.splitext(version_json_path(vid, lay))[0] + ".jar") as z:
            v = json.loads(z.read("version.json")).get("id")
            if isinstance(v, str) and v:
                return v.split(" / ")[0]
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile):
        pass
    args = (d.get("arguments") or {}).get("game") or (d.get("minecraftArguments") or "").split()
    if "--fml.mcVersion" in args[:-1]:
        return args[args.index("--fml.mcVersion") + 1]
    return next((l["name"].split(":")[2] for l in d.get("libraries", [])
                 if l.get("name", "").startswith("net.fabricmc:intermediary:")), None)


def detect_loader(vid, lay=DADOS):
    d = util.read_json(version_json_path(vid, lay)) or {}
    s = (vid + " " + d.get("mainClass", "") + " " +
         " ".join(l.get("name", "") for l in d.get("libraries", [])[:60])).lower()
    if "neoforge" in s or "net.neoforged" in s:
        return "neoforge"
    if "quilt" in s:
        return "quilt"
    if "fabric" in s:
        return "fabric"
    if "forge" in s:
        return "forge"
    if "optifine" in s:
        return "optifine"
    return "vanilla"


# ---------------------------------------------------------------- bibliotecas
def library_entries(vjson, lay=DADOS):
    """Retorna lista de (url, caminho, sha1, size, tipo). tipo: 0=normal, 1=native novo (vai no
    classpath e é extraído), 2=native antigo/classifier (só é extraído).
    url pode ser None: biblioteca que só existe localmente (OptiFine, Forge processado)."""
    out = []
    osn = util.os_name()
    for lib in vjson.get("libraries", []):
        if not rules_allow(lib.get("rules")):
            continue
        name = lib["name"]
        if not _native_classifier_ok(name):
            continue
        dl = lib.get("downloads", {})
        art = dl.get("artifact")
        is_new_native = ":natives-" in name
        if art is not None:
            path = os.path.join(lay.libraries, art.get("path") or util.maven_path(name))
            out.append((art.get("url") or None, path, art.get("sha1"), art.get("size"),
                        1 if is_new_native else 0))
        elif "natives" not in lib:
            rel = util.maven_path(name)
            base = lib.get("url")
            url = None
            if base is not None or not dl:
                base = base or "https://libraries.minecraft.net/"
                url = (base if base.endswith("/") else base + "/") + rel
                if lib.get("url") is None and not lib.get("sha1") and "optifine" in name.lower():
                    url = None  # OptiFine nunca está em repositório público
            out.append((url, os.path.join(lay.libraries, rel), lib.get("sha1"), lib.get("size"),
                        1 if is_new_native else 0))
        # natives no formato antigo (classifiers)
        nat = lib.get("natives", {}).get(osn)
        if nat:
            nat = nat.replace("${arch}", "64" if util.os_arch() != "x86" else "32")
            c = dl.get("classifiers", {}).get(nat)
            if c:
                path = os.path.join(lay.libraries, c.get("path") or util.maven_path(f"{name}:{nat}"))
                out.append((c.get("url") or None, path, c.get("sha1"), c.get("size"), 2))
            elif not dl:
                rel = util.maven_path(f"{name}:{nat}")
                base = lib.get("url") or "https://libraries.minecraft.net/"
                out.append((base.rstrip("/") + "/" + rel, os.path.join(lay.libraries, rel),
                            None, None, 2))
    return out


def download_libraries(entries, progress):
    jobs, missing = [], []
    for url, path, sha1, size, _ in entries:
        if os.path.isfile(path):
            # arquivo presente com tamanho certo: não baixa de novo
            if size is None or os.path.getsize(path) == size or not url:
                continue
        if url:
            jobs.append((url, path, sha1, size))
        else:
            missing.append(path)
    util.download_many(jobs, progress, "Baixando bibliotecas")
    if missing:
        raise FileNotFoundError(
            "Faltam bibliotecas que não podem ser baixadas automaticamente (OptiFine/Forge). "
            "Abra essa versão uma vez pelo launcher oficial ou rode o instalador de novo.\n\n"
            + "\n".join(missing[:5]))


def extract_natives(entries, natives_dir):
    if os.path.isdir(natives_dir):
        shutil.rmtree(natives_dir, ignore_errors=True)
    os.makedirs(natives_dir, exist_ok=True)
    exts = (".dll", ".so", ".dylib", ".jnilib")
    for _, path, _, _, kind in entries:
        if kind == 0 or not os.path.isfile(path):
            continue
        try:
            with zipfile.ZipFile(path) as z:
                for n in z.namelist():
                    if n.startswith("META-INF") or not n.lower().endswith(exts):
                        continue
                    target = os.path.join(natives_dir, os.path.basename(n))
                    with z.open(n) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            pass


def jar_path(vjson, lay=DADOS):
    j = vjson["_jar"]
    return os.path.join(lay.versions, j, f"{j}.jar")


def classpath(vjson, lay=DADOS, entries=None):
    cp = []
    for url, path, _, _, kind in (entries if entries is not None else library_entries(vjson, lay)):
        if kind == 2:
            continue
        if path not in cp:
            cp.append(path)
    cp.append(jar_path(vjson, lay))
    return cp


# ---------------------------------------------------------------- assets
def install_assets(vjson, progress, lay=DADOS):
    ai = vjson.get("assetIndex")
    if not ai:
        return None
    idx_path = os.path.join(lay.assets, "indexes", f"{ai['id']}.json")
    if ai.get("url"):
        try:
            util.download_file(ai["url"], idx_path, ai.get("sha1"))
        except Exception:
            if not os.path.isfile(idx_path):
                raise
    idx = util.read_json(idx_path)
    jobs = []
    for name, obj in idx["objects"].items():
        h = obj["hash"]
        jobs.append((RESOURCES_URL + h[:2] + "/" + h,
                     os.path.join(lay.assets, "objects", h[:2], h), h, obj.get("size")))
    util.download_many(jobs, progress, "Baixando sons e texturas")
    # versões antigas usam assets "virtuais" (até 1.7.2) ou na pasta resources (até 1.5)
    if idx.get("virtual") or idx.get("map_to_resources"):
        vdir = os.path.join(lay.assets, "virtual", ai["id"])
        for name, obj in idx["objects"].items():
            h = obj["hash"]
            dst = os.path.join(vdir, name)
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(lay.assets, "objects", h[:2], h), dst)
    return idx


def copy_legacy_resources(vjson, game_dir, lay=DADOS):
    """Versões até 1.5 leem sons de <pasta do jogo>/resources."""
    ai = vjson.get("assetIndex") or {}
    idx = util.read_json(os.path.join(lay.assets, "indexes", f"{ai.get('id')}.json")) or {}
    if not idx.get("map_to_resources"):
        return
    for name, obj in idx["objects"].items():
        h = obj["hash"]
        dst = os.path.join(game_dir, "resources", name)
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(lay.assets, "objects", h[:2], h), dst)


# ---------------------------------------------------------------- instalação completa
def install_version(vid, progress, lay=DADOS):
    vjson = resolve_version(vid, progress, lay)
    jar = jar_path(vjson, lay)
    c = vjson.get("downloads", {}).get("client")
    if not os.path.isfile(jar):
        if not c:
            raise FileNotFoundError(f"O jogo ({os.path.basename(jar)}) não existe e não pode ser "
                                    "baixado.")
        progress("Baixando o jogo...", None)
        util.download_file(c["url"], jar, c.get("sha1"), c.get("size"))
    entries = library_entries(vjson, lay)
    download_libraries(entries, progress)
    logging = vjson.get("logging", {}).get("client", {}).get("file")
    if logging:
        lp = os.path.join(lay.assets, "log_configs", logging["id"])
        try:
            util.download_file(logging["url"], lp, logging.get("sha1"))
        except Exception:
            if not os.path.isfile(lp):
                raise
    install_assets(vjson, progress, lay)
    java = ensure_java(vjson.get("javaVersion", {}).get("component", "jre-legacy"), progress)
    return vjson, entries, java


# ---------------------------------------------------------------- Java (runtime oficial da Mojang)
def _java_platform():
    o, a = util.os_name(), util.os_arch()
    if o == "windows":
        return {"x64": "windows-x64", "x86": "windows-x86", "arm64": "windows-arm64"}[a]
    if o == "osx":
        return "mac-os-arm64" if a == "arm64" else "mac-os"
    return "linux" if a != "x86" else "linux-i386"


def _bin(root):
    if util.os_name() == "windows":
        return os.path.join(root, "bin", "javaw.exe")
    if util.os_name() == "osx":
        return os.path.join(root, "jre.bundle", "Contents", "Home", "bin", "java")
    return os.path.join(root, "bin", "java")


def java_exe(component):
    return _bin(os.path.join(RUNTIMES, component))


def official_java(component):
    """Java que o launcher oficial já baixou (Microsoft Store ou instalador clássico)."""
    plat = _java_platform()
    roots = [os.path.join(util.minecraft_dir(), "runtime")]
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        roots += glob.glob(os.path.join(local, "Packages", "Microsoft.4297127D64EC6_*",
                                        "LocalCache", "Local", "runtime"))
    for r in roots:
        exe = _bin(os.path.join(r, component, plat, component))
        if os.path.isfile(exe):
            return exe
    return None


JAVA_MAJOR = {"jre-legacy": 8, "java-runtime-alpha": 16, "java-runtime-beta": 17,
              "java-runtime-gamma": 17, "java-runtime-gamma-snapshot": 17,
              "java-runtime-delta": 21, "java-runtime-epsilon": 25}


def _is_musl():
    try:
        import platform
        return platform.libc_ver()[0] != "glibc" and bool(
            glob.glob("/lib/ld-musl-*") or glob.glob("/usr/lib/ld-musl-*"))
    except Exception:
        return False


def system_java(major):
    """Java instalado pela distro (OpenJDK) com a versão certa, ou None."""
    pats = [f"/usr/lib/jvm/*{major}*/bin/java", f"/usr/lib64/jvm/*{major}*/bin/java",
            f"/usr/lib/jvm/java-{major}*/jre/bin/java", f"/opt/*jdk*{major}*/bin/java"]
    for p in pats:
        for j in sorted(glob.glob(p)):
            if os.access(j, os.X_OK):
                return j
    j = shutil.which("java")
    if j:
        try:
            out = subprocess.run([j, "-version"], capture_output=True, text=True).stderr
            m = re.search(r'version "(\d+)(?:\.(\d+))?', out)
            if m:
                v = int(m.group(1)) if m.group(1) != "1" else int(m.group(2) or 8)
                if v == major or (major >= 17 and v >= major):
                    return j
        except OSError:
            pass
    return None


def java_whole(home):
    """O Java tem a máquina virtual e as classes? Um download interrompido ou um antivírus deixa só
    parte dos arquivos, e o java existir não basta."""
    vm = [os.path.join(home, *p) for p in (
        ("bin", "server", "jvm.dll"), ("bin", "client", "jvm.dll"), ("lib", "server", "libjvm.so"),
        ("lib", "server", "libjvm.dylib"))]
    if glob.glob(os.path.join(glob.escape(home), "**", "rt.jar"), recursive=True):       # Java 8
        return any(os.path.isfile(x) for x in vm) or bool(
            glob.glob(os.path.join(glob.escape(home), "**", "*jvm.*"), recursive=True))
    return any(os.path.isfile(x) for x in vm) and os.path.isfile(os.path.join(home, "lib", "modules"))


def ensure_java(component, progress, custom=True):
    """custom=False: ignora o Java que o usuário escolheu nas Configurações."""
    chosen = custom and (os.environ.get("CHAORTIC_JAVA") or util.read_json(
        os.path.join(util.DATA, "settings.json"), {}).get("java_path"))
    if chosen and os.path.isfile(chosen):
        return chosen
    if util.os_name() == "linux" and (util.os_arch() != "x64" or _is_musl() or
                                      os.path.exists("/etc/NIXOS")):
        # a Mojang só tem Java para Linux x64 com glibc: aqui usamos o da distro
        major = JAVA_MAJOR.get(component, 21)
        j = system_java(major)
        if j:
            return j
        raise RuntimeError(
            f"Este Linux ({'musl' if _is_musl() else util.os_arch()}) precisa do Java {major} "
            f"da sua distro. Instale o OpenJDK {major} (ex.: sudo apk add openjdk{major} / "
            f"sudo apt install openjdk-{major}-jre) e tente de novo.")
    exe = java_exe(component)
    marker = os.path.join(RUNTIMES, component, ".ok")
    home = os.path.dirname(os.path.dirname(exe))
    if os.path.isfile(exe) and os.path.isfile(marker) and java_whole(home):
        return exe
    off = official_java(component)
    if off and java_whole(os.path.dirname(os.path.dirname(off))):
        return off
    progress(f"Baixando Java ({component})...", None)
    allj = util.get_json(JAVA_ALL_URL)
    plat = allj.get(_java_platform(), {})
    lst = plat.get(component) or []
    if not lst and _java_platform() == "mac-os-arm64":
        lst = allj.get("mac-os", {}).get(component) or []   # Java antigo: roda pelo Rosetta
    if not lst:
        raise RuntimeError(f"A Mojang não oferece o Java '{component}' para este sistema.")
    man = util.get_json(lst[0]["manifest"]["url"])
    root = os.path.join(RUNTIMES, component)
    jobs, execs, links = [], [], []
    for rel, info in man["files"].items():
        p = os.path.join(root, rel)
        if info["type"] == "directory":
            os.makedirs(p, exist_ok=True)
        elif info["type"] == "file":
            raw = info["downloads"]["raw"]
            jobs.append((raw["url"], p, raw.get("sha1"), raw.get("size")))
            if info.get("executable"):
                execs.append(p)
        elif info["type"] == "link" and util.os_name() != "windows":
            links.append((info.get("target", ""), p))
    util.download_many(jobs, progress, "Baixando Java")
    for p in execs:
        try:
            os.chmod(p, 0o755)
        except OSError:
            pass
    for target, p in links:              # Linux/Mac: o Java da Mojang tem alguns atalhos
        try:
            if target and not os.path.lexists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                os.symlink(target, p)
        except OSError:
            pass
    if not java_whole(home):
        raise RuntimeError("O Java baixado está sem arquivos. Um antivírus pode estar apagando o jvm.dll: "
                           "olhe o histórico de proteção dele.")
    open(marker, "w").close()
    return exe


def java_major(vjson):
    return int(vjson.get("javaVersion", {}).get("majorVersion", 8))
