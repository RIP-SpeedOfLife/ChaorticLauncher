"""Login Microsoft fácil, para todas as instâncias.

O launcher não tem um "Client ID" próprio da Microsoft, então usa o login do Horizon:
  1. mostra um código e abre microsoft.com/link (o código já vai copiado);
  2. você entra no site da Microsoft — a senha nunca passa pelo launcher;
  3. a conta vira uma conta "Microsoft" aqui; a cada vez que o jogo abre, o Horizon entrega uma
     sessão nova (o token fica só na memória)."""
import threading
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from core import auth, horizon

from . import theme as T


def start(app, on_done=None):
    """Fluxo completo. on_done(lista de contas importadas) roda na interface."""
    if not horizon.find_exe():
        _need_horizon(app)
        return

    def work():
        try:
            existing = horizon.accounts()
        except Exception:
            existing = []
        app.ui(_after_check, existing)

    def _after_check(existing):
        ready = [a for a in existing if a.get("ready")]
        if ready:
            names = ", ".join(a["name"] for a in ready)
            if messagebox.askyesno("Conta Microsoft",
                                   f"A conta {names} já está conectada.\nUsar ela em todas as "
                                   "instâncias?\n\n(Não = entrar com outra conta)"):
                _import(app, on_done)
                return
        _sign_in(app, on_done)

    threading.Thread(target=work, daemon=True).start()


def _import(app, on_done):
    def work():
        try:
            accs = auth.import_horizon_accounts()
            app.ui(_finish, accs, None)
        except Exception as e:
            app.ui(_finish, [], e)

    def _finish(accs, err):
        if err:
            messagebox.showerror("Conta Microsoft", str(err))
            return
        if not accs:
            messagebox.showwarning("Conta Microsoft", "Nenhuma conta foi conectada.")
            return
        messagebox.showinfo("Conta Microsoft", f"Pronto! Jogando como {accs[0]['name']} "
                                               "(conta original) em todas as instâncias.")
        app.refresh_account_label()
        if on_done:
            on_done(accs)
    threading.Thread(target=work, daemon=True).start()


def _sign_in(app, on_done):
    app.progress("Pedindo o código de login...", None)

    def work():
        try:
            app.ui(_code_window, app, *horizon.sign_in_start(), on_done)
        except Exception as e:
            app.ui(lambda: (app.progress("Pronto", 0), messagebox.showerror("Login", str(e))))
    threading.Thread(target=work, daemon=True).start()


def _code_window(app, proc, url, code, on_done):
    app.progress("Esperando você entrar no site da Microsoft...", None)
    app.clipboard_clear()
    app.clipboard_append(code)
    webbrowser.open(url)
    d = ctk.CTkToplevel(app, fg_color=T.BG)
    d.title("Entrar com Microsoft")
    d.geometry("500x380")
    d.transient(app)
    d.after(200, d.lift)
    ctk.CTkLabel(d, text="Entrar com a conta Microsoft", font=("Segoe UI", 20, "bold"),
                 text_color=T.GOLD).pack(pady=(20, 4))
    ctk.CTkLabel(d, text="1. No site que abriu, cole o código (Ctrl+V):",
                 font=("Segoe UI", 14)).pack(padx=24, pady=(10, 6), anchor="w")
    ctk.CTkLabel(d, text=code, font=("Consolas", 36, "bold"), text_color=T.CREAM,
                 fg_color=T.CARD, corner_radius=10, width=300, height=60).pack()
    ctk.CTkLabel(d, text="2. Entre com a conta que tem o Minecraft (a mesma do launcher "
                         "oficial).\n3. Pronto: volte aqui, a janela fecha sozinha.",
                 justify="left", font=("Segoe UI", 13)).pack(padx=24, pady=12, anchor="w")
    row = ctk.CTkFrame(d, fg_color="transparent")
    row.pack()
    ctk.CTkButton(row, text="Abrir o site de novo", fg_color=T.CARD, hover_color=T.CARD_H,
                  command=lambda: webbrowser.open(url)).pack(side="left", padx=4)
    ctk.CTkButton(row, text="Copiar código", fg_color=T.CARD, hover_color=T.CARD_H,
                  command=lambda: (app.clipboard_clear(), app.clipboard_append(code))).pack(
        side="left", padx=4)
    ctk.CTkLabel(d, text="A senha é digitada só no site da Microsoft.", text_color=T.MUTED).pack(
        pady=(10, 0))
    cancelled = []

    def wait():
        rc = proc.wait()
        app.ui(finished, rc)

    def finished(rc):
        app.progress("Pronto", 0)
        if d.winfo_exists():
            d.destroy()
        if cancelled:
            return
        if rc == 0:
            _import(app, on_done)
        else:
            out = "".join(getattr(proc, "fpsl_lines", []))
            messagebox.showerror("Login", "O login não terminou.\n\n" + out[-600:])

    def cancel():
        cancelled.append(1)
        try:
            proc.kill()
        except OSError:
            pass
        d.destroy()
    d.protocol("WM_DELETE_WINDOW", cancel)
    threading.Thread(target=wait, daemon=True).start()


def _need_horizon(app):
    if messagebox.askyesno(
            "Falta um componente",
            "Para entrar com a conta Microsoft o launcher usa o login do Horizon (um launcher "
            "gratuito que tem login Microsoft próprio).\n\nAbrir a página para instalar o Horizon?\nDepois "
            "de instalar, clique de novo em Entrar com Microsoft."):
        webbrowser.open(horizon.INSTALL_PAGE)
