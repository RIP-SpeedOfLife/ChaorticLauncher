"""Login Microsoft, para todas as instâncias. A pessoa escolhe o caminho:
  - direto pelo Chaortic (core/msa.py): não precisa de outro programa, mas depende do cadastro do
    launcher na Microsoft (docs/LOGIN_MICROSOFT.md);
  - pelo Horizon (core/horizon.py): usa o login do Horizon, que precisa estar instalado.
Nos dois aparece um código para digitar em microsoft.com/link: a senha nunca passa pelo launcher."""
import os
import shutil
import subprocess
import threading
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from core import auth, horizon, msa

from . import theme as T

GUIDE = "https://github.com/RIP-SpeedOfLife/ChaorticLauncher/blob/main/docs/LOGIN_MICROSOFT.md"


def start(app, on_done=None):
    """Janela com os dois caminhos. on_done(lista de contas) roda na interface."""
    d = _window(app, "Entrar com Microsoft", "560x320")
    ctk.CTkLabel(d, text="Como você quer entrar?", font=("Segoe UI", 20, "bold"),
                 text_color=T.GOLD).pack(pady=(20, 8))
    ready = bool(msa.client_id())

    def option(title, text, button, command, main):
        f = ctk.CTkFrame(d, fg_color=T.CARD, corner_radius=10)
        f.pack(fill="x", padx=20, pady=6)
        ctk.CTkButton(f, text=button, width=110, fg_color=T.ACCENT if main else T.CARD_H,
                      hover_color=T.CARD_H, command=lambda: (d.destroy(), command(app, on_done))).pack(
            side="right", padx=14)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 15, "bold"), text_color=T.CREAM).pack(
            padx=14, pady=(10, 0), anchor="w")
        ctk.CTkLabel(f, text=text, text_color=T.MUTED, justify="left", wraplength=350).pack(
            padx=14, pady=(0, 10), anchor="w")

    option("Direto pelo Chaortic",
           "Não precisa instalar mais nada." if ready else
           "Ainda não liberado: falta o cadastro do launcher na Microsoft.",
           "Fazer login" if ready else "Cadastro", _direct if ready else _setup, ready)
    option("Pelo Horizon", "Usa o login do Horizon, um launcher gratuito que precisa estar instalado.",
           "Fazer login", _horizon, not ready)
    ctk.CTkLabel(d, text="Nos dois, a senha é digitada só no site da Microsoft.",
                 text_color=T.MUTED).pack(pady=(10, 0))


def _window(app, title, size):
    d = ctk.CTkToplevel(app, fg_color=T.BG)
    d.title(title)
    d.geometry(size)
    d.transient(app)
    d.after(200, d.lift)
    return d


# ---------------------------------------------------------------- direto
def _setup(app, on_done):
    """Para quem cuida do launcher: explica o cadastro e recebe o Client ID para testar."""
    d = _window(app, "Cadastro na Microsoft", "560x270")
    ctk.CTkLabel(d, text="Cadastro na Microsoft", font=("Segoe UI", 20, "bold"),
                 text_color=T.GOLD).pack(pady=(20, 6))
    ctk.CTkLabel(d, text="Esta parte é para quem cuida do launcher. A Microsoft só aceita login de um app "
                         "cadastrado e aprovado. Se você só quer jogar, entre pelo Horizon.",
                 justify="left", wraplength=510).pack(padx=24, anchor="w")
    ctk.CTkLabel(d, text="Client ID do cadastro:").pack(padx=24, pady=(14, 2), anchor="w")
    e = ctk.CTkEntry(d, width=510, placeholder_text="00000000-0000-0000-0000-000000000000")
    e.pack(padx=24)

    def save():
        v = e.get().strip()
        if not msa.good_id(v):
            messagebox.showwarning("Client ID", "O Client ID tem 36 caracteres, como "
                                                "00000000-0000-0000-0000-000000000000.", parent=d)
            return
        st = auth.settings()
        st["ms_client_id"] = v
        auth.save_settings(st)
        d.destroy()
        _direct(app, on_done)
    row = ctk.CTkFrame(d, fg_color="transparent")
    row.pack(pady=18)
    ctk.CTkButton(row, text="Ver o passo a passo", fg_color=T.CARD, hover_color=T.CARD_H,
                  command=lambda: webbrowser.open(GUIDE)).pack(side="left", padx=4)
    ctk.CTkButton(row, text="Salvar e testar", fg_color=T.ACCENT, command=save).pack(side="left", padx=4)


def _direct(app, on_done):
    app.progress("Pedindo o código de login...", None)
    cancelled = threading.Event()
    box = []

    def work():
        try:
            login = msa.start()
            app.ui(lambda: box.append(_code_window(app, login["url"], login["code"], cancelled.set)))
            s = msa.wait(login, cancelled.is_set)
            app.ui(finished, auth.add_msa(s) if s else None, None)
        except Exception as e:
            app.ui(finished, None, e)

    def finished(acc, err):
        app.progress("Pronto", 0)
        if box and box[0].winfo_exists():
            box[0].destroy()
        if err and not cancelled.is_set():
            messagebox.showerror("Login", str(err))
        elif acc:
            _welcome(app, [acc], on_done)
    threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- pelo Horizon
def _horizon(app, on_done):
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
        _welcome(app, accs, on_done)
    threading.Thread(target=work, daemon=True).start()


def _welcome(app, accs, on_done):
    messagebox.showinfo("Conta Microsoft", f"Pronto! Jogando como {accs[0]['name']} "
                                           "(conta original) em todas as instâncias.")
    app.refresh_account_label()
    if on_done:
        on_done(accs)


def _sign_in(app, on_done):
    app.progress("Pedindo o código de login...", None)

    def work():
        try:
            app.ui(_wait_horizon, app, *horizon.sign_in_start(), on_done)
        except Exception as e:
            app.ui(lambda: (app.progress("Pronto", 0), messagebox.showerror("Login", str(e))))
    threading.Thread(target=work, daemon=True).start()


def _wait_horizon(app, proc, url, code, on_done):
    cancelled = []

    def cancel():
        cancelled.append(1)
        try:
            proc.kill()
        except OSError:
            pass
    d = _code_window(app, url, code, cancel)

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
    threading.Thread(target=wait, daemon=True).start()


# ---------------------------------------------------------------- janela do código
def _code_window(app, url, code, on_cancel):
    """Mostra o código (já copiado). Quem chama fecha a janela quando o login termina."""
    app.progress("Esperando você entrar no site da Microsoft...", None)

    def copy(text):
        app.clipboard_clear()
        app.clipboard_append(text)
    copy(code)
    d = _window(app, "Entrar com Microsoft", "560x410")
    ctk.CTkLabel(d, text="Entre para jogar", font=("Segoe UI", 22, "bold"), text_color=T.GOLD).pack(
        padx=24, pady=(20, 4), anchor="w")
    ctk.CTkLabel(d, text="Use a conta Microsoft que tem o Minecraft: Java Edition (a mesma do launcher oficial).",
                 justify="left", wraplength=510).pack(padx=24, anchor="w")
    box = ctk.CTkFrame(d, fg_color=T.CARD, corner_radius=10)
    box.pack(fill="x", padx=24, pady=12)
    ctk.CTkButton(box, text="Copiar código", width=120, fg_color=T.CARD_H, hover_color=T.ACCENT,
                  command=lambda: copy(code)).pack(side="right", padx=14)
    ctk.CTkLabel(box, text="No site que vai abrir, digite este código (já está copiado):", text_color=T.MUTED,
                 justify="left", wraplength=340).pack(padx=14, pady=(10, 0), anchor="w")
    ctk.CTkLabel(box, text=code, font=("Consolas", 34, "bold"), text_color=T.CREAM).pack(
        padx=14, pady=(0, 10), anchor="w")
    ctk.CTkLabel(d, text="Para usar outra conta, abra em uma janela anônima ou copie o link para outro "
                         "navegador ou aparelho.", text_color=T.MUTED, justify="left", wraplength=510).pack(
        padx=24, anchor="w")
    row = ctk.CTkFrame(d, fg_color="transparent")
    row.pack(fill="x", padx=20, pady=6)
    ctk.CTkButton(row, text="Abrir em janela anônima", fg_color=T.CARD, hover_color=T.CARD_H,
                  command=lambda: _private(url)).pack(side="left", padx=4, expand=True, fill="x")
    ctk.CTkButton(row, text="Copiar link", fg_color=T.CARD, hover_color=T.CARD_H,
                  command=lambda: copy(url)).pack(side="left", padx=4, expand=True, fill="x")

    def cancel():
        on_cancel()
        app.progress("Pronto", 0)
        d.destroy()
    row = ctk.CTkFrame(d, fg_color="transparent")
    row.pack(fill="x", padx=20, pady=(10, 6))
    ctk.CTkButton(row, text="Abrir link", fg_color=T.ACCENT, command=lambda: webbrowser.open(url)).pack(
        side="left", padx=4)
    ctk.CTkButton(row, text="Agora não", fg_color="transparent", hover_color=T.CARD_H, command=cancel).pack(
        side="left", padx=4)
    ctk.CTkLabel(d, text="Esperando a Microsoft... a janela fecha sozinha. A senha é digitada só no site dela.",
                 text_color=T.MUTED, justify="left", wraplength=510).pack(padx=24, pady=(6, 0), anchor="w")
    d.protocol("WM_DELETE_WINDOW", cancel)
    return d


def _private(url):
    """Abre em janela anônima no primeiro navegador que tiver isso; senão, abre normal."""
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for names, flag, sub in (
            (("chrome", "google-chrome", "chromium"), "--incognito", r"Google\Chrome\Application\chrome.exe"),
            (("brave", "brave-browser"), "--incognito", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
            (("firefox",), "-private-window", r"Mozilla Firefox\firefox.exe"),
            (("msedge", "microsoft-edge"), "--inprivate", r"Microsoft\Edge\Application\msedge.exe")):
        exe = next((x for x in [shutil.which(n) for n in names] +
                    [os.path.join(r, sub) for r in roots if r] if x and os.path.isfile(x)), None)
        if exe:
            try:
                subprocess.Popen([exe, flag, url])
                return
            except OSError:
                continue
    webbrowser.open(url)


def _need_horizon(app):
    if messagebox.askyesno(
            "Falta um componente",
            "Para entrar com a conta Microsoft o launcher usa o login do Horizon (um launcher "
            "gratuito que tem login Microsoft próprio).\n\nAbrir a página para instalar o Horizon?\nDepois "
            "de instalar, clique de novo em Entrar com Microsoft."):
        webbrowser.open(horizon.INSTALL_PAGE)
