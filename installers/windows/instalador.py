"""Instalador do Chaortic Launcher (Windows). Vira "Instalar Chaortic Launcher.exe" com o
ChaorticLauncher.exe embutido. Instala só para o usuário atual: não pede administrador."""
import os
import subprocess
import sys
import threading
import traceback

import customtkinter as ctk

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not getattr(sys, "frozen", False):
    sys.path.insert(0, ROOT)                 # rodando pelo código: acha o pacote core

from core import i18n, instalacao, util  # noqa: E402
i18n.install()

RED, RED_H, GOLD, GOLD_H = "#c8141e", "#a00f17", "#f5be14", "#d9a40c"
BG, CARD, CREAM, MUTED = "#0d0809", "#241618", "#fff4c8", "#b9a79c"


def res(*p):
    return os.path.join(getattr(sys, "_MEIPASS", ROOT), *p)


class Installer(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=BG)
        ctk.set_appearance_mode("dark")
        self.title(f"Instalar {util.APP_TITLE}")
        self.geometry("640x520")
        self.resizable(False, False)
        ico = res("assets", "icon.ico")
        if os.path.isfile(ico):
            self.after(260, lambda: self.iconbitmap(ico))
        try:
            from PIL import Image
            ban = ctk.CTkImage(Image.open(res("assets", "banner.png")), size=(600, 185))
            ctk.CTkLabel(self, text="", image=ban).pack(pady=(20, 10))
        except Exception:
            ctk.CTkLabel(self, text="CHAORTIC LAUNCHER", font=("Segoe UI Black", 30),
                         text_color=GOLD).pack(pady=30)
        ctk.CTkLabel(self, text=f"Versão {util.APP_VERSION}  •  instala só para você, sem "
                                "precisar de administrador", text_color=MUTED).pack()
        box = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        box.pack(fill="x", padx=24, pady=14)
        ctk.CTkLabel(box, text="Vai para:", text_color=MUTED).pack(anchor="w", padx=14,
                                                                   pady=(10, 0))
        ctk.CTkLabel(box, text=instalacao.install_dir(), text_color=CREAM).pack(anchor="w",
                                                                              padx=14)
        self.desk = ctk.CTkCheckBox(box, text="Criar atalho na Área de Trabalho",
                                    fg_color=RED, hover_color=RED_H)
        self.desk.select()
        self.desk.pack(anchor="w", padx=14, pady=(8, 12))
        self.status = ctk.CTkLabel(self, text="", text_color=GOLD)
        self.status.pack()
        self.bar = ctk.CTkProgressBar(self, mode="indeterminate", progress_color=GOLD,
                                      fg_color="#2a1c1e")
        self.btn = ctk.CTkButton(self, text="Instalar", height=46, width=240, fg_color=GOLD,
                                 hover_color=GOLD_H, text_color="#2a1500",
                                 font=("Segoe UI", 17, "bold"), command=self.install)
        self.btn.pack(pady=12)
        self.dst = None

    def install(self):
        self.btn.configure(state="disabled", text="Instalando...")
        self.bar.pack(fill="x", padx=60, before=self.btn)
        self.bar.start()
        desktop = bool(self.desk.get())

        def work():
            try:
                dst = instalacao.install_windows(
                    res(instalacao.EXE_NAME), desktop=desktop,
                    progress=lambda m: self.after(0, lambda: self.status.configure(text=m)))
                self.after(0, lambda: self.done(dst, None))
            except Exception as e:
                err = str(e) if isinstance(e, RuntimeError) else traceback.format_exc()
                self.after(0, lambda: self.done(None, err))
        threading.Thread(target=work, daemon=True).start()

    def done(self, dst, err):
        self.bar.stop()
        self.bar.pack_forget()
        if err:
            self.status.configure(text="Não deu certo:\n" + err[-400:], text_color="#e5484d")
            self.btn.configure(state="normal", text="Tentar de novo")
            return
        self.dst = dst
        self.status.configure(text="Instalado! Ache o Chaortic Launcher no Menu Iniciar.",
                              text_color=GOLD)
        self.btn.configure(state="normal", text="▶  Abrir agora", command=self.open_now)

    def open_now(self):
        subprocess.Popen([self.dst], cwd=os.path.dirname(self.dst))
        self.destroy()


if __name__ == "__main__":
    Installer().mainloop()
