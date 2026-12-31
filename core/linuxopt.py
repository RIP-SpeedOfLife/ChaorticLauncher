"""Otimizador para Linux: só ajustes seguros e REVERSÍVEIS, sem sudo.

Quase tudo vale apenas para o processo do jogo (nada muda no sistema):
  1. GameMode (Feral): o jogo roda com "gamemoderun", que pede ao sistema CPU no máximo,
     prioridade e menos interrupções enquanto você joga. Precisa do pacote "gamemode".
  2. Placa de vídeo dedicada (notebooks com 2 GPUs): PRIME offload só para o Minecraft.
  3. OpenGL em várias threads do Mesa (mesa_glthread) para placas AMD/Intel.
O único ajuste que mexe no sistema:
  4. Perfil de energia "performance" (power-profiles-daemon). O perfil anterior fica salvo e
     volta no "Restaurar padrões".
"""
import glob
import os
import shutil
import subprocess

from . import util
from .util import DATA

BACKUP = os.path.join(DATA, "linuxopt_backup.json")
SETTINGS_KEY = "linux_opt"
OPTIONS = ("gamemode", "gpu", "glthread", "unlock", "power")


def available():
    return util.os_name() == "linux"


def _run(args, timeout=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return r.returncode, r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _which(name):
    return shutil.which(name)


# ---------------------------------------------------------------- detecção
def gpus():
    """Placas de vídeo pelo /sys: lista de 'nvidia' | 'amd' | 'intel' | 'outra'."""
    vendors = {"0x10de": "nvidia", "0x1002": "amd", "0x8086": "intel"}
    out = []
    for card in sorted(glob.glob("/sys/class/drm/card[0-9]*")):
        if "-" in os.path.basename(card):          # card0-HDMI-A-1 etc. são saídas
            continue
        try:
            with open(os.path.join(card, "device", "vendor")) as f:
                out.append(vendors.get(f.read().strip(), "outra"))
        except OSError:
            pass
    return out


def has_nvidia_driver():
    return os.path.isdir("/proc/driver/nvidia") or bool(_which("nvidia-smi"))


def hybrid():
    """True em notebook com integrada + dedicada (é quando escolher a GPU faz diferença)."""
    return len(gpus()) >= 2


def power_profile():
    if not _which("powerprofilesctl"):
        return None
    code, out = _run(["powerprofilesctl", "get"])
    return out if code == 0 and out else None


def power_profiles():
    if not _which("powerprofilesctl"):
        return []
    code, out = _run(["powerprofilesctl", "list"])
    names = []
    for line in out.splitlines():
        line = line.strip().lstrip("*").strip()
        if line.endswith(":") and " " not in line[:-1]:
            names.append(line[:-1])
    return names


def install_hint(pkg="gamemode"):
    if _which("apt-get"):
        return f"sudo apt install {pkg}"
    if _which("dnf"):
        return f"sudo dnf install {pkg}"
    if _which("pacman"):
        return f"sudo pacman -S {pkg}"
    if _which("zypper"):
        return f"sudo zypper install {pkg}"
    return f"instale o pacote '{pkg}' pela loja de aplicativos da sua distro"


# ---------------------------------------------------------------- estado salvo
def enabled():
    """Opções ligadas (ficam nas configurações do launcher; valem a cada início de jogo)."""
    from . import auth
    return dict(auth.settings().get(SETTINGS_KEY) or {})


def _save_enabled(opts):
    from . import auth
    st = auth.settings()
    if opts:
        st[SETTINGS_KEY] = opts
    else:
        st.pop(SETTINGS_KEY, None)
    auth.save_settings(st)


def game_wrapper(opts=None):
    """(prefixo do comando, variáveis de ambiente) para o processo do Minecraft."""
    if not available():
        return [], {}
    opts = enabled() if opts is None else opts
    prefix, env = [], {}
    if opts.get("gamemode") and _which("gamemoderun"):
        prefix.append(_which("gamemoderun"))
    nvidia = has_nvidia_driver()
    if opts.get("gpu") and hybrid():
        if nvidia and "nvidia" in gpus():
            env.update({"__NV_PRIME_RENDER_OFFLOAD": "1",
                        "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
                        "__VK_LAYER_NV_optimus": "NVIDIA_only"})
        else:
            env["DRI_PRIME"] = "1"
    if opts.get("glthread") and not (nvidia and env.get("__NV_PRIME_RENDER_OFFLOAD")):
        env["mesa_glthread"] = "true"
    if opts.get("unlock"):          # Vulkan (26.2+) no Mesa; OpenGL no Mesa e na NVIDIA
        env.update({"MESA_VK_WSI_PRESENT_MODE": "mailbox", "vblank_mode": "0",
                    "__GL_SYNC_TO_VBLANK": "0"})
    return prefix, env


# ---------------------------------------------------------------- aplicar / desfazer
def status():
    if not available():
        return {}
    g = gpus()
    return {
        "gpus": g,
        "hybrid": len(g) >= 2,
        "nvidia_driver": has_nvidia_driver(),
        "gamemode": bool(_which("gamemoderun")),
        "power": power_profile(),
        "power_tool": bool(_which("powerprofilesctl")),
        "enabled": enabled(),
        "has_backup": os.path.isfile(BACKUP),
    }


def apply(gamemode=True, gpu=True, glthread=True, power=True, unlock=False, log=print, **_):
    if not available():
        raise RuntimeError("Este otimizador é só para Linux.")
    st = status()
    opts = {}
    if gamemode:
        if st["gamemode"]:
            opts["gamemode"] = True
            log("✔ GameMode: o jogo vai abrir com gamemoderun")
        else:
            log(f"✖ GameMode não está instalado. Para instalar: {install_hint('gamemode')}")
    if gpu:
        if st["hybrid"]:
            opts["gpu"] = True
            kind = "NVIDIA (PRIME)" if st["nvidia_driver"] and "nvidia" in st["gpus"] else \
                "DRI_PRIME"
            log(f"✔ Placa de vídeo dedicada no Minecraft via {kind}")
        else:
            log("• Só há uma placa de vídeo: nada para trocar (tudo certo).")
    if glthread:
        on_nvidia = st["nvidia_driver"] and (not st["hybrid"] or opts.get("gpu"))
        if on_nvidia:
            log("• OpenGL em threads: é para AMD/Intel (Mesa). Com NVIDIA não precisa.")
        else:
            opts["glthread"] = True
            log("✔ OpenGL em várias threads (mesa_glthread) no Minecraft")
    if unlock:
        opts["unlock"] = True
        log("✔ FPS acima do monitor (com o VSync desligado no jogo)")
    if power:
        cur = st["power"]
        if not st["power_tool"]:
            log("• Perfil de energia: o power-profiles-daemon não está instalado (pulado).")
        elif "performance" not in power_profiles():
            log("• Perfil de energia 'performance' não existe neste PC (pulado).")
        elif cur == "performance":
            log("✔ Perfil de energia já está em performance")
        else:
            backup = util.read_dict(BACKUP)
            backup.setdefault("power", cur)
            util.write_json(BACKUP, backup)
            code, _o = _run(["powerprofilesctl", "set", "performance"])
            log("✔ Perfil de energia: performance" if code == 0 else
                "✖ Não foi possível trocar o perfil de energia")
    _save_enabled(opts)
    log("Pronto! Tudo pode ser desfeito no botão 'Restaurar padrões'.")
    return opts


def restore(log=print):
    _save_enabled({})
    backup = util.read_dict(BACKUP)
    if backup.get("power") and _which("powerprofilesctl"):
        code, _o = _run(["powerprofilesctl", "set", backup["power"]])
        if code != 0:               # o perfil antigo continua salvo para tentar de novo
            log("✖ Não foi possível voltar o perfil de energia")
            return
        log(f"✔ Perfil de energia de volta para: {backup['power']}")
    if os.path.isfile(BACKUP):
        os.remove(BACKUP)
    log("✔ Ajustes do jogo desligados. O sistema está como antes.")


def heavy_processes(limit=8):
    """Programas que mais usam memória agora (lido do /proc, sem precisar de nada)."""
    if not available():
        return []
    procs = {}
    skip = {"systemd", "kthreadd", "Xorg", "Xwayland", "pipewire", "python3", "python",
            "gnome-shell", "kwin_wayland", "kwin_x11", "plasmashell"}
    for d in glob.glob("/proc/[0-9]*"):
        try:
            with open(os.path.join(d, "comm")) as f:
                name = f.read().strip()
            with open(os.path.join(d, "status")) as f:
                rss = next((int(l.split()[1]) for l in f if l.startswith("VmRSS:")), 0)
        except (OSError, ValueError):
            continue
        if name in skip or rss <= 0:
            continue
        procs[name] = procs.get(name, 0) + rss
    top = sorted(procs.items(), key=lambda x: x[1], reverse=True)[:limit]
    return [(n, kb // 1024) for n, kb in top]
