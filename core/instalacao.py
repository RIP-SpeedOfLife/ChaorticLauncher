"""Instalar / desinstalar o Chaortic Launcher para o usuário atual (sem administrador).

Windows: %LOCALAPPDATA%\\Programs\\Chaortic Launcher + atalhos (Área de Trabalho e Menu Iniciar)
         + entrada em "Aplicativos instalados" (HKCU), que chama "ChaorticLauncher.exe --desinstalar".
Linux:   ~/.local/share/chaortic-launcher-app + atalho .desktop no menu de aplicativos.

Nada aqui toca na pasta .minecraft. Os dados (instâncias, mundos, contas) só são apagados se
o usuário confirmar duas vezes."""
import os
import shutil
import subprocess
import sys

from . import util

APP_ID = "ChaorticLauncher"
EXE_NAME = "ChaorticLauncher.exe"
NO_WINDOW = 0x08000000
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ChaorticLauncher"


def is_windows():
    return util.os_name() == "windows"


def install_dir() -> str:
    if is_windows():
        root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(root, "Programs", "Chaortic Launcher")
    if util.os_name() == "osx":
        return os.path.expanduser("~/Library/Application Support/Chaortic Launcher App")
    return os.path.join(os.path.expanduser("~"), ".local", "share", "chaortic-launcher-app")


def is_installed_copy() -> bool:
    """True quando quem está rodando é a cópia instalada (e não a portátil)."""
    exe = os.path.normcase(os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                           else sys.argv[0]))
    return exe.startswith(os.path.normcase(install_dir()) + os.sep)


# ---------------------------------------------------------------- Windows
def _ps(script: str) -> str:
    # sem isto o PowerShell responde na página de código do console e perde os acentos
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    return r.stdout.strip()


def _shortcut_paths():
    out = _ps("[Environment]::GetFolderPath('Desktop'); [Environment]::GetFolderPath('Programs')")
    lines = [l for l in out.splitlines() if l.strip()]
    desk = lines[0] if lines else os.path.join(os.path.expanduser("~"), "Desktop")
    progs = lines[1] if len(lines) > 1 else ""
    name = util.APP_TITLE + ".lnk"
    return [os.path.join(desk, name)] + ([os.path.join(progs, name)] if progs else [])


def _make_shortcut(lnk, target, icon):
    def q(x):
        return x.replace("'", "''")
    _ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(lnk)}');"
        f"$s.TargetPath='{q(target)}';$s.WorkingDirectory='{q(os.path.dirname(target))}';"
        f"$s.IconLocation='{q(icon)},0';$s.Description='{q(util.APP_TITLE)}';$s.Save()")


def install_windows(src_exe: str, desktop=True, progress=None) -> str:
    import winreg
    dst_dir = install_dir()
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, EXE_NAME)
    if progress:
        progress("Copiando o launcher...")
    tmp = dst + ".novo"
    shutil.copyfile(src_exe, tmp)
    try:
        os.replace(tmp, dst)
    except PermissionError:
        os.remove(tmp)
        raise RuntimeError("O Chaortic Launcher está aberto. Feche-o e tente de novo.")
    if progress:
        progress("Criando atalhos...")
    links = _shortcut_paths()
    for i, lnk in enumerate(links):
        if i == 0 and not desktop:
            continue
        _make_shortcut(lnk, dst, dst)
    size_kb = os.path.getsize(dst) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, val in (("DisplayName", util.APP_TITLE), ("DisplayVersion", util.APP_VERSION),
                          ("Publisher", "Chaortic"), ("DisplayIcon", dst),
                          ("InstallLocation", dst_dir),
                          ("UninstallString", f'"{dst}" --desinstalar')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    return dst


def uninstall_windows(remove_data: bool):
    import winreg
    for lnk in _shortcut_paths():
        if os.path.isfile(lnk):
            os.remove(lnk)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    targets = [install_dir()]
    if remove_data:
        targets.append(installed_data_dir())
    # o .exe está rodando: um .cmd temporário apaga as pastas assim que ele fechar
    targets = [t for t in targets if _safe_target(t)]
    # UTF-8 (chcp 65001): a pasta do usuário pode ter acento ou outro alfabeto
    names = [t.replace("%", "%%") for t in targets]
    lines = ["@echo off", "chcp 65001 >nul", "for /l %%i in (1,1,30) do ("]
    lines += [f'  if exist "{t}" rmdir /s /q "{t}" 2>nul' for t in names]
    lines.append("  " + " ".join(f'if not exist "{t}"' for t in names) + " goto fim")
    lines += ["  ping -n 2 127.0.0.1 >nul", ")", ":fim", '(goto) 2>nul & del "%~f0"']
    import tempfile
    script = os.path.join(tempfile.gettempdir(), "chaortic_desinstalar.cmd")
    with open(script, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")
    subprocess.Popen(["cmd", "/c", script], creationflags=NO_WINDOW,
                     cwd=os.path.expanduser("~"), close_fds=True)


# ---------------------------------------------------------------- Linux
def desktop_file() -> str:
    root = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(root, "applications", "chaortic-launcher.desktop")


def uninstall_linux(remove_data: bool):
    if os.path.isfile(desktop_file()):
        os.remove(desktop_file())
    desk = os.path.join(os.path.expanduser("~"), "Desktop", "chaortic-launcher.desktop")
    if os.path.isfile(desk):
        os.remove(desk)
    for t in [install_dir()] + ([installed_data_dir()] if remove_data else []):
        if _safe_target(t) and os.path.isdir(t):
            shutil.rmtree(t, ignore_errors=True)
    link = os.path.expanduser("~/.local/bin/chaortic-launcher")
    if os.path.islink(link) or os.path.isfile(link):
        os.remove(link)


# ---------------------------------------------------------------- Mac
MAC_APP = os.path.expanduser("~/Applications/Chaortic Launcher.app")


def uninstall_mac(remove_data: bool):
    for t in [MAC_APP, install_dir()] + ([installed_data_dir()] if remove_data else []):
        if _safe_target(t) and os.path.isdir(t):
            shutil.rmtree(t, ignore_errors=True)


# ---------------------------------------------------------------- comum
def installed_data_dir() -> str:
    if is_windows():
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(root, "Chaortic Launcher")
    if util.os_name() == "osx":
        return os.path.expanduser("~/Library/Application Support/Chaortic Launcher")
    root = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(root, "chaortic-launcher")


def _safe_target(path: str) -> bool:
    """Só apaga as pastas do próprio launcher, nunca a .minecraft nem a pasta do usuário."""
    p = os.path.normcase(os.path.abspath(path))
    forbidden = {os.path.normcase(os.path.abspath(x)) for x in
                 (os.path.expanduser("~"), util.default_minecraft_dir(), util.minecraft_dir())}
    name = os.path.basename(p).lower()
    return p not in forbidden and "chaortic" in name


def uninstall(remove_data: bool):
    if is_windows():
        uninstall_windows(remove_data)
    elif util.os_name() == "osx":
        uninstall_mac(remove_data)
    else:
        uninstall_linux(remove_data)


def run_uninstaller():
    """Chamado com --desinstalar: só caixas de diálogo, sem abrir o launcher."""
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    title = f"Desinstalar {util.APP_TITLE}"
    if not messagebox.askyesno(title, f"Remover o {util.APP_TITLE} deste computador?\n\n"
                                      "A sua pasta .minecraft não é mexida.", parent=root):
        return
    data = installed_data_dir()
    remove_data = False
    if os.path.isdir(data):
        remove_data = messagebox.askyesno(
            title, "Apagar também os DADOS do launcher?\n\n"
                   "Isso inclui instâncias, MUNDOS salvos nelas, contas e configurações:\n"
                   f"{data}\n\nEscolha Não para guardar (recomendado).",
            icon="warning", default="no", parent=root)
        if remove_data:
            remove_data = messagebox.askyesno(
                title, "Tem certeza? Os mundos das instâncias serão apagados para sempre.\n"
                       "(Mundos da pasta .minecraft não são apagados.)",
                icon="warning", default="no", parent=root)
    uninstall(remove_data)
    messagebox.showinfo(title, "Pronto, o launcher foi removido." +
                        ("" if remove_data else f"\nOs seus dados ficaram em:\n{data}"),
                        parent=root)
    root.destroy()
