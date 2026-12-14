"""Jogos secundários (easter egg): Minecraft Bedrock e Doki Doki Literature Club.

Bedrock
  Windows: o app da Microsoft Store/Xbox (Microsoft.MinecraftUWP).
  Linux:   não existe versão oficial; o jeito é o "Minecraft Bedrock Launcher" (mcpelauncher),
           projeto da comunidade que roda a versão de Android. Precisa ter comprado o Minecraft
           na Google Play (ele baixa o jogo com a sua conta Google).
DDLC
  Grátis na Steam (app 698780) ou no site oficial ddlc.moe (Windows/Linux/Mac). Também dá
  para escolher o DDLC.exe / DDLC.sh baixado do site."""
import glob
import os
import re
import shutil
import subprocess
import webbrowser

from . import auth, util

NO_WINDOW = 0x08000000
BEDROCK_PKG = "Microsoft.MinecraftUWP"
BEDROCK_APPID = "Microsoft.MinecraftUWP_8wekyb3d8bbwe!Game"
BEDROCK_STORE = "ms-windows-store://pdp/?productid=9NBLGGH2JHXJ"
MCPE_FLATPAK = "io.mrarm.mcpelauncher"
MCPE_INFO = "https://minecraft-linux.github.io/"
DDLC_STEAM = 698780
DDLC_SITE = "https://ddlc.moe/"


# ------------------------------------------------------------------ Bedrock
def bedrock_status():
    """{"installed": bool, "how": texto, "version": str|None}"""
    os_ = util.os_name()
    if os_ == "windows":
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                f"(Get-AppxPackage -Name {BEDROCK_PKG}).Version"],
                               capture_output=True, text=True, timeout=30,
                               creationflags=NO_WINDOW)
            v = r.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            v = ""
        return {"installed": bool(v), "version": v or None, "how": "Microsoft Store"}
    if os_ == "linux":
        if shutil.which("mcpelauncher-ui-qt"):
            return {"installed": True, "version": None, "how": "mcpelauncher"}
        if shutil.which("flatpak"):
            r = subprocess.run(["flatpak", "info", MCPE_FLATPAK], capture_output=True, text=True)
            if r.returncode == 0:
                m = re.search(r"Version:\s*(\S+)", r.stdout)
                return {"installed": True, "version": m.group(1) if m else None,
                        "how": "mcpelauncher (Flatpak)"}
        return {"installed": False, "version": None, "how": "mcpelauncher"}
    return {"installed": False, "version": None, "how": "mac"}   # não existe Bedrock para Mac


def play_bedrock():
    os_ = util.os_name()
    if os_ == "windows":
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{BEDROCK_APPID}"])
        return
    if shutil.which("mcpelauncher-ui-qt"):
        subprocess.Popen(["mcpelauncher-ui-qt"], start_new_session=True)
    else:
        subprocess.Popen(["flatpak", "run", MCPE_FLATPAK], start_new_session=True)


def get_bedrock():
    if util.os_name() == "windows":
        webbrowser.open(BEDROCK_STORE)
    elif util.os_name() == "linux":
        webbrowser.open(MCPE_INFO)


# ------------------------------------------------------------------ DDLC
def _steam_roots():
    roots = []
    if util.os_name() == "windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                roots.append(winreg.QueryValueEx(k, "SteamPath")[0])
        except OSError:
            pass
        roots.append(r"C:\Program Files (x86)\Steam")
    elif util.os_name() == "osx":
        roots.append(os.path.expanduser("~/Library/Application Support/Steam"))
    else:
        h = os.path.expanduser("~")
        roots += [f"{h}/.steam/steam", f"{h}/.local/share/Steam",
                  f"{h}/.var/app/com.valvesoftware.Steam/.local/share/Steam"]
    return [os.path.normpath(r) for r in roots if r and os.path.isdir(r)]


def _steam_libraries():
    libs = []
    for root in _steam_roots():
        libs.append(root)
        vdf = os.path.join(root, "steamapps", "libraryfolders.vdf")
        try:
            with open(vdf, encoding="utf-8", errors="replace") as f:
                for p in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                    libs.append(os.path.normpath(p.replace("\\\\", "\\")))
        except OSError:
            pass
    out = []
    for l in libs:
        if l not in out:
            out.append(l)
    return out


def steam_installed():
    return bool(_steam_roots())


def ddlc_status():
    """{"installed", "how": "steam"|"arquivo", "path"}"""
    custom = auth.settings().get("ddlc_path")
    if custom and (os.path.isfile(custom) or custom.endswith(".app") and os.path.isdir(custom)):
        return {"installed": True, "how": "arquivo", "path": custom}
    for lib in _steam_libraries():
        if os.path.isfile(os.path.join(lib, "steamapps", f"appmanifest_{DDLC_STEAM}.acf")):
            return {"installed": True, "how": "steam", "path": lib}
    return {"installed": False, "how": None, "path": None, "steam": steam_installed()}


def play_ddlc(st):
    if st["how"] == "arquivo":
        p = st["path"]
        if p.endswith(".app"):
            subprocess.Popen(["open", p])
        elif p.endswith(".sh"):
            subprocess.Popen(["sh", p], cwd=os.path.dirname(p), start_new_session=True)
        else:
            subprocess.Popen([p], cwd=os.path.dirname(p))
        return
    _open(f"steam://rungameid/{DDLC_STEAM}")


def get_ddlc(steam=True):
    if steam and steam_installed():
        _open(f"steam://install/{DDLC_STEAM}")
    else:
        webbrowser.open(DDLC_SITE)


def set_ddlc_path(path):
    st = auth.settings()
    st["ddlc_path"] = path or ""
    auth.save_settings(st)


def find_ddlc_in(folder):
    """Procura DDLC.exe / DDLC.sh numa pasta extraída do zip do site."""
    for pat in ("DDLC.exe", "DDLC.sh", "DDLC.app", "*/DDLC.exe", "*/DDLC.sh", "*/DDLC.app"):
        hit = glob.glob(os.path.join(folder, pat))
        if hit:
            return hit[0]
    return None


def _open(uri):
    if util.os_name() == "windows":
        os.startfile(uri)
    elif util.os_name() == "osx":
        subprocess.Popen(["open", uri])
    else:
        subprocess.Popen(["xdg-open", uri], start_new_session=True)
