"""Servidores de Minecraft rodando pelo próprio launcher.

Tipos: vanilla (jar oficial da Mojang), paper (o mais otimizado para jogo vanilla + plugins)
e fabric (mods; com pacote de desempenho de servidor). Cada servidor fica em
dados/servers/<nome>/ com um server_launcher.json de configuração.

O EULA do Minecraft só é aceito quando o usuário marca a caixa (https://aka.ms/MinecraftEULA)."""
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time

from . import modrinth, mojang, util
from .util import DATA

SERVERS = os.path.join(DATA, "servers")
CFG_NAME = "server_launcher.json"
NO_WINDOW = 0x08000000
EULA_URL = "https://aka.ms/MinecraftEULA"
KINDS = {"paper": "Paper (mais rápido, aceita plugins)", "fabric": "Fabric (aceita mods)",
         "vanilla": "Vanilla (oficial da Mojang)"}
# Pacote de desempenho para servidor Fabric (só mods que rodam no servidor)
FABRIC_SERVER_PACK = [("fabric-api", "Fabric API"), ("lithium", "Lithium — lógica do jogo"),
                      ("ferrite-core", "FerriteCore — menos RAM"),
                      ("krypton", "Krypton — rede mais leve"),
                      ("scalablelux", "ScalableLux — iluminação rápida")]
# Flags do Aikar: as mais usadas em servidores (G1 ajustado para pausas curtas)
AIKAR = ["-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
         "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC", "-XX:+AlwaysPreTouch",
         "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40", "-XX:G1HeapRegionSize=8M",
         "-XX:G1ReservePercent=20", "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
         "-XX:InitiatingHeapOccupancyPercent=15", "-XX:G1MixedGCLiveThresholdPercent=90",
         "-XX:G1RSetUpdatingPauseTimePercent=5", "-XX:SurvivorRatio=32",
         "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1",
         "-Dusing.aikars.flags=https://mcflags.emc.gs", "-Daikars.new.flags=true"]
OPT_PROPERTIES = {"view-distance": "10", "simulation-distance": "8",
                  "network-compression-threshold": "256", "max-players": "10",
                  "spawn-protection": "0", "motd": "Servidor Chaortic"}


# ---------------------------------------------------------------- lista / config
def server_dir(name):
    return os.path.join(SERVERS, name)


def list_servers():
    out = []
    for p in sorted(glob.glob(os.path.join(glob.escape(SERVERS), "*", CFG_NAME))):
        cfg = get(os.path.basename(os.path.dirname(p)))
        if cfg:
            out.append(cfg)
    return out


def get(name):
    """Configuração do servidor, ou None se não existir ou estiver fora do formato."""
    cfg = util.read_dict(os.path.join(server_dir(name), CFG_NAME))
    if cfg.get("kind") not in KINDS or not isinstance(cfg.get("mc_version"), str):
        return None
    cfg["name"] = name
    return cfg


def save(cfg):
    util.write_json(os.path.join(server_dir(cfg["name"]), CFG_NAME), cfg)


def _safe_name(name):
    name = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .")[:60].strip(" .")
    if not name:
        raise ValueError("Dê um nome para o servidor.")
    base, n = name, 2
    while os.path.exists(server_dir(name)):
        name = f"{base} ({n})"
        n += 1
    return name


# ---------------------------------------------------------------- versões
def game_versions(kind, include_snapshots=False):
    if kind == "paper":
        j = util.cached_json("https://fill.papermc.io/v3/projects/paper", "paper_versions.json",
                             max_age=3600)
        out = []
        for _grp, vs in j.get("versions", {}).items():
            for v in vs:
                if include_snapshots or re.fullmatch(r"[\d.]+", v):
                    out.append(v)
        return sorted(set(out), key=_vkey, reverse=True)
    if kind == "fabric":
        from . import fabric
        return fabric.game_versions(include_unstable=include_snapshots)
    vs, _ = mojang.version_list(include_snapshots=include_snapshots)
    return [v["id"] for v in vs]


def _vkey(v):
    return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", v)]


# ---------------------------------------------------------------- downloads
def _sha256_ok(path, sha):
    if not sha or not os.path.isfile(path):
        return os.path.isfile(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest() == sha


def _download_paper(mc, dest, progress):
    progress(f"Buscando o Paper {mc}...", None)
    b = util.get_json(f"https://fill.papermc.io/v3/projects/paper/versions/{mc}/builds/latest")
    d = (b.get("downloads") or {}).get("server:default") or {}
    if not d.get("url"):
        raise RuntimeError(f"O Paper ainda não tem build para {mc}.")
    progress(f"Baixando Paper {mc} (build {b.get('id')})...", None)
    util.download_file(d["url"], dest)
    if not _sha256_ok(dest, (d.get("checksums") or {}).get("sha256")):
        os.remove(dest)
        raise RuntimeError("O arquivo do Paper veio corrompido. Tente de novo.")
    return f"Paper build {b.get('id')}"


def _download_vanilla(mc, dest, progress):
    vj = mojang.fetch_vanilla_json(mc, progress)
    srv = (vj.get("downloads") or {}).get("server")
    if not srv:
        raise RuntimeError(f"A Mojang não tem servidor oficial para a versão {mc}.")
    progress(f"Baixando o servidor oficial {mc}...", None)
    util.download_file(srv["url"], dest, srv.get("sha1"), srv.get("size"))
    return "Mojang"


def _download_fabric(mc, dest, progress):
    progress("Buscando o Fabric...", None)
    loaders = util.get_json(f"https://meta.fabricmc.net/v2/versions/loader/{mc}")
    if not loaders:
        raise RuntimeError(f"O Fabric não tem suporte para {mc}.")
    loader = next((l["loader"]["version"] for l in loaders if l["loader"].get("stable")),
                  loaders[0]["loader"]["version"])
    inst = util.get_json("https://meta.fabricmc.net/v2/versions/installer")
    installer = next((i["version"] for i in inst if i.get("stable")), inst[0]["version"])
    url = (f"https://meta.fabricmc.net/v2/versions/loader/{mc}/{loader}/{installer}"
           "/server/jar")
    progress(f"Baixando Fabric {loader} para servidor...", None)
    util.download_file(url, dest)
    return f"Fabric {loader}"


def java_for(mc):
    """Java certo para a versão (o mesmo que a Mojang usa no jogo) — java.exe, com console."""
    try:
        vj = mojang.fetch_vanilla_json(mc, lambda *a: None)
        comp = vj.get("javaVersion", {}).get("component", "java-runtime-delta")
    except Exception:
        comp = "java-runtime-delta"
    return comp


def _console_java(path):
    d, base = os.path.split(path)
    if base.lower() == "javaw.exe" and os.path.isfile(os.path.join(d, "java.exe")):
        return os.path.join(d, "java.exe")
    return path


# ---------------------------------------------------------------- propriedades
def _properties_lines(name):
    """(linhas, codificação) do server.properties: UTF-8 ou, nos antigos, Latin-1."""
    path = os.path.join(server_dir(name), "server.properties")
    if not os.path.isfile(path):
        return [], "utf-8"
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text, enc = raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        text, enc = raw.decode("latin-1"), "latin-1"
    return text.replace("\r\n", "\n").rstrip("\n").split("\n") if text else [], enc


def read_properties(name):
    props = {}
    for line in _properties_lines(name)[0]:
        if line and not line.lstrip().startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            props[k.strip()] = v
    return props


def write_properties(name, changes):
    """Atualiza só as chaves pedidas, mantendo comentários e a ordem do arquivo."""
    path = os.path.join(server_dir(name), "server.properties")
    lines, enc = _properties_lines(name)
    left = dict(changes)
    for i, line in enumerate(lines):
        if "=" in line and not line.lstrip().startswith("#"):
            k = line.split("=", 1)[0].strip()
            if k in left:
                lines[i] = f"{k}={left.pop(k)}"
    lines += [f"{k}={v}" for k, v in left.items()]
    text = "\n".join(lines) + "\n"
    try:
        text.encode(enc)
    except UnicodeEncodeError:
        enc = "utf-8"
    with open(path, "w", encoding=enc) as f:
        f.write(text)


def accept_eula(name):
    with open(os.path.join(server_dir(name), "eula.txt"), "w", encoding="utf-8") as f:
        f.write(f"# Aceito pelo usuário no Chaortic Launcher ({EULA_URL})\n"
                f"# {time.strftime('%Y-%m-%d %H:%M:%S')}\neula=true\n")


def eula_accepted(name):
    p = os.path.join(server_dir(name), "eula.txt")
    if not os.path.isfile(p):
        return False
    with open(p, encoding="utf-8", errors="replace") as f:
        return any(l.strip().lower() == "eula=true" for l in f)


# ---------------------------------------------------------------- criar
def create(name, kind, mc, progress, ram_mb=2048, optimize=True, eula=False, props=None):
    if kind not in KINDS:
        raise ValueError("Tipo de servidor inválido.")
    name = _safe_name(name)
    d = server_dir(name)
    os.makedirs(d, exist_ok=True)
    try:
        jar = os.path.join(d, "server.jar")
        source = {"paper": _download_paper, "vanilla": _download_vanilla,
                  "fabric": _download_fabric}[kind](mc, jar, progress)
        cfg = {"name": name, "kind": kind, "mc_version": mc, "ram_mb": int(ram_mb),
               "jar": "server.jar", "source": source, "java": java_for(mc),
               "created": time.time(), "optimized": bool(optimize)}
        save(cfg)
        base = dict(OPT_PROPERTIES) if optimize else {"motd": "Servidor Chaortic"}
        base.update(props or {})
        write_properties(name, base)
        if eula:
            accept_eula(name)
        if kind == "fabric" and optimize:
            install_server_pack(cfg, progress)
        progress("Servidor criado!", 1.0)
        return cfg
    except Exception:
        if not os.listdir(os.path.join(d)) or not os.path.isfile(os.path.join(d, CFG_NAME)):
            shutil.rmtree(d, ignore_errors=True)        # nada de pasta pela metade
        raise


def install_server_pack(cfg, progress):
    mods = os.path.join(server_dir(cfg["name"]), "mods")
    os.makedirs(mods, exist_ok=True)
    ok, skipped, seen = [], [], set()
    for i, (slug, desc) in enumerate(FABRIC_SERVER_PACK):
        progress(f"Desempenho: {desc.split(' — ')[0]}", i / len(FABRIC_SERVER_PACK))
        try:
            modrinth.install(slug, cfg["mc_version"], "fabric", mods, progress, seen)
            ok.append(slug)
        except Exception:
            skipped.append(slug)
    return ok, skipped


def delete(name, to_trash=True):
    """Manda a pasta inteira (mundo junto) para dados/lixeira — a UI pede confirmação antes."""
    d = server_dir(name)
    if not os.path.isdir(d) or os.path.normcase(os.path.dirname(os.path.abspath(d))) != \
            os.path.normcase(os.path.abspath(SERVERS)):
        raise ValueError("Pasta de servidor inválida.")
    dest = os.path.join(DATA, "lixeira", time.strftime("%Y-%m-%d_%H%M%S") + "_servidor_" + name)
    while os.path.exists(dest):
        dest += "_"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    util.move_whole(d, dest)
    return dest


# ---------------------------------------------------------------- rodar
def valid_port(port):
    return str(port).isascii() and str(port).isdigit() and 1024 <= int(port) <= 65535


def port_free(port):
    """Livre em todas as placas e também só em 127.0.0.1 (onde fica um servidor com túnel)."""
    for ip in ("0.0.0.0", "127.0.0.1"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) if os.name != "nt" else None
            try:
                s.bind((ip, int(port)))
            except (OSError, OverflowError, ValueError):
                return False
    return True


def lan_ip():
    """IP deste PC na rede local (nada é enviado: o socket UDP só escolhe a rota)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class Running:
    """Um servidor rodando: console (linhas), comandos e parada segura."""

    def __init__(self, cfg, proc):
        self.cfg, self.proc = cfg, proc
        self.lines = []
        self.listeners = []
        self.ready = False
        self.players = set()
        self.started = time.time()
        self.net = {}
        self.received = 0                       # linhas do console desde o começo
        self.port_map = None                    # PortMap no modo "aberto"
        self.finished = threading.Event()       # processo fechado e listeners avisados
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        join = re.compile(r"\]: (\w{3,16}) joined the game")
        left = re.compile(r"\]: (\w{3,16}) left the game")
        for line in self.proc.stdout:
            line = line.rstrip("\r\n")
            if "Done (" in line and "For help" in line:
                self.ready = True
            m = join.search(line)
            if m:
                self.players.add(m.group(1))
            m = left.search(line)
            if m:
                self.players.discard(m.group(1))
            self.received += 1
            self.lines.append(line)
            if len(self.lines) > 5000:
                del self.lines[:1000]
            for fn in list(self.listeners):
                try:
                    fn(line)
                except Exception:
                    pass
        self.proc.wait()
        for fn in list(self.listeners):
            try:
                fn(None)
            except Exception:
                pass
        self.finished.set()

    def alive(self):
        return self.proc.poll() is None

    def send(self, command):
        if not self.alive():
            return
        command = command.strip().lstrip("/")
        if command:
            try:
                self.proc.stdin.write(command + "\n")
                self.proc.stdin.flush()
            except (OSError, ValueError):
                pass                              # fechou nesse instante

    def stop(self, timeout=60, limit=300):
        """Salva o mundo e fecha (comando stop), e fecha a porta do roteador. Nunca mata o
        processo: espera enquanto ele mostrar atividade (console ou CPU), até 'limit' segundos.
        Devolve False se ele ficou 'timeout' segundos parado ou passou do limite: aí quem
        chamou pergunta antes de usar kill()."""
        self.send("stop")
        begin = last = time.time()
        seen = (self.received, _cpu_seconds(self.proc))
        while self.alive():
            try:
                self.proc.wait(1)
                break
            except subprocess.TimeoutExpired:
                pass
            now, cur = time.time(), (self.received, _cpu_seconds(self.proc))
            if cur[0] != seen[0] or cur[1] - seen[1] > 0.5:
                last, seen = now, cur
            if now - last > timeout or now - begin > limit:
                return False
        self._after_exit()
        return True

    def kill(self):
        """Força o fechamento (o que não foi salvo se perde): só depois de perguntar."""
        if self.alive():
            self.proc.kill()
        self._after_exit()

    def _after_exit(self):
        if self.port_map:
            self.port_map.close()
        self.finished.wait(30)


def _cpu_seconds(proc):
    """Tempo de CPU que o processo já usou (0 se não der para saber)."""
    try:
        if util.os_name() == "windows":
            import ctypes
            t = [ctypes.c_ulonglong() for _ in range(4)]
            if ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(proc._handle)),
                                                      *[ctypes.byref(x) for x in t]):
                return (t[2].value + t[3].value) / 1e7
        elif util.os_name() == "linux":
            with open(f"/proc/{proc.pid}/stat") as f:
                p = f.read().rsplit(")", 1)[1].split()
            return (int(p[11]) + int(p[12])) / os.sysconf("SC_CLK_TCK")
    except Exception:
        pass
    return 0


class PortMap:
    """Porta aberta no roteador (UPnP) enquanto o servidor está ligado: abre em segundo plano,
    renova o prazo e fecha uma vez só, mesmo que o pedido de abrir ainda esteja no ar."""

    def __init__(self, run, port, desc):
        self.run, self.port, self.desc = run, port, desc
        self.ending = threading.Event()
        self.closed = False
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._keep, daemon=True)
        self._thread.start()

    def _keep(self):
        from . import network
        opened = False
        while not self.ending.is_set():
            try:
                self.run.net["public_ip"] = network.upnp_open(self.port, self.desc)
                self.run.net["error"] = None
                opened = True
            except Exception as e:
                if not opened:
                    self.run.net["error"] = str(e)
                    return
            self.ending.wait(network.UPNP_LEASE / 2)

    def close(self):
        from . import network
        self.ending.set()
        with self._lock:                  # quem chega depois espera o fechamento terminar
            if not self.closed:
                self._thread.join(30)
                if not network.upnp_close(self.port):
                    network.upnp_close(self.port)
                self.closed = True


def start(cfg, progress):
    name = cfg["name"]
    d = server_dir(name)
    if not eula_accepted(name):
        raise RuntimeError("Falta aceitar o EULA do Minecraft (aba Configurações do servidor).")
    # rede: túnel = só 127.0.0.1 (porta fechada para fora); lan/aberto = todas as placas
    mode = cfg.get("net_mode", "lan")
    want_ip = "127.0.0.1" if mode == "tunnel" else ""
    if read_properties(name).get("server-ip", "") != want_ip:
        write_properties(name, {"server-ip": want_ip})
    port = read_properties(name).get("server-port", "25565").strip() or "25565"
    if not (port.isascii() and port.isdigit() and 0 < int(port) < 65536):
        raise RuntimeError(f"A porta {port} não é válida. Use um número entre 1024 e 65535 em "
                           "Configurações do servidor.")
    if not port_free(port):
        raise RuntimeError(f"A porta {port} já está em uso (outro servidor aberto?). Troque a "
                           "porta em Configurações do servidor ou feche o outro.")
    from . import paperconf
    vanilla_pending = False
    if cfg["kind"] == "paper" and cfg.get("paper_mode") == "vanilla":
        # aplica antes de ligar; na 1ª vez os arquivos ainda não existem: aplica ao desligar
        vanilla_pending = paperconf.apply_vanilla(d) is None
    java = _console_java(mojang.ensure_java(cfg.get("java") or java_for(cfg["mc_version"]),
                                            progress))
    ram = int(cfg.get("ram_mb", 2048))
    cmd = [java] + util.java_flags(ram, ram, AIKAR, cfg.get("jvm_extra")) + \
        ["-jar", cfg.get("jar", "server.jar"), "--nogui"]
    progress(f"Iniciando o servidor {name}...", 1.0)
    flags = NO_WINDOW if util.os_name() == "windows" else 0
    proc = subprocess.Popen(cmd, cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", creationflags=flags, bufsize=1)
    cfg["last_started"] = time.time()
    save(cfg)
    run = Running(cfg, proc)
    from . import network
    run.net = {"mode": mode, "port": int(port), "public_ip": None, "error": None}
    if mode == "tunnel":
        def open_tunnel():            # pode baixar o agente: o servidor já aparece como ligado
            try:
                network.PLAYIT.start()
            except Exception as e:
                run.net["error"] = str(e)
        threading.Thread(target=open_tunnel, daemon=True).start()
    elif mode == "open":
        run.port_map = PortMap(run, int(port), f"Chaortic {name}")

        def close_port(line):
            if line is None:
                run.port_map.close()
        run.listeners.append(close_port)
    if vanilla_pending:
        def after_first_run(line):
            if line is None:
                paperconf.apply_vanilla(d)
        run.listeners.append(after_first_run)
    return run


# ---------------------------------------------------------------- mods / plugins
def addons_dir(cfg):
    return os.path.join(server_dir(cfg["name"]),
                        "plugins" if cfg["kind"] == "paper" else "mods")


def list_addons(cfg):
    d = addons_dir(cfg)
    if not os.path.isdir(d):
        return []
    out = []
    for f in sorted(os.listdir(d), key=str.lower):
        if f.endswith(".jar") or f.endswith(".jar.disabled"):
            out.append({"file": f, "enabled": f.endswith(".jar"),
                        "size_kb": os.path.getsize(os.path.join(d, f)) // 1024})
    return out


def toggle_addon(cfg, file):
    d = addons_dir(cfg)
    src = os.path.join(d, file)
    dst = src[:-9] if file.endswith(".disabled") else src + ".disabled"
    if os.path.exists(dst):               # as duas cópias juntas: a outra vai para a lixeira
        util.to_trash(dst, "servidor")
    os.replace(src, dst)


def remove_addon(cfg, file):
    return util.to_trash(os.path.join(addons_dir(cfg), file), "servidor")


def addon_loader(cfg):
    return {"paper": "paper", "fabric": "fabric"}.get(cfg["kind"])


# ---------------------------------------------------------------- jogadores
def world_dir(cfg):
    lvl = read_properties(cfg["name"]).get("level-name", "world") or "world"
    return os.path.join(server_dir(cfg["name"]), lvl)


def player_files(world):
    """Arquivos de jogador (.dat) de um mundo — servidores e singleplayer."""
    pats = [os.path.join(glob.escape(world), "playerdata", "*.dat"),
            os.path.join(glob.escape(world), "players", "data", "*.dat"),
            os.path.join(glob.escape(world), "players", "*.dat")]   # versões muito antigas
    out = []
    for p in pats:
        out += [f for f in glob.glob(p) if not f.endswith(".bak")]
    return sorted(set(out))


def names_by_uuid(server_root):
    out = {}
    for fn in ("usercache.json", "ops.json", "whitelist.json", "banned-players.json"):
        for e in util.read_json(os.path.join(server_root, fn), []) or []:
            if isinstance(e, dict) and e.get("uuid") and e.get("name"):
                out[e["uuid"].lower()] = e["name"]
    return out


def lists(cfg):
    root = server_dir(cfg["name"])
    return {k: [e.get("name") for e in (util.read_json(os.path.join(root, f), []) or [])
                if isinstance(e, dict)]
            for k, f in (("ops", "ops.json"), ("whitelist", "whitelist.json"),
                         ("banned", "banned-players.json"))}
