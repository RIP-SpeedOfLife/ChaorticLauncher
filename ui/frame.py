"""Moldura própria da janela (Windows): barra de título marrom, borda e botões _ □ X vermelhos.

A janela vira "sem moldura" (overrideredirect) e o resto é refeito:
  * arrastar pela barra (usa o movimento nativo do Windows, então o Aero Snap funciona);
  * clique duplo maximiza/restaura (na área de trabalho do monitor onde a janela está);
  * bordas e cantos redimensionam;
  * continua aparecendo na barra de tarefas e no Alt+Tab, e minimiza normalmente.
No Linux/Mac (ou se o usuário preferir) fica a moldura normal do sistema.
As janelas secundárias ganham a barra de título marrom e borda vermelha pelo próprio Windows 11."""
import ctypes
import tkinter as tk

import customtkinter as ctk

from core import util

from . import theme as T

GWL_EXSTYLE, GWL_STYLE = -20, -16
WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = 0x00040000, 0x00000080
WS_MINIMIZEBOX, WS_SYSMENU = 0x00020000, 0x00080000
WM_SYSCOMMAND, SC_MOVE_CAPTION = 0x0112, 0xF012
SC_MINIMIZE, SC_RESTORE = 0xF020, 0xF120
# Importante: só PostMessage (assíncrono). SendMessage/ShowWindow rodam o loop do Windows
# dentro da chamada do Python e derrubam o Tk (o GIL fica solto no meio do callback).
SW_MINIMIZE, SW_RESTORE = 6, 9
BORDER = 3


def _hex_bgr(color):
    color = color.lstrip("#")
    r, g, b = int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)
    return b << 16 | g << 8 | r


def dwm_colors(win, caption=T.TITLE_BG, border=T.FRAME_RED, text=T.CREAM):
    """Windows 11: pinta a barra de título nativa e a borda (janelas secundárias)."""
    if util.os_name() != "windows":
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        for attr, val in ((20, 1), (33, 1), (34, _hex_bgr(border)), (35, _hex_bgr(caption)),
                          (36, _hex_bgr(text))):
            v = ctypes.c_int(val)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v),
                                                       ctypes.sizeof(v))
    except Exception:
        pass


def _ptr_fns():
    u = ctypes.windll.user32
    get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
    set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
    get.restype = ctypes.c_ssize_t
    get.argtypes = [ctypes.c_void_p, ctypes.c_int]
    set_.restype = ctypes.c_ssize_t
    set_.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    return get, set_


class _Glyph(tk.Canvas):
    """Botão desenhado (traço, quadrado ou X) em vermelho, como no desenho."""

    def __init__(self, master, kind, command):
        super().__init__(master, width=46, height=34, bg=T.TITLE_BG, highlightthickness=0,
                         cursor="hand2")
        self.kind, self.command = kind, command
        self.hover_bg = "#c8141e" if kind == "close" else "#3a1208"
        self._draw(T.FRAME_RED)
        self.bind("<Enter>", lambda e: (self.configure(bg=self.hover_bg),
                                        self._draw(T.CREAM if kind == "close" else T.FRAME_RED)))
        self.bind("<Leave>", lambda e: (self.configure(bg=T.TITLE_BG), self._draw(T.FRAME_RED)))
        # como no Windows: só age se soltar o clique em cima do botão
        self.bind("<ButtonRelease-1>", self._release)

    def _release(self, e):
        if 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.command()

    def set_kind(self, kind):
        self.kind = kind
        self._draw(T.FRAME_RED)

    def _draw(self, color):
        self.delete("all")
        w = 3
        if self.kind == "min":
            self.create_line(16, 22, 30, 22, fill=color, width=w, capstyle="round")
        elif self.kind == "max":
            self.create_rectangle(17, 10, 29, 22, outline=color, width=w)
        elif self.kind == "restore":   # dois quadrados, como nas outras janelas
            self.create_line(20, 10, 31, 10, 31, 21, fill=color, width=2)
            self.create_rectangle(15, 13, 27, 25, outline=color, width=2)
        else:
            self.create_line(17, 10, 29, 22, fill=color, width=w, capstyle="round")
            self.create_line(29, 10, 17, 22, fill=color, width=w, capstyle="round")


class CustomFrame:
    """Aplica a moldura no App. Use frame.body como área para o conteúdo."""
    min_size = (860, 540)

    def __init__(self, app, title, icon_img=None):
        self.app = app
        self.enabled = util.os_name() == "windows" and not \
            __import__("core.auth", fromlist=["settings"]).settings().get("native_frame", False)
        self.maximized = False
        self._normal_geo = None
        self._rs_to = self._outline = None      # redimensionando: tamanho novo e contorno
        if not self.enabled:
            self.body = ctk.CTkFrame(app, fg_color=T.BG, corner_radius=0)
            self.body.pack(fill="both", expand=True)
            return
        app.configure(fg_color=T.FRAME_RED)
        app.overrideredirect(True)
        shell = ctk.CTkFrame(app, fg_color=T.BG, corner_radius=0)
        shell.pack(fill="both", expand=True, padx=BORDER, pady=BORDER)
        bar = tk.Frame(shell, bg=T.TITLE_BG, height=36)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Frame(shell, bg=T.FRAME_RED, height=2).pack(fill="x")   # linha vermelha da barra
        if icon_img is not None:
            self._icon = icon_img
            tk.Label(bar, image=icon_img, bg=T.TITLE_BG).pack(side="left", padx=(10, 6))
        tl = tk.Label(bar, text=title, bg=T.TITLE_BG, fg=T.CREAM,
                      font=("Segoe UI Semibold", 10))
        tl.pack(side="left")
        self.glyphs = {}
        for kind, cmd in (("close", self.close), ("max", self.toggle_max),
                          ("min", self.minimize)):
            self.glyphs[kind] = _Glyph(bar, kind, cmd)
            self.glyphs[kind].pack(side="right")
        for w in (bar, tl):
            w.bind("<ButtonPress-1>", self._drag)
            w.bind("<Double-Button-1>", lambda e: self.toggle_max())
        self.body = ctk.CTkFrame(shell, fg_color=T.BG, corner_radius=0)
        self.body.pack(fill="both", expand=True)
        self._grips()
        app.after(60, self._as_app_window)
        app.bind("<Map>", self._on_map, add="+")

    # ------------------------------------------------------------ Windows
    def hwnd(self):
        return ctypes.windll.user32.GetParent(self.app.winfo_id())

    def _as_app_window(self):
        """Sem moldura o Windows esconde da barra de tarefas; isso devolve o botão lá."""
        get, set_ = _ptr_fns()
        h = self.hwnd()
        set_(h, GWL_EXSTYLE, (get(h, GWL_EXSTYLE) & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
        set_(h, GWL_STYLE, get(h, GWL_STYLE) | WS_MINIMIZEBOX | WS_SYSMENU)
        try:   # quinas retas (o Windows 11 arredonda sozinho; 1 = não arredondar)
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(v), 4)
        except Exception:
            pass
        self.app.withdraw()
        self.app.after(10, self.app.deiconify)

    def _on_map(self, _e=None):
        # depois de restaurar pela barra de tarefas, garante que a janela redesenha
        self.app.after(30, self.app.update_idletasks)

    def _drag(self, _e):
        if self.maximized:
            return
        ctypes.windll.user32.ReleaseCapture()
        ctypes.windll.user32.PostMessageW(self.hwnd(), WM_SYSCOMMAND, SC_MOVE_CAPTION, 0)

    def minimize(self):
        if self.enabled:
            ctypes.windll.user32.PostMessageW(self.hwnd(), WM_SYSCOMMAND, SC_MINIMIZE, 0)
        else:
            self.app.iconify()

    def restore(self):
        if self.enabled:
            ctypes.windll.user32.PostMessageW(self.hwnd(), WM_SYSCOMMAND, SC_RESTORE, 0)
            self.app.after(150, self.app.lift)
        else:
            self.app.deiconify()

    def is_minimized(self):
        if self.enabled:
            return bool(ctypes.windll.user32.IsIconic(self.hwnd()))
        return self.app.state() == "iconic"

    def close(self):
        self.app.event_generate("<<FecharJanela>>")
        self.app.on_close() if hasattr(self.app, "on_close") else self.app.destroy()

    def _work_area(self):
        class RECT(ctypes.Structure):
            _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long),
                        ("b", ctypes.c_long)]

        class MI(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("mon", RECT), ("work", RECT),
                        ("flags", ctypes.c_ulong)]
        u = ctypes.windll.user32
        u.MonitorFromWindow.restype = ctypes.c_void_p
        mon = u.MonitorFromWindow(ctypes.c_void_p(self.hwnd()), 2)
        mi = MI()
        mi.cb = ctypes.sizeof(MI)
        u.GetMonitorInfoW(ctypes.c_void_p(mon), ctypes.byref(mi))
        w = mi.work
        return w.l, w.t, w.r - w.l, w.b - w.t

    def toggle_max(self):
        if not self.enabled:
            self.app.state("normal" if self.app.state() == "zoomed" else "zoomed")
            return
        if self.maximized:
            tk.Tk.geometry(self.app, self._normal_geo)
            self.maximized = False
        else:
            self._normal_geo = tk.Tk.geometry(self.app)
            x, y, w, h = self._work_area()
            tk.Tk.geometry(self.app, f"{w}x{h}+{x}+{y}")
            self.maximized = True
        self._sync_glyph()

    def _sync_glyph(self):
        g = getattr(self, "glyphs", {}).get("max")
        if g:
            g.set_kind("restore" if self.maximized else "max")

    # ------------------------------------------------------------ redimensionar
    def _grips(self):
        spots = {"n": dict(relx=0, rely=0, relwidth=1, height=BORDER),
                 "s": dict(relx=0, rely=1, relwidth=1, height=BORDER, anchor="sw"),
                 "w": dict(relx=0, rely=0, relheight=1, width=BORDER),
                 "e": dict(relx=1, rely=0, relheight=1, width=BORDER, anchor="ne"),
                 "nw": dict(relx=0, rely=0, width=12, height=BORDER),
                 "ne": dict(relx=1, rely=0, width=12, height=BORDER, anchor="ne"),
                 "sw": dict(relx=0, rely=1, width=12, height=BORDER, anchor="sw"),
                 "se": dict(relx=1, rely=1, width=14, height=14, anchor="se")}
        cursors = {"n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
                   "w": "sb_h_double_arrow", "e": "sb_h_double_arrow",
                   "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw",
                   "sw": "size_ne_sw"}
        for side, place in spots.items():
            g = tk.Frame(self.app, bg=T.FRAME_RED, cursor=cursors[side])
            g.place(**place)
            g.bind("<ButtonPress-1>", lambda e, s=side: self._start_resize(e, s))
            g.bind("<B1-Motion>", self._resize)
            g.bind("<ButtonRelease-1>", self._end_resize)

    def _start_resize(self, e, side):
        a = self.app
        self._rs = (side, e.x_root, e.y_root, a.winfo_rootx() - BORDER * 0,
                    a.winfo_rooty(), a.winfo_width(), a.winfo_height())
        self._rs_to = None

    def _resize(self, e):
        side, x0, y0, gx, gy, gw, gh = self._rs
        dx, dy = e.x_root - x0, e.y_root - y0
        scale = ctk.ScalingTracker.get_window_scaling(self.app)
        min_w, min_h = (int(v * scale) for v in self.min_size)
        x, y, w, h = gx, gy, gw, gh
        if "e" in side:
            w = max(min_w, gw + dx)
        if "s" in side:
            h = max(min_h, gh + dy)
        if "w" in side:
            w = max(min_w, gw - dx)
            x = gx + gw - w
        if "n" in side:
            h = max(min_h, gh - dy)
            y = gy + gh - h
        # O Windows repinta a janela toda a cada pixel (uns 100 ms por passo, por mais leve que
        # seja a tela). Então só um contorno segue o mouse, e a janela muda uma vez, ao soltar.
        self._rs_to = (w, h, x, y)
        self._show_outline()

    def _show_outline(self):
        w, h, x, y = self._rs_to
        o = self._outline
        if o is None:
            o = self._outline = tk.Toplevel(self.app, bg=T.FRAME_RED)
            o.withdraw()
            o.overrideredirect(True)
            o.attributes("-topmost", True, "-transparentcolor", "#010203")
            tk.Frame(o, bg="#010203").pack(fill="both", expand=True, padx=BORDER, pady=BORDER)
        o.geometry(f"{w}x{h}+{x}+{y}")
        if o.state() == "withdrawn":
            o.deiconify()

    def _end_resize(self, _e=None):
        if self._outline is not None:
            self._outline.withdraw()
        if self._rs_to:
            w, h, x, y = self._rs_to
            self.maximized = False
            self._sync_glyph()
            tk.Tk.geometry(self.app, f"{w}x{h}+{x}+{y}")
        self._rs_to = None
