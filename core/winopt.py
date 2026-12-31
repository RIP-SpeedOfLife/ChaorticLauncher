"""Otimizador do Windows 11 para jogos — só ajustes seguros e REVERSÍVEIS (backup automático).

O que faz:
  1. GPU dedicada: força o Java/Horizon a usar a placa de vídeo forte (essencial em notebook,
     que muitas vezes roda o Minecraft na Intel integrada sem você saber).
  2. Plano de energia "Desempenho Máximo" (ou Alto Desempenho).
  3. Modo de Jogo do Windows ligado.
  4. Desliga a gravação em segundo plano do Xbox Game Bar (rouba FPS).
  5. Agendamento de GPU acelerado por hardware (opcional, pede administrador + reiniciar).
"""
import glob
import os
import re
import subprocess

from . import util
from .util import DATA, RUNTIMES

BACKUP = os.path.join(DATA, "winopt_backup.json")
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"

GPU_KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
GAMEBAR_KEY = r"Software\Microsoft\GameBar"
DVR_KEY = r"Software\Microsoft\Windows\CurrentVersion\GameDVR"
GCS_KEY = r"System\GameConfigStore"
LOOK_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
HAGS_KEY = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"

NO_WINDOW = 0x08000000


def available():
    return util.os_name() == "windows"


def _run(args):
    # powercfg/tasklist respondem na página de código OEM do console (cp850 no Brasil)
    return subprocess.run(args, capture_output=True, text=True, creationflags=NO_WINDOW,
                          encoding="oem", errors="replace")


# ---------------------------------------------------------------- registro
def _reg_get(root, key, name):
    import winreg
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, name)
    except OSError:
        return None


def _reg_set(root, key, name, value, kind):
    import winreg
    with winreg.CreateKeyEx(root, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def _reg_del(root, key, name):
    import winreg
    try:
        with winreg.OpenKey(root, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:           # já não existe
        pass


def _remember(backup, root_name, key, name):
    """Guarda o valor original (só na primeira vez) para poder desfazer."""
    import winreg
    root = getattr(winreg, root_name)
    tag = f"{root_name}\\{key}\\{name}"
    if tag in backup["registry"]:
        return
    cur = _reg_get(root, key, name)
    backup["registry"][tag] = None if cur is None else [cur[0], cur[1]]


def _load_backup():
    b = util.read_dict(BACKUP)
    if not isinstance(b.get("registry"), dict):
        b["registry"] = {}
    b.setdefault("power", None)
    return b


def _admin(cmd, wait=False):
    """Roda um comando do cmd como administrador (abre o pedido do Windows)."""
    _run(["powershell", "-NoProfile", "-Command",
          f"Start-Process cmd -Verb RunAs -WindowStyle Hidden {'-Wait ' if wait else ''}"
          f"-ArgumentList '/c {cmd}'"])


# ---------------------------------------------------------------- energia
def current_power_scheme():
    out = _run(["powercfg", "/getactivescheme"]).stdout
    m = re.search(r"([0-9a-f]{8}-[0-9a-f-]{27})", out, re.I)
    return m.group(1) if m else None


def _schemes():
    return _run(["powercfg", "/list"]).stdout.lower()


def set_max_power(backup=None):
    lst = _schemes()
    # tenta reaproveitar um "Desempenho Máximo" já existente
    for g, name in re.findall(r"([0-9a-f]{8}-[0-9a-f-]{27})\s+\(([^)]*)\)", lst):
        if "máximo" in name or "maximo" in name or "ultimate" in name:
            _run(["powercfg", "/setactive", g])
            return "Desempenho Máximo"
    out = _run(["powercfg", "-duplicatescheme", ULTIMATE]).stdout
    m = re.search(r"([0-9a-f]{8}-[0-9a-f-]{27})", out, re.I)
    if m:
        if backup is not None:  # plano criado por nós: apagado no "Restaurar padrões"
            backup.setdefault("created_schemes", []).append(m.group(1))
        if _run(["powercfg", "/setactive", m.group(1)]).returncode == 0:
            return "Desempenho Máximo"
    if _run(["powercfg", "/setactive", HIGH]).returncode == 0:
        return "Alto Desempenho"
    return None


# ---------------------------------------------------------------- GPU dedicada
def game_executables(extra=()):
    exes = glob.glob(os.path.join(RUNTIMES, "*", "bin", "javaw.exe"))
    exes += glob.glob(os.path.join(RUNTIMES, "*", "bin", "java.exe"))
    # Javas que o launcher oficial já baixou (usados pelas versões da .minecraft)
    local = os.environ.get("LOCALAPPDATA", "")
    for root in [os.path.join(util.minecraft_dir(), "runtime")] + glob.glob(os.path.join(
            local, "Packages", "Microsoft.4297127D64EC6_*", "LocalCache", "Local", "runtime")):
        exes += glob.glob(os.path.join(root, "*", "*", "*", "bin", "javaw.exe"))
    exes += [e for e in extra if e and os.path.isfile(e)]
    return exes


def set_gpu_high_performance(exes, backup=None):
    """GpuPreference=2 = 'Alto desempenho' em Configurações > Sistema > Tela > Gráficos."""
    import winreg
    for exe in exes:
        if backup is not None:
            _remember(backup, "HKEY_CURRENT_USER", GPU_KEY, exe)
        _reg_set(winreg.HKEY_CURRENT_USER, GPU_KEY, exe, "GpuPreference=2;", winreg.REG_SZ)
    return len(exes)


def ensure_gpu_for(exe):
    """Chamado a cada início de jogo: garante GPU dedicada para o executável (com backup)."""
    if not available() or not exe or not os.path.isfile(exe):
        return
    import winreg
    cur = _reg_get(winreg.HKEY_CURRENT_USER, GPU_KEY, exe)
    if cur and "GpuPreference=2" in str(cur[0]):
        return
    backup = _load_backup()
    set_gpu_high_performance([exe], backup)
    util.write_json(BACKUP, backup)


# ---------------------------------------------------------------- aplicar / desfazer
def status():
    if not available():
        return {}
    import winreg
    H = winreg.HKEY_CURRENT_USER
    gm = _reg_get(H, GAMEBAR_KEY, "AutoGameModeEnabled")
    dvr = _reg_get(H, DVR_KEY, "AppCaptureEnabled")
    hags = _reg_get(winreg.HKEY_LOCAL_MACHINE, HAGS_KEY, "HwSchMode")
    scheme = current_power_scheme() or ""
    lst = _schemes()
    line = next((l for l in lst.splitlines() if scheme.lower() in l), "")
    return {
        "game_mode": gm is None or gm[0] == 1,     # padrão do Win11 é ligado
        "dvr_off": dvr is not None and dvr[0] == 0,
        "hags": hags is not None and hags[0] == 2,
        "power": line.split("(")[-1].rstrip(") *").strip() if "(" in line else scheme,
        "gpu_count": len(game_executables()),
        "has_backup": os.path.isfile(BACKUP),
    }


def apply(extra_exes=(), power=True, game_mode=True, dvr=True, gpu=True, effects=False, log=print):
    if not available():
        raise RuntimeError("O otimizador só funciona no Windows.")
    import winreg
    H = winreg.HKEY_CURRENT_USER
    backup = _load_backup()
    if backup.get("power") is None:
        backup["power"] = current_power_scheme()
    try:
        _apply(H, backup, extra_exes, power, game_mode, dvr, gpu, effects, log)
    finally:                    # parou no meio: o que já mudou ainda pode ser desfeito
        util.write_json(BACKUP, backup)
    log("Pronto! Tudo pode ser desfeito no botão 'Restaurar padrões'.")


def _apply(H, backup, extra_exes, power, game_mode, dvr, gpu, effects, log):
    import winreg
    if gpu:
        n = set_gpu_high_performance(game_executables(extra_exes), backup)
        log(f"✔ GPU dedicada configurada para {n} executável(is) do jogo")
    if power:
        r = set_max_power(backup)
        log(f"✔ Plano de energia: {r}" if r else "✖ Não foi possível trocar o plano de energia")
    if game_mode:
        _remember(backup, "HKEY_CURRENT_USER", GAMEBAR_KEY, "AutoGameModeEnabled")
        _remember(backup, "HKEY_CURRENT_USER", GAMEBAR_KEY, "AllowAutoGameMode")
        _reg_set(H, GAMEBAR_KEY, "AutoGameModeEnabled", 1, winreg.REG_DWORD)
        _reg_set(H, GAMEBAR_KEY, "AllowAutoGameMode", 1, winreg.REG_DWORD)
        log("✔ Modo de Jogo do Windows ligado")
    if dvr:
        _remember(backup, "HKEY_CURRENT_USER", DVR_KEY, "AppCaptureEnabled")
        _remember(backup, "HKEY_CURRENT_USER", GCS_KEY, "GameDVR_Enabled")
        _reg_set(H, DVR_KEY, "AppCaptureEnabled", 0, winreg.REG_DWORD)
        _reg_set(H, GCS_KEY, "GameDVR_Enabled", 0, winreg.REG_DWORD)
        log("✔ Gravação em segundo plano do Xbox Game Bar desligada")
    if effects:
        _remember(backup, "HKEY_CURRENT_USER", LOOK_KEY, "EnableTransparency")
        _reg_set(H, LOOK_KEY, "EnableTransparency", 0, winreg.REG_DWORD)
        log("✔ Transparência do Windows desligada")


def enable_hags(log=print):
    """Precisa de administrador: abre um prompt do UAC. Vale após reiniciar o PC."""
    backup = _load_backup()
    _remember(backup, "HKEY_LOCAL_MACHINE", HAGS_KEY, "HwSchMode")
    util.write_json(BACKUP, backup)
    _admin(f'reg add "HKLM\\{HAGS_KEY}" /v HwSchMode /t REG_DWORD /d 2 /f')
    log("Se você aceitou o pedido de administrador, reinicie o PC para ativar.")


def _restore_hags(val):
    """O valor fica em HKLM: só pede administrador se ele mudou mesmo. True se voltou."""
    import winreg

    def now():
        cur = _reg_get(winreg.HKEY_LOCAL_MACHINE, HAGS_KEY, "HwSchMode")
        return cur and cur[0]
    old = val and val[0]
    if now() != old:
        _admin(f'reg delete "HKLM\\{HAGS_KEY}" /v HwSchMode /f' if old is None else
               f'reg add "HKLM\\{HAGS_KEY}" /v HwSchMode /t REG_DWORD /d {int(old)} /f', wait=True)
    return now() == old


def restore(log=print):
    import winreg
    if not util.read_dict(BACKUP):
        log("Nada para restaurar.")
        return
    backup = _load_backup()
    failed = 0
    for tag, val in list(backup["registry"].items()):
        root_name, rest = tag.split("\\", 1)
        key, name = rest.rsplit("\\", 1) if not rest.startswith(GPU_KEY) else (GPU_KEY, rest[len(GPU_KEY) + 1:])
        root = getattr(winreg, root_name)
        try:
            if root_name == "HKEY_LOCAL_MACHINE":
                if not _restore_hags(val):
                    raise OSError
            elif val is None:
                _reg_del(root, key, name)
            else:
                _reg_set(root, key, name, val[0], val[1])
        except OSError:
            failed += 1
        else:
            del backup["registry"][tag]
    power = backup.get("power")
    if power:
        if power.lower() not in _schemes() and _schemes():      # o plano antigo foi apagado
            power = BALANCED
        if _run(["powercfg", "/setactive", power]).returncode == 0:
            backup["power"] = None
            made = [g for g in backup.pop("created_schemes", []) if g.lower() != power.lower()]
            for g in made:
                _run(["powercfg", "/delete", g])
        else:
            failed += 1
    if failed:                  # guarda o que faltou, para dar para tentar de novo
        util.write_json(BACKUP, backup)
        log(f"✖ {failed} ajuste(s) não voltaram ao original. Clique em Restaurar padrões para "
            "tentar de novo.")
        return
    os.remove(BACKUP)
    log("✔ Configurações originais do Windows restauradas.")


def heavy_processes(limit=8):
    """Programas que mais usam memória agora (para o usuário decidir fechar)."""
    if not available():
        return []
    out = _run(["tasklist", "/fo", "csv", "/nh"]).stdout
    procs = {}
    skip = {"system", "registry", "memory compression", "svchost.exe", "csrss.exe", "dwm.exe",
            "explorer.exe", "lsass.exe", "services.exe", "wininit.exe", "smss.exe", "winlogon.exe",
            "python.exe", "pythonw.exe", "chaorticlauncher.exe", "msmpeng.exe"}
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) < 5:
            continue
        name = parts[0]
        if name.lower() in skip:
            continue
        kb = int(re.sub(r"\D", "", parts[4]) or 0)
        procs[name] = procs.get(name, 0) + kb
    top = sorted(procs.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [(n, kb // 1024) for n, kb in top]
