"""Otimizar Minecraft: o que deixa UMA instância (ou servidor) mais leve, e como desfazer.

Quatro frentes: mods de desempenho escolhidos por função, configurações de vídeo (options.txt),
memória e argumentos do Java. O que foi mudado fica anotado em cfg["boost"]."""
import os
import re
import threading
from collections import namedtuple

from . import i18n, instances, modmanager, modrinth, server, util

LOADERS = ("fabric", "quilt", "neoforge", "forge")
# mods: slugs no Modrinth, o preferido primeiro; vale o primeiro que existir para a versão
Part = namedtuple("Part", "key title desc mods on side")
PARTS = [
    Part("engine", "Desenho do mundo", "É o que mais dá FPS: troca o motor que desenha os blocos.",
         ("sodium", "embeddium"), True, "client"),
    Part("logic", "Lógica do jogo", "Mobs, física, funis e redstone gastam menos processador, com o "
         "mesmo resultado.", ("lithium", "radium"), True, "both"),
    Part("memory", "Menos memória", "Os modelos dos blocos ocupam bem menos RAM.",
         ("ferrite-core",), True, "both"),
    Part("hidden", "O que está atrás da parede", "Mobs, baús e placas que você não vê não são "
         "desenhados.", ("entityculling",), True, "client"),
    Part("faces", "Faces escondidas", "Pula os lados de folhas e blocos que ninguém vê.",
         ("moreculling", "cull-less-leaves"), True, "client"),
    Part("hud", "Barra, textos e itens", "Acelera a tela de cima do jogo, placas, mapas e itens no "
         "chão.", ("immediatelyfast",), True, "client"),
    Part("chests", "Baús, placas e camas", "Depósitos cheios de baús param de derrubar o FPS.",
         ("better-block-entities", "ebe"), True, "client"),
    Part("particles", "Partículas", "As que estão fora da tela não são desenhadas.",
         ("particle-core",), True, "client"),
    Part("small", "Contas repetidas", "Corta várias contas pequenas que o jogo refaz a cada quadro.",
         ("badoptimizations",), True, "client"),
    Part("chunks", "Gerar e carregar chunks", "Usa todos os núcleos do processador em lugares novos.",
         ("c2me-fabric", "c2me-neoforge", "noisium"), True, "both"),
    Part("light", "Luz do mundo", "A iluminação é calculada muito mais rápido.",
         ("scalablelux", "starlight"), True, "both"),
    Part("structures", "Vilas e estruturas", "Menos travada quando nasce uma estrutura grande.",
         ("structure-layout-optimizer",), True, "both"),
    Part("xp", "Bolinhas de XP", "Várias viram uma só: farms de XP param de travar.",
         ("clumps",), True, "both"),
    Part("start", "Abrir o jogo", "Carrega mais rápido e conserta vazamentos de memória.",
         ("modernfix", "memoryleakfix"), True, "both"),
    Part("world", "Abrir o mundo", "Entra no mundo sem carregar chunks à toa no nascimento.",
         ("ksyxis",), True, "both"),
    Part("quit", "Sair do mundo", "Volta para o menu na hora e salva o mundo por trás.",
         ("fastquit",), True, "client"),
    Part("packs", "Pacotes de texturas", "Carregam por trás, sem a tela vermelha da Mojang.",
         ("rrls",), True, "client"),
    Part("net", "Rede", "Multiplayer com menos processador e menos dados.", ("krypton",), True,
         "both"),
    Part("ping", "Servidor por número (IP)", "Entrar por um IP não trava mais por alguns segundos.",
         ("fast-ip-ping",), True, "client"),
    Part("away", "Jogo em segundo plano", "Gasta quase nada enquanto você está em outra janela.",
         ("dynamic-fps",), True, "client"),
    Part("menu", "Mais opções de vídeo", "Liga e desliga animações, névoa, chuva e outros detalhes.",
         ("sodium-extra",), True, "client"),
    Part("options", "Tela de vídeo organizada", "As opções do Sodium separadas por mod e com busca.",
         ("reeses-sodium-options",), True, "client"),
    Part("redstone", "Pó de redstone", "Circuitos grandes travam menos. Muda a ordem dos updates: "
         "algumas máquinas técnicas podem parar.", ("alternate-current",), False, "both"),
    Part("despawn", "Mobs que nunca somem", "Mobs que pegaram um item voltam a sumir, e não se "
         "acumulam.", ("lmd",), False, "both"),
    Part("nvidia", "Motor extra para NVIDIA", "Só para GTX 16xx, RTX e mais novas. Ajuda em "
         "distâncias bem grandes.", ("nvidium",), False, "client"),
    Part("meter", "Medidor de lag", "Mostra o que está pesando com /spark. Não dá FPS.",
         ("spark",), False, "both"),
    Part("shaders", "Shaders", "Para usar shaders. Eles gastam FPS.", ("iris", "oculus"), False,
         "client"),
    Part("far", "Enxergar muito longe", "Terreno simples além da distância normal. Usa mais memória e "
         "disco.", ("distanthorizons",), False, "client"),
    Part("crowd", "Muitos jogadores", "Menos trabalho do servidor por jogador.", ("vmp-fabric",),
         True, "server"),
    Part("server", "Servidor cheio de mobs", "Ajusta sozinho mobs e distâncias quando o servidor "
         "pesa. Muda um pouco o jogo.", ("servercore",), False, "server"),
]
BY_KEY = {p.key: p for p in PARTS}
SAME = {"c2mefabric": "c2me", "c2meneoforge": "c2me", "vmpfabric": "vmp", "lmd": "letmedespawn",
        "ebe": "enhancedblockentities"}


def _norm(s):
    s = re.sub(r"[^a-z0-9]", "", (s or "").lower())
    return SAME.get(s, s)


# ------------------------------------------------------------------ alvo
class Target:
    """Uma instância ou um servidor, com o que a otimização precisa saber dele."""

    def __init__(self, kind, name):
        self.kind, self.name = kind, name
        self.reload()
        c = self.cfg
        self.mc = c.get("mc_version") or ""
        self.loader = c.get("loader") if kind == "client" else c.get("kind")
        self.mods_dir = instances.mods_dir(name) if kind == "client" else os.path.join(
            server.server_dir(name), "mods")
        self.horizon = c.get("engine") == "horizon"
        self.shared = kind == "client" and bool(c.get("game_dir")) and not self.horizon

    def reload(self):
        self.cfg = instances.get(self.name) if self.kind == "client" else server.get(self.name)
        if not self.cfg:
            raise LookupError(self.name)

    @property
    def record(self):
        r = self.cfg.get("boost")
        return r if isinstance(r, dict) else {}

    def change(self, **k):
        """Grava campos no arquivo atual da instância/servidor."""
        self.reload()
        if self.kind == "client":
            self.cfg = instances.update(self.name, **k) or self.cfg
        else:
            self.cfg.update(k)
            server.save(self.cfg)

    def note(self, **k):
        self.reload()
        r = {**self.record, **k}
        self.change(boost={a: b for a, b in r.items() if b not in (None, [], {})})

    def can_mods(self):
        return self.loader in LOADERS

    def parts(self):
        return [p for p in PARTS if p.side in ("both", self.kind)]


def targets():
    """[(tipo, nome, texto)] do que dá para otimizar."""
    out = []
    for c in sorted(instances.list_instances(), key=lambda c: -(c.get("last_played") or 0)):
        if c.get("loader") != "horizon":            # o motor em Rust não usa mods nem Java
            out.append(("client", c["name"], f"{c['name']}  ({c.get('loader')} "
                                             f"{c.get('mc_version')})"))
    for c in server.list_servers():
        if c.get("kind") in LOADERS:
            out.append(("server", c["name"], f"🖥 {c['name']}  ({c.get('kind')} "
                                             f"{c.get('mc_version')})"))
    return out


# ------------------------------------------------------------------ mods
def active(t):
    """{parte: nome do mod} do que já está ligado, instalado pelo launcher ou à mão."""
    got = {}
    for m in modmanager.list_mods(t.mods_dir):
        if m["enabled"]:
            for i in [m.get("id"), *m.get("provides", [])]:
                if i:
                    got.setdefault(_norm(i), m.get("name") or m["file"])
    return {p.key: next(got[_norm(s)] for s in p.mods if _norm(s) in got)
            for p in PARTS if any(_norm(s) in got for s in p.mods)}


def _troubles(t):
    return {(p["kind"], p["mod"]["file"], p.get("dep")): p["text"]
            for p in modmanager.problems(modmanager.list_mods(t.mods_dir), t.mc)}


def install_mods(t, keys, progress):
    """Instala as partes pedidas, uma a uma. A que não combinar com o resto sai na hora.
    Devolve (instalados [nome], já tinha [nome], pulados [(título, motivo)])."""
    if not t.can_mods():
        raise RuntimeError("Mods de desempenho precisam de uma instância com Fabric, Quilt, Forge "
                           "ou NeoForge.")
    os.makedirs(t.mods_dir, exist_ok=True)
    if any("optifine" in m["file"].lower() and m["enabled"]
           for m in modmanager.list_mods(t.mods_dir)):
        raise RuntimeError("O OptiFine está ligado nesta instância e não funciona com estes mods. "
                           "Desligue ele na aba Mods e tente de novo.")
    parts = [p for p in t.parts() if p.key in keys]
    added, had, skipped = [], [], []
    now = active(t)
    for n, p in enumerate(parts):
        progress(f"Otimizando: {p.title}", n / len(parts))
        if p.key in now:
            had.append(now[p.key])
            continue
        before = {m["file"] for m in modmanager.list_mods(t.mods_dir)}
        trouble = _troubles(t)
        why, new = "", []
        try:
            for slug in p.mods:
                try:
                    modmanager.install_with_deps(slug, t.mc, t.loader, t.mods_dir, progress)
                    break
                except LookupError:
                    continue
            else:
                skipped.append((p.title, "ainda não existe para esta versão"))
                continue
            why = next((x for k, x in _troubles(t).items() if k not in trouble), "")
        finally:
            # mesmo se a internet cair no meio: ou a parte entra inteira, ou não entra
            new = [m for m in modmanager.list_mods(t.mods_dir) if m["file"] not in before]
            done = new and not why and p.key in active(t)
            if done:
                t.note(mods=[*t.record.get("mods", []), *(m["file"] for m in new)])
            else:
                for m in new:
                    modmanager.uninstall(m)
        if done:
            added.append(active(t)[p.key])
        else:
            skipped.append((p.title, why or "não combinou com os outros mods"))
    progress("Mods de desempenho prontos", 1.0)
    return added, had, skipped


def remove_mods(t):
    """Tira só o que a otimização pôs. O que outro mod seu precisa fica."""
    mine = {f.replace(".disabled", "") for f in t.record.get("mods", [])}
    mods = modmanager.list_mods(t.mods_dir)
    go = [m for m in mods if m["file"].replace(".disabled", "") in mine]
    kept = []
    while True:
        rest = [m for m in mods if m not in go]
        need = next((m for m in go if modmanager.dependents([m, *rest], m)), None)
        if need is None:
            break
        go.remove(need)
        kept.append(need["name"])
    for m in go:
        modmanager.uninstall(m)
    t.note(mods=None)
    return [m["name"] for m in go], kept


def fps_pack(name, progress, fps=True, shaders=False, far=False):
    """O pacote de uma instância nova (ou do botão da aba Mods): (instalados, pulados)."""
    t = Target("client", name)
    keys = {p.key for p in PARTS if p.on} if fps else set()
    added, _had, skipped = install_mods(
        t, keys | ({"shaders"} if shaders else set()) | ({"far"} if far else set()), progress)
    return added, [f"{i18n.tr(a)} ({i18n.tr(b)})" for a, b in skipped]


# ------------------------------------------------------------------ vídeo
_WEAK = {"renderDistance": 5, "simulationDistance": 5, "biomeBlendRadius": 0, "mipmapLevels": 0,
         "entityDistanceScaling": .5, "weatherRadius": 3, "cloudRange": 2, "maxAnisotropyBit": 0,
         "textureFiltering": 0, "menuBackgroundBlurriness": 0, "particles": 2,
         "renderClouds": "false", "entityShadows": "false", "graphicsMode": 0,
         "fancyGraphics": "false", "cutoutLeaves": "false", "improvedTransparency": "false",
         "vignette": "false", "enableVsync": "false", "maxFps": 260}
_FAST = {**_WEAK, "renderDistance": 8, "simulationDistance": 6, "biomeBlendRadius": 1,
         "mipmapLevels": 2, "entityDistanceScaling": .75, "weatherRadius": 5, "cloudRange": 32,
         "particles": 1, "renderClouds": "fast", "vignette": None}
_FAIR = {"renderDistance": 12, "simulationDistance": 8, "biomeBlendRadius": 2, "cloudRange": 64,
         "weatherRadius": 8, "menuBackgroundBlurriness": 2, "renderClouds": "fast",
         "improvedTransparency": "false", "graphicsMode": 1}
LEVELS = {"weak": ("PC bem fraco", "Tudo no mínimo: o jogo fica simples, mas roda.", _WEAK),
          "fast": ("Mais FPS", "Distância menor e folhas, nuvens e partículas mais simples.", _FAST),
          "fair": ("Equilibrado", "Mantém a cara do jogo e tira só o que custa caro.", _FAIR)}
_UP = {"maxFps", "particles"}                       # nestes, o número MAIOR é o mais leve
_CLOUDS = {"true": 0, "fancy": 0, "fast": 1, "false": 2}


def options_file(t):
    return os.path.join(instances.game_dir(t.name), "options.txt")


def read_options(t):
    try:
        with open(options_file(t), encoding="utf-8", errors="surrogateescape", newline="") as f:
            return f.read()
    except OSError:
        return ""


def _parse(text):
    return dict(ln.split(":", 1) for ln in text.splitlines() if ":" in ln)


def lighter(key, want, now):
    """O valor a gravar, no formato que esta versão usa; None se o de agora já é tão leve quanto."""
    if want is None:
        return None
    quoted, cur = now.startswith('"'), now.strip('"')
    if key == "renderClouds":
        if cur not in _CLOUDS or _CLOUDS[cur] >= _CLOUDS[want]:
            return None
        return f'"{want}"' if quoted else want
    if isinstance(want, str):
        return want if cur in ("true", "false") and cur != want else None
    try:
        v = float(cur)
    except ValueError:
        return None
    if (v >= want) if key in _UP else (v <= want):
        return None
    return str(float(want)) if "." in cur else str(int(want)) if float(want).is_integer() else None


def _write_options(t, changes):
    text = read_options(t)
    end = "\r\n" if "\r\n" in text else "\n"
    out = []
    for ln in text.splitlines():
        k = ln.split(":", 1)[0]
        out.append(f"{k}:{changes[k]}" if ":" in ln and k in changes else ln)
    path = options_file(t)
    with open(path + ".tmp", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(end.join(out) + end)
    os.replace(path + ".tmp", path)


def set_video(t, level):
    """Só muda linhas que o próprio jogo escreveu, e nunca deixa mais pesado do que estava.
    Devolve quantas mudaram, ou None se o jogo nunca foi aberto (aí vale o arquivo inicial)."""
    now = _parse(read_options(t))
    if not now:
        instances.write_fps_options(t.name)
        return None
    if t.record.get("video"):                       # trocar de nível parte do original
        undo_video(t)
        now = _parse(read_options(t))
    new = {k: v for k, want in LEVELS[level][2].items() if k in now
           for v in [lighter(k, want, now[k])] if v is not None}
    if new and "graphicsPreset" in now:
        new["graphicsPreset"] = '"custom"'
    t.note(video={"level": level, "old": {k: now[k] for k in new}, "new": new})
    if new:
        _write_options(t, new)
    return len(new)


def undo_video(t):
    """O que você mexeu depois, dentro do jogo, fica como está."""
    v, now = t.record.get("video") or {}, _parse(read_options(t))
    back = {k: o for k, o in v.get("old", {}).items() if now.get(k) == v.get("new", {}).get(k)}
    if back:
        _write_options(t, back)
    t.note(video=None)
    return len(back)


# ------------------------------------------------------------------ memória e Java
def good_ram(t):
    """Memória que a instância usa bem, sem passar da metade do PC (aí ele é que trava)."""
    mods = [m for m in modmanager.list_mods(t.mods_dir) if m["enabled"]]
    need = 3072 if len(mods) < 30 else 4096 if len(mods) < 90 else 6144 if len(mods) < 200 else 8192
    if "far" in active(t):
        need += 2048
    return max(2048, min(need, util.total_ram_mb() // 2 // 512 * 512))


def _set_ram(t, mb):
    if t.horizon:
        from . import horizon
        horizon.set_java_options(t.cfg.get("horizon_instance", t.name), mb, None)
    t.change(ram_mb=mb)


def set_ram(t, mb):
    old = int(t.cfg.get("ram_mb", 0) or 0)
    if old == mb:
        return
    _set_ram(t, mb)
    t.note(ram={"old": t.record.get("ram", {}).get("old", old), "new": mb})


def java_flags(vjson, major, ram, base):
    """Os argumentos que a própria Mojang usa nesta versão (a partir da 26.x), sem os de memória.
    Sem essa lista, os do launcher (base)."""
    from . import mojang
    out = []
    for a in (vjson.get("arguments") or {}).get("default-user-jvm") or []:
        if isinstance(a, dict):
            rules = a.get("rules")
            top = [r for r in rules or [] if "max" in ((r.get("os") or {}).get("versionRange") or {})]
            if rules and (len(top) == len(rules) or not mojang.rules_allow(
                    [r for r in rules if r not in top], {})):
                continue                            # regra para Windows antigo
            v = a.get("value")
            out += v if isinstance(v, list) else [v]
        else:
            out.append(a)
    out = [a for a in out if isinstance(a, str) and not a.startswith(("-Xm", "-Xs"))
           and a != "-XX:+AlwaysPreTouch"]          # reservaria a memória toda ao abrir
    if major < 25:
        out = [a for a in out if "CompactObjectHeaders" not in a]
    if not out:
        return list(base)
    if ram < 3072 or major < 21:                    # o ZGC precisa de folga
        out = [a for a in out if a != "-XX:+UseZGC"]
        return list(base) + [a for a in out if a not in base]
    return out + [a for a in base if a.startswith("-D")]


# ------------------------------------------------------------------ tudo de uma vez
def optimize_all(t, keys, level, progress):
    """Devolve as linhas do relatório."""
    out = []
    if t.can_mods():
        added, had, skipped = install_mods(t, keys, progress)
        out += [f"✔ {n}" for n in added]
        if had:
            out.append(f"• Já tinha: {', '.join(had)}")
        out += [f"✖ {a}: {b}" for a, b in skipped]
    else:
        out.append("• Esta instância não aceita mods. O maior ganho está neles: crie uma com Fabric.")
    if t.kind == "client":
        n = set_video(t, level)
        out.append("✔ Vídeo: pronto para a primeira vez que o jogo abrir" if n is None else
                   f"✔ Vídeo: {n} opções mais leves" if n else "• Vídeo: já estava leve")
        mb = good_ram(t)
        if int(t.cfg.get("ram_mb", 0) or 0) < mb:
            set_ram(t, mb)
            out.append(f"✔ Memória: {mb / 1024:g} GB")
        if not t.horizon:
            t.change(java_mojang=True)
            t.note(java=True)
            out.append("✔ Java: argumentos recomendados pela Mojang para a versão")
    return out


def undo_all(t):
    out = []
    if t.record.get("mods"):
        gone, kept = remove_mods(t)
        out.append(f"↩ Mods retirados: {len(gone)}")
        if kept:
            out.append(f"• Ficaram, porque outro mod seu precisa: {', '.join(kept)}")
    if t.record.get("video"):
        out.append(f"↩ Vídeo: {undo_video(t)} opções de volta")
    r = t.record.get("ram")
    if r:
        if t.cfg.get("ram_mb") == r.get("new") and r.get("old"):
            _set_ram(t, r["old"])
            out.append(f"↩ Memória: {r['old'] / 1024:g} GB")
        t.note(ram=None)
    if t.record.get("java"):
        t.change(java_mojang=False)
        t.note(java=None)
        out.append("↩ Java: argumentos do launcher")
    return out or ["Nada para desfazer aqui."]


# ------------------------------------------------------------------ energia só enquanto joga
POWER = os.path.join(util.DATA, "energia_jogo.json")
_playing, _lock = [], threading.Lock()


def _power_set():
    if os.path.isfile(POWER):
        return
    if util.os_name() == "windows":
        from . import winopt
        made, old = {}, winopt.current_power_scheme()
        if old and winopt.set_max_power(made):
            util.write_json(POWER, {"old": old, "made": made.get("created_schemes", [])})
    elif util.os_name() == "linux":
        from . import linuxopt
        old = linuxopt.power_profile()
        if old and old != "performance" and "performance" in linuxopt.power_profiles():
            util.write_json(POWER, {"old": old})
            linuxopt._run(["powerprofilesctl", "set", "performance"])


def power_back():
    """Volta o plano de energia de antes do jogo (também ao abrir o launcher, se ele fechou no
    meio)."""
    with _lock:
        d = util.read_dict(POWER)
        if not d.get("old") or any(p.poll() is None for p in _playing):
            return
        if util.os_name() == "windows":
            from . import winopt
            if winopt._run(["powercfg", "/setactive", d["old"]]).returncode:
                winopt._run(["powercfg", "/setactive", winopt.BALANCED])
            for g in d.get("made", []):
                winopt._run(["powercfg", "/delete", g])
        elif util.os_name() == "linux":
            from . import linuxopt
            linuxopt._run(["powerprofilesctl", "set", d["old"]])
        os.remove(POWER)


def playing(proc):
    """O jogo abriu: energia no máximo até ele fechar, se a opção estiver ligada."""
    from . import auth
    if not auth.settings().get("power_playing"):
        return

    def work():
        try:
            with _lock:
                _playing.append(proc)
                _power_set()
            proc.wait()
            with _lock:
                _playing.remove(proc)
            power_back()
        except Exception:
            util.log_error()
    threading.Thread(target=work, daemon=True).start()
