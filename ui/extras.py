"""Easter egg: o consolezinho no canto abre os jogos secundários."""
import os
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import extras, util

from . import theme as T

GAMES = (
    ("bedrock", "⛏", "Minecraft: Bedrock Edition",
     "A versão do celular/console/Windows, com crossplay."),
    ("ddlc", "📓", "Doki Doki Literature Club!",
     "Um \"jogo de clube de literatura\" grátis… que não é bem o que parece.\n"
     "⚠ Terror psicológico: não é para crianças nem para quem se abala fácil."),
)


def add_trigger(parent, app):
    """O símbolo de console no cantinho (meio apagado; acende com o mouse)."""
    lbl = ctk.CTkLabel(parent, text="🎮", font=("Segoe UI Emoji", 13), text_color="#4a2a22",
                       cursor="hand2", width=22)
    lbl.bind("<Enter>", lambda e: lbl.configure(text_color=T.GOLD))
    lbl.bind("<Leave>", lambda e: lbl.configure(text_color="#4a2a22"))
    lbl.bind("<Button-1>", lambda e: ArcadeWindow.open(app))
    return lbl


class ArcadeWindow(ctk.CTkToplevel):
    _inst = None

    @classmethod
    def open(cls, app):
        if cls._inst is not None and cls._inst.winfo_exists():
            cls._inst.lift()
            cls._inst.focus_force()
            return
        cls._inst = cls(app)

    def __init__(self, app):
        super().__init__(app, fg_color="#0c0402")
        self.app = app
        self.title("??? — Jogos secundários")
        self.geometry("620x420")
        self.resizable(False, False)
        self.transient(app)
        self.after(150, self.lift)
        ctk.CTkLabel(self, text="🕹  VOCÊ ACHOU O FLIPERAMA", font=("Consolas", 22, "bold"),
                     text_color=T.GOLD).pack(pady=(20, 0))
        ctk.CTkLabel(self, text="> jogos secundários do Chaortic_", font=("Consolas", 13),
                     text_color="#6fd08c").pack(pady=(2, 12))
        self.cards = {}
        for key, ico, name, desc in GAMES:
            c = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12, border_width=1,
                             border_color="#4a2a22")
            c.pack(fill="x", padx=20, pady=6)
            c.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(c, text=ico, font=("Segoe UI Emoji", 30), width=56).grid(
                row=0, column=0, rowspan=3, padx=(12, 4), pady=12)
            ctk.CTkLabel(c, text=name, font=("Segoe UI", 15, "bold"), anchor="w").grid(
                row=0, column=1, sticky="w", pady=(10, 0))
            ctk.CTkLabel(c, text=desc, text_color=T.MUTED, anchor="w", justify="left",
                         wraplength=330, font=("Segoe UI", 11)).grid(row=1, column=1, sticky="w")
            st = ctk.CTkLabel(c, text="procurando…", text_color=T.MUTED, anchor="w",
                              font=("Segoe UI", 11, "italic"))
            st.grid(row=2, column=1, sticky="w", pady=(0, 10))
            btns = ctk.CTkFrame(c, fg_color="transparent")
            btns.grid(row=0, column=2, rowspan=3, padx=12)
            self.cards[key] = (st, btns)
        ctk.CTkLabel(self, text="press start", font=("Consolas", 10),
                     text_color="#4a2a22").pack(side="bottom", pady=8)
        self.refresh()

    def refresh(self):
        self.app.bg(lambda: (extras.bedrock_status(), extras.ddlc_status()), self._show)

    def _btn(self, parent, text, cmd, main=True):
        ctk.CTkButton(parent, text=text, width=120, height=32,
                      fg_color=T.GOLD if main else T.PANEL,
                      text_color=T.GOLD_TXT if main else T.CREAM,
                      hover_color=T.GREEN_H if main else T.CARD_H, command=cmd).pack(pady=2)

    def _show(self, r):
        if not self.winfo_exists():
            return
        bed, dd = r
        for key in self.cards:
            for w in self.cards[key][1].winfo_children():
                w.destroy()
        # ---- Bedrock
        st, b = self.cards["bedrock"]
        linux = util.os_name() == "linux"
        if util.os_name() == "osx":
            st.configure(text="não existe Minecraft Bedrock para Mac (só Windows, celular e "
                              "consoles)", text_color=T.MUTED)
        elif bed["installed"]:
            st.configure(text=f"✔ instalado ({bed['how']}"
                              + (f" {bed['version']}" if bed.get("version") else "") + ")",
                         text_color="#6fd08c")
            self._btn(b, "▶ Jogar", self._play_bedrock)
        else:
            st.configure(text=("não instalado. No Linux usa o mcpelauncher (comunidade) e "
                               "precisa ter o Minecraft na Google Play." if linux else
                               "não instalado"), text_color=T.MUTED)
            self._btn(b, "Como instalar" if linux else "Abrir na Store", extras.get_bedrock)
        # ---- DDLC
        st, b = self.cards["ddlc"]
        if dd["installed"]:
            st.configure(text="✔ instalado (" + ("Steam" if dd["how"] == "steam" else
                                                 os.path.basename(dd["path"])) + ")",
                         text_color="#6fd08c")
            self._btn(b, "▶ Jogar", lambda: self._play_ddlc(dd))
        else:
            st.configure(text="não instalado — é grátis", text_color=T.MUTED)
            if dd.get("steam"):
                self._btn(b, "Baixar na Steam", lambda: (extras.get_ddlc(True),
                                                         self.after(4000, self.refresh)))
            self._btn(b, "Site oficial", lambda: extras.get_ddlc(False), main=not dd.get("steam"))
            self._btn(b, "Já baixei…", self._pick_ddlc, main=False)

    def _play_bedrock(self):
        try:
            extras.play_bedrock()
            self.app.status.configure(text="Abrindo o Minecraft Bedrock…")
        except Exception as e:
            messagebox.showerror("Bedrock", str(e), parent=self)

    def _play_ddlc(self, st):
        try:
            extras.play_ddlc(st)
            self.app.status.configure(text="Just Monika.")
        except Exception as e:
            messagebox.showerror("DDLC", str(e), parent=self)

    def _pick_ddlc(self):
        if util.os_name() == "osx":      # no Mac o jogo é uma pasta DDLC.app
            p = filedialog.askdirectory(parent=self, title="Escolha o DDLC.app")
            if p and not p.endswith(".app"):
                p = extras.find_ddlc_in(p) or ""
            if p:
                extras.set_ddlc_path(p)
                self.refresh()
            return
        types = [("DDLC", "DDLC.exe")] if util.os_name() == "windows" else [("DDLC", "DDLC.sh")]
        p = filedialog.askopenfilename(parent=self, title="Escolha o DDLC.exe (da pasta que você "
                                                          "extraiu do site)", filetypes=types)
        if p:
            extras.set_ddlc_path(p)
            self.refresh()
