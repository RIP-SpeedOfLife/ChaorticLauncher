"""Motor Horizon (Minecraft reescrito em Rust — https://playhorizon.dev).

O Chaortic Launcher controla o launcher oficial do Horizon pela linha de comando dele
(`horizon-launcher ...`). Cada instância Horizon do Chaortic Launcher vira uma instância
dentro do Horizon com o mesmo nome — com mundos, opções e packs separados.

Limites do Horizon: roda a versão que ele suporta (hoje Java Edition 26.3), precisa de
conta Microsoft com o Minecraft Java comprado e usa os próprios mods (não Fabric).
"""
import glob
import json
import os
import shutil
import subprocess
import threading

from . import auth, util

INSTALL_PAGE = "https://playhorizon.dev/docs/install"
NO_WINDOW = 0x08000000
NEW_CONSOLE = 0x00000010


def find_exe():
    st = auth.settings()
    p = st.get("horizon_path")
    if p and os.path.isfile(p):
        return p
    for name in ("horizon-launcher", "horizon-launcher.exe", "horizon"):
        w = shutil.which(name)
        if w:
            return w
    if util.os_name() == "windows":
        roots = [os.environ.get("LOCALAPPDATA", ""), os.environ.get("PROGRAMFILES", ""),
                 os.environ.get("APPDATA", ""), os.path.expanduser("~")]
        pats = []
        for r in roots:
            if r:
                pats += [os.path.join(r, "Programs", "*orizon*", "**", "horizon-launcher*.exe"),
                         os.path.join(r, "*orizon*", "**", "horizon-launcher*.exe"),
                         os.path.join(r, ".cargo", "bin", "horizon-launcher.exe")]
        for pat in pats:
            hits = glob.glob(pat, recursive=True)
            if hits:
                return hits[0]
    return None


def set_exe(path):
    st = auth.settings()
    st["horizon_path"] = path
    auth.save_settings(st)


def _cmd(*args):
    exe = find_exe()
    if not exe:
        raise FileNotFoundError("Horizon não encontrado. Instale em playhorizon.dev ou indique o "
                                "arquivo horizon-launcher.exe nas Configurações.")
    return [exe] + [str(a) for a in args]


class NoSession(RuntimeError):
    """O Horizon novo (fim de 2026) não entrega mais a sessão: só ele abre o jogo com a conta."""


def _error(text, code):
    """A linha que diz o erro. Num comando recusado ela vem primeiro ("error: ..."), não no fim."""
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    said = next((x[6:].strip() for x in lines if x.lower().startswith("error:")), None)
    return said or (lines[-1] if lines else f"erro {code}")


def run(*args, timeout=600):
    flags = NO_WINDOW if util.os_name() == "windows" else 0
    r = subprocess.run(_cmd(*args), capture_output=True, text=True, timeout=timeout,
                       creationflags=flags, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("Horizon: " + _error(r.stderr or r.stdout or "", r.returncode))
    return r.stdout


def run_json(*args):
    out = run(*args, "--json")
    try:
        return json.loads(out)
    except ValueError:
        return out


def run_in_console(*args):
    """Abre uma janela de terminal visível (para login por código, onde o usuário precisa ler)."""
    flags = NEW_CONSOLE if util.os_name() == "windows" else 0
    return subprocess.Popen(_cmd(*args), creationflags=flags)


# ---------------------------------------------------------------- operações
def ensure_installed(progress):
    """Baixa a build mais recente do jogo Horizon se ainda não houver nenhuma."""
    progress("Verificando o Horizon...", None)
    data = run_json("versions", "--installed")
    if isinstance(data, (list, dict)):
        empty = not [v for v in _items(data, "versions", "installed") if _label(v)]
    else:
        txt = str(data).strip().lower()
        empty = not txt or "no version" in txt or "nenhuma" in txt
    if empty:
        progress("Baixando o Horizon (primeira vez)...", None)
        run("install", "latest", timeout=3600)
        progress("Preparando os arquivos do jogo a partir do seu Minecraft...", None)
        try:  # usa a .minecraft (formato real: `prepare [--minecraft PASTA]`)
            run("prepare", "--minecraft", util.minecraft_dir(), timeout=3600)
        except Exception:
            pass  # o próprio `play` prepara se precisar


def has_account():
    """Formato real de `account list --json`: {"accounts": [...], "owner": bool, ...}."""
    try:
        data = run_json("account", "list")
    except Exception:
        return True  # não bloqueia por causa de uma versão diferente do Horizon
    if isinstance(data, dict):
        return bool(data.get("accounts"))
    return True


def accounts():
    """Contas Microsoft que entraram no Horizon: [{"name", "uuid", "selected", "ready"}]."""
    data = run_json("account", "list")
    out = []
    for a in (data.get("accounts") or []) if isinstance(data, dict) else []:
        st = (a.get("authentication") or {}).get("state", "")
        out.append({"name": a.get("name", "?"), "uuid": a.get("uuid", ""),
                    "selected": bool(a.get("selected")), "ready": st in ("ready", "")})
    return out


def session(who):
    """Sessão nova para jogar online (nome, uuid, token). O Horizon entrega um arquivo que só
    pode ser lido uma vez: lemos e apagamos na hora; o token fica só na memória."""
    try:
        data = run_json("account", "session", who)
    except RuntimeError as e:
        if "unrecognized subcommand" in str(e):
            raise NoSession("Esta versão do Horizon só usa a conta Microsoft quando ele mesmo abre o "
                            "jogo.") from None
        raise
    path = data.get("session_file") if isinstance(data, dict) else None
    if not path:
        raise RuntimeError("O Horizon não renovou a sessão. Entre de novo na conta Microsoft "
                           "(Contas → Entrar com Microsoft).")
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if not s.get("access_token"):
        raise RuntimeError("Sessão Microsoft inválida. Entre de novo na conta.")
    return {"name": s.get("name"), "uuid": s.get("uuid"), "token": s["access_token"],
            "xuid": s.get("xuid") or "0"}


def _items(data, *keys):
    """Aceita lista, {"<chave>": [...]} ou dicionário {nome: {...}} (formato não documentado)."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys + ("data", "items", "result"):
            if isinstance(data.get(k), (list, dict)):
                return _items(data[k])
        return [dict(v, name=k) if isinstance(v, dict) else k for k, v in data.items()]
    return [l.strip().lstrip("*").strip().split()[0] for l in str(data).splitlines()
            if l.strip() and not l.strip().startswith(("-", "="))]


def _label(it):
    if isinstance(it, dict):
        return (it.get("name") or it.get("id") or it.get("tag") or it.get("title")
                or it.get("version"))
    return str(it)


def instance_names():
    try:
        data = run_json("instance", "list")
    except Exception:
        return []
    return [n for n in (_label(i) for i in _items(data, "instances")) if n]


def instances_info():
    """Formato real de `instance list --json`: [{"id","name","home","java":{...}|null,...}]."""
    try:
        data = run_json("instance", "list")
    except Exception:
        return []
    return [i for i in _items(data, "instances") if isinstance(i, dict)]


def create_java_instance(name, mc_version, loader="fabric", loader_version=None):
    """Instância Minecraft: Java Edition dentro do Horizon: joga com a conta Microsoft que
    está logada no Horizon. Retorna o dict da instância (com "home" = pasta do jogo)."""
    args = ["instance", "create", name, "--minecraft", mc_version]
    if loader and loader != "vanilla":
        args += ["--loader", loader]
        if loader_version:
            args += ["--loader-version", loader_version]
    data = run_json(*args)
    if isinstance(data, dict) and data.get("home"):
        return data
    return next(i for i in instances_info() if i.get("name") == name)


def set_java_options(instance, ram_mb=None, jvm_args=None):
    args = ["instance", "java", instance]
    if ram_mb:
        args += ["--memory", str(int(ram_mb))]
    if jvm_args is not None:
        args += ["--args", jvm_args]
    return run(*args)


def create_instance(name):
    if name not in instance_names():
        run("instance", "create", name)


def delete_instance(name):
    try:
        run("instance", "delete", name)  # o Horizon manda a pasta para a Lixeira
    except Exception:
        pass


def install_mod(project, instance, kind=None):
    args = ["mods", "install", project, "--instance", instance]
    return run(*args)


def search_mods(text, kind="mod"):
    return run_json("mods", "search", *(text.split() or [""]), "--kind", kind)


def sign_in_start(timeout=60):
    """Inicia o login por código. O horizon-launcher.exe é um programa de janela (sem console),
    então o código é lido da saída dele e mostrado pelo Chaortic Launcher.
    Retorna (processo, url, código); o processo termina quando o login acaba."""
    import re
    import time
    flags = NO_WINDOW if util.os_name() == "windows" else 0
    proc = subprocess.Popen(_cmd("account", "sign-in"), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                            encoding="utf-8", errors="replace", creationflags=flags)
    lines, found = [], {}

    def reader():
        for line in proc.stdout:
            lines.append(line)
            m = re.search(r"(https?://\S+).*?code\s+([A-Z0-9-]{4,})", line, re.I)
            if m and not found:
                found["url"], found["code"] = m.group(1), m.group(2)

    threading.Thread(target=reader, daemon=True).start()
    end = time.time() + timeout
    while not found and proc.poll() is None and time.time() < end:
        time.sleep(0.1)
    time.sleep(0.2)
    if not found:
        try:
            proc.kill()
        except OSError:
            pass
        raise RuntimeError("O Horizon não mostrou o código de login.\n\n" + "".join(lines)[-800:])
    proc.fpsl_lines = lines
    return proc, found["url"], found["code"]


def sign_in():
    """Compatibilidade: abre o login e devolve (processo, url, código)."""
    return sign_in_start()


def accounts_text():
    try:
        return run("account", "list")
    except Exception as e:
        return str(e)


def _java_whole(home):
    """Tem a máquina virtual e as classes? (O Horizon só olha se o java existe.)"""
    for r in (home, os.path.join(home, "jre.bundle", "Contents", "Home")):
        vm = [os.path.join(r, *p) for p in (("bin", "server", "jvm.dll"), ("lib", "server", "libjvm.so"),
                                            ("lib", "server", "libjvm.dylib"))]
        old = glob.glob(os.path.join(r, "lib", "**", "rt.jar"), recursive=True)      # Java 8
        if old or (any(os.path.isfile(x) for x in vm) and os.path.isfile(os.path.join(r, "lib", "modules"))):
            return True
    return False


def repair_java(instance, progress):
    """Um download interrompido deixa o Java pela metade e o Horizon o usa assim ("missing `server`
    JVM"). `java install` confere os arquivos e baixa só os que faltam. Cada Java passa por isso uma
    vez, e de novo se um dia faltar o principal."""
    home = next((i.get("home") for i in instances_info() if i.get("name") == instance), None)
    base = ""
    while home and os.path.dirname(home) != home and not base:
        home = os.path.dirname(home)
        if os.path.isdir(os.path.join(home, "minecraft", "runtime")):
            base = os.path.join(home, "minecraft", "runtime")
    if not base:
        return                            # ainda não baixou nenhum: o próprio Horizon baixa
    done = auth.settings().get("horizon_java_ok") or []
    for comp in sorted(os.listdir(base)):
        homes = glob.glob(os.path.join(glob.escape(os.path.join(base, comp)), "*", glob.escape(comp)))
        whole = bool(homes) and all(_java_whole(h) for h in homes)
        if not homes or (whole and comp in done):
            continue
        progress("Conferindo o Java do Horizon...", None)
        try:
            run("java", "install", comp, timeout=1800)
        except Exception as e:
            if whole:
                continue                  # sem internet, mas dá para jogar
            raise RuntimeError("O Java do Horizon está incompleto e não deu para baixar de novo.\n\n"
                               + str(e)) from e
        if not all(_java_whole(h) for h in homes):
            raise RuntimeError("O Java do Horizon continua incompleto depois de baixar de novo. Um "
                               "antivírus pode estar apagando o arquivo jvm.dll.")
        st = auth.settings()
        st["horizon_java_ok"] = sorted(set(st.get("horizon_java_ok") or []) | {comp})
        auth.save_settings(st)


def play(instance, progress, on_exit=None, extra_args=(), java=False):
    """java=True: instância Minecraft Java do Horizon (o Horizon baixa o jogo e o Java)."""
    if not has_account():
        raise RuntimeError("Falta entrar com a conta Microsoft (a mesma do launcher oficial).\n\n"
                           "Abra ⚙ da instância → \"Entrar com conta Microsoft no Horizon\".")
    if not java:
        ensure_installed(progress)
    if auth.settings().get("auto_gpu", True):
        from . import winopt
        exe = find_exe()
        # o jogo pode ser um .exe separado na mesma pasta do launcher do Horizon
        for e in [exe] + glob.glob(os.path.join(os.path.dirname(exe), "*.exe")):
            try:
                winopt.ensure_gpu_for(e)
            except Exception:
                pass
    if not java:
        create_instance(instance)
    elif instance not in instance_names():
        raise RuntimeError(f"A instância '{instance}' não existe mais no Horizon.")
    else:
        repair_java(instance, progress)
    progress("Iniciando o Minecraft pelo Horizon..." if java else "Iniciando o Horizon...", 1.0)
    args = ["play", "--instance", instance]
    for a in extra_args:
        args += ["--arg", a]
    flags = 0
    if util.os_name() == "windows":
        flags = NO_WINDOW
        if auth.settings().get("high_priority", True):
            flags |= 0x00000080
    proc = subprocess.Popen(_cmd(*args), creationflags=flags, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    from . import boost
    boost.playing(proc)

    def wait():
        out = proc.stdout.read()
        proc.wait()
        if on_exit:
            on_exit(proc.returncode, out[-2000:])

    threading.Thread(target=wait, daemon=True).start()
    return proc
