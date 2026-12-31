"""Cores, tema do customtkinter e imagens do Chaortic Launcher (compartilhado pelas telas)."""
import os
import tkinter as tk

import customtkinter as ctk

from core import util

# Caos (vermelho) e celestial (dourado)
ACCENT = "#c8141e"      # vermelho do caos: botões principais
ACCENT_H = "#a00f17"
GREEN = "#f5be14"       # dourado celestial: JOGAR, instalar, aplicar
GREEN_H = "#d9a40c"
GOLD_TXT = "#2a1500"    # texto escuro sobre o dourado
GOLD = "#f5be14"
CREAM = "#fff4c8"
RED = "#e5484d"         # perigo (excluir)
BG = "#160602"
PANEL = "#1b0600"
CARD = "#2a0f08"
CARD_H = "#3a170f"
MUTED = "#b9a79c"

FRAME_RED = "#ff1a1a"   # moldura e botões da barra de título
TITLE_BG = "#1b0600"

ctk.set_appearance_mode("dark")


def apply_theme():
    """Troca o azul padrão do customtkinter pelas cores do Chaortic em todos os componentes."""
    t = ctk.ThemeManager.theme

    def put(widget, **colors):
        for k, v in colors.items():
            t.setdefault(widget, {})[k] = [v, v]

    put("CTkButton", fg_color=ACCENT, hover_color=ACCENT_H, border_color=GOLD)
    put("CTkCheckBox", fg_color=ACCENT, hover_color=ACCENT_H, border_color="#7a5a52",
        checkmark_color=CREAM)
    put("CTkSwitch", progress_color=GOLD, fg_color="#3a1c14", button_color=CREAM,
        button_hover_color="#ffffff")
    put("CTkSlider", button_color=GOLD, button_hover_color=GREEN_H, progress_color=ACCENT,
        fg_color="#3a1c14")
    put("CTkProgressBar", progress_color=GOLD, fg_color="#2e120b")
    put("CTkSegmentedButton", selected_color=ACCENT, selected_hover_color=ACCENT_H,
        unselected_color=CARD, unselected_hover_color=CARD_H, fg_color=CARD)
    put("CTkOptionMenu", fg_color=CARD, button_color=ACCENT, button_hover_color=ACCENT_H)
    put("CTkComboBox", fg_color="#200a05", border_color="#5a261a", button_color="#5a261a",
        button_hover_color=ACCENT)
    put("CTkEntry", fg_color="#200a05", border_color="#5a261a")
    put("CTkTextbox", fg_color=PANEL, border_color="#5a261a")
    put("CTkScrollbar", button_color="#5a261a", button_hover_color=ACCENT)
    put("CTkRadioButton", fg_color=ACCENT, hover_color=ACCENT_H)


apply_theme()

_IMG_CACHE = {}


def image(name, size):
    """Carrega uma imagem de assets/ como CTkImage (None se faltar)."""
    path = util.resource("assets", name)
    if not os.path.isfile(path):
        return None
    try:
        from PIL import Image
        return ctk.CTkImage(Image.open(path), size=size)
    except Exception:
        return None


def image_file(path, size):
    """CTkImage de um arquivo qualquer (skins, etc.)."""
    try:
        from PIL import Image
        return ctk.CTkImage(Image.open(path), size=size)
    except Exception:
        return None


def open_path(path):
    """Abre uma pasta ou arquivo no gerenciador do sistema."""
    import subprocess
    if os.path.isdir(path) or not os.path.exists(path):
        os.makedirs(path, exist_ok=True) if not os.path.splitext(path)[1] else None
    if util.os_name() == "windows":
        os.startfile(path)  # noqa
    elif util.os_name() == "osx":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def tree_style(master):
    """Estilo escuro para ttk.Treeview (arquivos e editor NBT)."""
    from tkinter import ttk
    scale = ctk.ScalingTracker.get_widget_scaling(master)
    st = ttk.Style(master)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure("Chaortic.Treeview", background=CARD, fieldbackground=CARD, foreground=CREAM,
                 bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL, borderwidth=0, rowheight=int(24 * scale),
                 font=("Segoe UI", 10))
    st.map("Chaortic.Treeview", background=[("selected", ACCENT)],
           foreground=[("selected", "#ffffff")])
    st.configure("Chaortic.Treeview.Heading", background=PANEL, foreground=GOLD,
                 font=("Segoe UI", 10, "bold"), relief="flat")
    st.map("Chaortic.Treeview.Heading", background=[("active", CARD_H)])
    st.configure("Vertical.TScrollbar", background=CARD_H, troughcolor=PANEL,
                 bordercolor=PANEL, arrowcolor=CREAM, lightcolor=CARD_H, darkcolor=CARD_H,
                 gripcount=0, relief="flat")
    st.map("Vertical.TScrollbar", background=[("disabled", PANEL), ("active", ACCENT)],
           lightcolor=[("disabled", PANEL)], darkcolor=[("disabled", PANEL)])
    return "Chaortic.Treeview"


def file_mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None


def confirm_overwrite(parent, path, mtime):
    """False se o arquivo mudou no disco desde 'mtime' e o usuário não quer gravar por cima."""
    from tkinter import messagebox
    now = file_mtime(path)
    return now in (None, mtime) or messagebox.askyesno(
        "Salvar", f"'{os.path.basename(path)}' mudou no disco depois que você abriu.\n\nSalvar "
                  "por cima do que está lá?", parent=parent)


def _no_forced_redraw(cls):
    """O customtkinter manda a janela inteira se recalcular a cada vez que desenha uma barra de
    rolagem ou um menu. Numa lista grande isso acontece a cada linha; o Tk já faz sozinho, uma
    vez só, quando fica livre."""
    init = cls.__init__

    def new_init(self, *a, **k):
        init(self, *a, **k)
        self._canvas.update_idletasks = lambda: None
    cls.__init__ = new_init


for _cls in (ctk.CTkScrollbar, ctk.CTkOptionMenu):
    _no_forced_redraw(_cls)


AWAY = -20000


def park(w):
    """Guarda a tela pronta fora da janela, com tamanho fixo: continua desenhada (voltar é só
    mover) e não é recalculada quando a janela muda de tamanho."""
    if w.winfo_manager() != "place" or w.place_info().get("x") != str(AWAY):
        p = w.master
        tk.Place.place_configure(w, x=AWAY, y=0, relwidth="", relheight="",
                                 width=max(p.winfo_width(), 200), height=max(p.winfo_height(), 200))


def front(w):
    tk.Place.place_configure(w, x=0, y=0, width="", height="", relwidth=1, relheight=1)


def is_front(w):
    return w.winfo_manager() == "place" and w.place_info().get("x") == "0"


def only(views, key):
    """Mostra views[key] e guarda as outras fora da janela."""
    show = views[key]
    front(show)
    for v in {id(v): v for v in views.values()}.values():
        if v is not show:
            park(v)


def plain(text):
    """Sem os códigos de cor do Minecraft (§a, §2...)."""
    import re
    return re.sub("§.", "", str(text))


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
