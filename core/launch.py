"""Monta a linha de comando do Java e inicia o jogo."""
import os
import re
import subprocess
import threading
import time

from . import auth, fabric, instances, mojang, util

# Flags de G1GC afinadas para jogo (menos travadinhas de coleta de lixo).
PERF_FLAGS = [
    "-XX:+UnlockExperimentalVMOptions",
    "-XX:+UseG1GC",
    "-XX:G1NewSizePercent=20",
    "-XX:G1ReservePercent=20",
    "-XX:MaxGCPauseMillis=50",
    "-XX:G1HeapRegionSize=32M",
    "-XX:+DisableExplicitGC",
    "-XX:+ParallelRefProcEnabled",
    "-XX:+PerfDisableSharedMem",
    "-Dsun.rmi.dgc.server.gcInterval=2147483646",
    "-Dfile.encoding=UTF-8",
]
# O Windows corta linhas de comando acima de 32767 caracteres.
MAX_CMDLINE = 30000


def prepare(cfg, progress):
    """Garante que a versão (e o loader) estão instalados. Retorna (vjson, entries, java)."""
    lay = mojang.layout_for(cfg)
    if cfg.get("source") == "minecraft":
        vid = cfg.get("version_id") or cfg["mc_version"]
    elif cfg["loader"] == "fabric":
        vid = cfg.get("version_id")
        if not vid or not util.read_dict(mojang.version_json_path(vid, lay)):
            vid = fabric.install(cfg["mc_version"], progress)
            cfg["version_id"] = vid
            instances.update(cfg["name"], version_id=vid)
    elif cfg["loader"] in ("quilt", "forge", "neoforge", "optifine"):
        raise RuntimeError("Este loader só abre pela sua .minecraft: use Importar do Minecraft.")
    else:
        vid = cfg["mc_version"]
        cfg["version_id"] = vid
    return mojang.install_version(vid, progress, lay)


def _sub(s, vars_):
    return re.sub(r"\$\{(\w+)\}", lambda m: vars_.get(m.group(1), m.group(0)), s)


def _expand(arglist, vars_, features):
    out = []
    for a in arglist:
        if isinstance(a, str):
            out.append(_sub(a, vars_))
        elif mojang.rules_allow(a.get("rules"), features):
            v = a.get("value")
            for x in (v if isinstance(v, list) else [v]):
                out.append(_sub(x, vars_))
    return out


def _drop_unresolved(args):
    """Remove pares '--opção ${variavel}' que ficaram sem valor (ex.: quickPlay)."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        nxt = args[i + 1] if i + 1 < len(args) else None
        if a.startswith("--") and nxt is not None and re.fullmatch(r"\$\{\w+\}", nxt):
            i += 2
            continue
        if re.fullmatch(r"\$\{\w+\}", a):
            i += 1
            continue
        out.append(a)
        i += 1
    return out


def natives_dir(cfg):
    return os.path.join(util.INSTANCES, cfg["name"], "natives")


def ansi_path(path, start):
    """O java.exe só entende argumentos na página de código do Windows: um caminho com outros
    caracteres (日本, 🎮) vai relativo à pasta do jogo, que é onde o processo abre."""
    if util.os_name() != "windows":
        return path
    try:
        path.encode("mbcs", "strict")
        return path
    except UnicodeEncodeError:
        try:
            return os.path.relpath(path, start)
        except ValueError:                # outro disco
            return path


def build_command(cfg, vjson, entries, java, account):
    lay = mojang.layout_for(cfg)
    gd = instances.game_dir(cfg["name"])
    natives = natives_dir(cfg)

    def path(p):
        return ansi_path(p, gd)
    try:
        mojang.extract_natives(entries, natives)
    except OSError:
        pass  # já em uso por outra janela aberta da mesma instância
    cp = os.pathsep.join(path(p) for p in mojang.classpath(vjson, lay, entries))
    natives = path(natives)
    ai = vjson.get("assetIndex", {}).get("id", "legacy")
    virtual = os.path.join(lay.assets, "virtual", ai)
    if vjson.get("assets") in ("pre-1.6",) or ai == "pre-1.6":
        game_assets = os.path.join(gd, "resources")
    else:
        game_assets = virtual if os.path.isdir(virtual) else lay.assets
    vars_ = {
        "auth_player_name": account["name"],
        "version_name": vjson["id"],
        "game_directory": path(gd),
        "assets_root": path(lay.assets),
        "game_assets": path(game_assets),
        "assets_index_name": ai,
        "auth_uuid": account["uuid"].replace("-", ""),
        "auth_access_token": account["token"],
        "auth_session": account["token"],
        "auth_xuid": account.get("xuid", "0") or "0",
        "clientid": "0",
        "user_type": "msa" if account["type"] == "microsoft" else "legacy",
        "user_properties": "{}",
        "version_type": vjson.get("type", "release"),
        "natives_directory": natives,
        "launcher_name": util.APP_NAME,
        "launcher_version": util.APP_VERSION,
        "classpath": cp,
        "classpath_separator": os.pathsep,
        "library_directory": path(lay.libraries),
        "resolution_width": str(cfg.get("width", 1280)),
        "resolution_height": str(cfg.get("height", 720)),
    }
    features = {"has_custom_resolution": not cfg.get("fullscreen")}

    ram = int(cfg.get("ram_mb", 3072))
    tuned = PERF_FLAGS
    if cfg.get("java_mojang"):
        from . import boost
        tuned = boost.java_flags(vjson, mojang.java_major(vjson), ram, PERF_FLAGS)
    jvm = util.java_flags(ram, max(512, ram // 2), tuned, cfg.get("jvm_extra"))

    if "arguments" in vjson:
        jvm += _expand(vjson["arguments"].get("jvm", []), vars_, features)
        game = _expand(vjson["arguments"].get("game", []), vars_, features)
        if "-cp" not in jvm and "-classpath" not in jvm:
            jvm += [f"-Djava.library.path={natives}", "-cp", cp]
    else:  # versões antigas (até 1.12)
        jvm += [f"-Djava.library.path={natives}", "-cp", cp]
        # separa ANTES de substituir: caminhos com espaço continuam um argumento só
        game = [_sub(a, vars_) for a in vjson["minecraftArguments"].split()]
        if not cfg.get("fullscreen"):
            game += ["--width", vars_["resolution_width"], "--height", vars_["resolution_height"]]
    game = _drop_unresolved(game)

    log = vjson.get("logging", {}).get("client")
    if log and log.get("file"):
        p = os.path.join(lay.assets, "log_configs", log["file"]["id"])
        if os.path.isfile(p):
            jvm.append(log["argument"].replace("${path}", path(p)))

    if cfg.get("fullscreen"):
        game.append("--fullscreen")
    if util.os_name() == "osx" and "-XstartOnFirstThread" not in jvm:
        jvm.insert(0, "-XstartOnFirstThread")       # o LWJGL no Mac exige (versões antigas)
    return [java] + jvm + [vjson["mainClass"]] + game


def _quote_argfile(a):
    return '"' + a.replace("\\", "\\\\").replace('"', '\\"') + '"'


def shorten(cmd, vjson, cfg):
    """Se a linha passar do limite do Windows, usa um arquivo @argumentos (Java 9+).
    Só a parte do Java (até a classe principal) vai para o arquivo: os argumentos do jogo,
    que têm o token da conta, ficam só na linha de comando."""
    if len(subprocess.list2cmdline(cmd)) < MAX_CMDLINE or mojang.java_major(vjson) < 9:
        return cmd
    main = vjson.get("mainClass")
    cut = cmd.index(main) if main in cmd else len(cmd)
    path = os.path.join(util.INSTANCES, cfg["name"], "java_args.txt")
    # o Java lê este arquivo na codificação do sistema (no Windows, a página de código)
    with open(path, "w", encoding="mbcs" if util.os_name() == "windows" else "utf-8",
              errors="replace") as f:
        f.write("\n".join(_quote_argfile(a) for a in cmd[1:cut]))
    return [cmd[0], "@" + ansi_path(path, instances.game_dir(cfg["name"]))] + cmd[cut:]


_EVENT = re.compile(r'<log4j:Event[^>]*?level="(\w+)"[^>]*?thread="([^"]*)"')
_CDATA = re.compile(r"<!\[CDATA\[(.*?)(\]\]>|$)", re.S)


class LogCleaner:
    """O log oficial do Minecraft sai em XML (log4j); aqui vira texto legível."""

    def __init__(self):
        self.level = self.thread = ""
        self.inside = False
        self.buf = []

    def feed(self, line):
        m = _EVENT.search(line)
        if m:
            self.level, self.thread = m.group(1), m.group(2)
            return None
        if "<log4j:" not in line and "</log4j:" not in line and not self.inside:
            return line  # texto normal (versões antigas / mods que escrevem direto)
        c = _CDATA.search(line)
        if c and not self.inside:
            if c.group(2):
                return f"[{self.thread}/{self.level}] {c.group(1)}\n"
            first = c.group(1)
            self.inside, self.buf = True, [first if first.endswith("\n") else first + "\n"]
            return None
        if self.inside:
            end = line.find("]]>")
            if end < 0:
                self.buf.append(line)
                return None
            self.buf.append(line[:end])
            self.inside = False
            return f"[{self.thread}/{self.level}] " + "".join(self.buf).rstrip() + "\n"
        return None


def launch(cfg, progress, on_exit=None, on_output=None, offline=False):
    st = auth.settings()
    account = auth.selected()
    if account is None:
        raise RuntimeError("Adicione uma conta primeiro (canto superior direito).")
    account = auth.for_game(account, offline)
    vjson, entries, java = prepare(cfg, progress)
    if st.get("auto_gpu", True):
        from . import winopt
        try:
            winopt.ensure_gpu_for(java)
        except Exception:
            pass
    progress("Iniciando o Minecraft...", 1.0)
    gd = instances.game_dir(cfg["name"])
    os.makedirs(gd, exist_ok=True)
    mojang.copy_legacy_resources(vjson, gd, mojang.layout_for(cfg))
    cmd = shorten(build_command(cfg, vjson, entries, java, account), vjson, cfg)
    logpath = os.path.join(util.INSTANCES, cfg["name"], "ultimo_log.txt")
    flags = 0
    if util.os_name() == "windows":
        flags |= 0x08000000  # CREATE_NO_WINDOW
        if st.get("high_priority", True):
            flags |= 0x00000080  # HIGH_PRIORITY_CLASS
    env = None
    if util.os_name() == "linux":            # GameMode / GPU dedicada / mesa_glthread
        from . import linuxopt
        prefix, extra_env = linuxopt.game_wrapper()
        cmd = prefix + cmd
        if extra_env:
            env = dict(os.environ, **extra_env)
    proc = subprocess.Popen(cmd, cwd=gd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=flags, text=True, encoding="utf-8", errors="replace",
                            env=env)
    from . import boost
    boost.playing(proc)
    logf = open(logpath, "w", encoding="utf-8", errors="replace")
    instances.update(cfg["name"], last_played=time.time())
    started = time.time()

    cleaner = LogCleaner()
    secret = account.get("token") if len(account.get("token", "")) > 8 else None

    def pump():
        for raw in proc.stdout:
            line = cleaner.feed(raw)
            if line is None:
                continue
            if secret and secret in line:
                line = line.replace(secret, "********")
            logf.write(line)
            logf.flush()
            if on_output:
                on_output(line)
        proc.wait()
        logf.close()
        c = instances.get(cfg["name"])
        if c:
            instances.update(c["name"], play_seconds=c.get("play_seconds", 0) +
                             int(time.time() - started))
        if on_exit:
            on_exit(proc.returncode, logpath)

    threading.Thread(target=pump, daemon=True).start()
    return proc
