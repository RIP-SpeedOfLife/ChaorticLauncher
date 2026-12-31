"""Chaortic Launcher — launcher de Minecraft com instâncias separadas, as versões da sua
.minecraft, motores Java (Fabric/Forge/NeoForge) e Horizon, pacote de FPS, loja de mods e
otimizador do Windows. Tema: caos (vermelho) e celestial (dourado)."""
import os
import queue
import subprocess
import sys
import threading
import time
import webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import i18n
i18n.install()            # idioma (pt/en/es): traduz os textos na hora de mostrar

from core import (auth, boost, datapack, fabric, horizon, instances, launch, linuxopt, modmanager,
                  mojang, mrpack, util, winopt)
from ui.theme import *  # noqa: F401,F403  (cores, apply_theme, image)
from ui import theme
from ui import login as ms_login
from ui.frame import CustomFrame, dwm_colors
from ui.news import ConsoleWindow, NewsPage, NotesView
from ui.servers import ServersPage
from ui.modmanager import ModsPage
from ui.datapacking_editor import DatapackPage
from ui.worlds import WorldsPage
from ui.lab import LabPage
from ui.boost import BoostPage
from ui.modding import ModdingPage
from core import server, skins

ENGINES = {"fabric": "Java + Fabric (mods de FPS)", "vanilla": "Java Vanilla",
           "minecraft": "Minhas versões (.minecraft)",
           "horizon_java": "Java com conta Microsoft (via Horizon)",
           "horizon": "Horizon (Rust) — FPS máximo"}
LOADER_NAMES = {"fabric": "Fabric", "vanilla": "Vanilla", "forge": "Forge", "neoforge": "NeoForge",
                "quilt": "Quilt", "optifine": "OptiFine", "horizon": "Horizon"}
LOADER_ICONS = {"fabric": "🧵", "vanilla": "⛏", "horizon": "🦀", "forge": "🔨", "neoforge": "🦊",
                "quilt": "🧶", "optifine": "✨"}
MOD_LOADERS = ("fabric", "forge", "neoforge", "quilt")

def _icon_name():
    """Ícone principal = creeper; alternativo = a arte (Configurações)."""
    try:
        return "icon_alt" if auth.settings().get("icon_alt") else "icon"
    except Exception:
        return "icon"


def _with_icon(win):
    """O customtkinter troca o ícone ~200 ms depois de abrir a janela; reaplica o nosso."""
    ico = util.resource("assets", _icon_name() + ".ico")
    png = util.resource("assets", _icon_name() + ".png")
    if util.os_name() == "windows" and os.path.isfile(ico):
        win.after(260, lambda: win.winfo_exists() and win.iconbitmap(ico))
    elif os.path.isfile(png):
        try:
            from PIL import ImageTk, Image
            img = ImageTk.PhotoImage(Image.open(png))
            win.after(260, lambda: win.winfo_exists() and win.iconphoto(False, img))
            win._icon_ref = img
        except Exception:
            pass


_TOP = ctk.CTkToplevel.__init__


def _top_init(self, *a, **k):
    _TOP(self, *a, **k)
    _with_icon(self)
    self.after(60, lambda: self.winfo_exists() and dwm_colors(self))


ctk.CTkToplevel.__init__ = _top_init





def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if util.os_name() == "windows":
        os.startfile(path)  # noqa
    elif util.os_name() == "osx":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def fmt_time(sec):
    h, m = divmod(int(sec) // 60, 60)
    return f"{h}h {m}min" if h else f"{m}min"


class Pages(dict):
    """Telas do launcher, montadas só na primeira vez que alguém abre (o launcher abre mais
    rápido). `nome in pages` diz se já foi montada; pages[nome] monta se precisar."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.classes = {c.__name__: c for c in (
            HomePage, MinecraftPage, ModsPage, WorldsPage, ServersPage, DatapackPage, ModdingPage,
            LabPage, NewsPage, AjustesPage, AccountsPage, HelpPage)}

    def __missing__(self, key):
        parent = "MinecraftPage" if key == "PlayView" else App.NESTED.get(key, (key,))[0]
        if parent in self or parent not in self.classes:
            raise KeyError(key)
        self[parent] = self.classes[parent](self.app.content, self.app)   # registra as abas dela
        theme.park(self[parent])
        return self[key]


class App(ctk.CTk):
    # páginas que vivem dentro de outras (aba) -> (página principal, aba)
    NESTED = {"InstancesPage": ("MinecraftPage", "Instâncias"),
              "BoostPage": ("AjustesPage", "Otimizar Minecraft"),
              "OptimizePage": ("AjustesPage", "Otimizar PC"),
              "SettingsPage": ("AjustesPage", "Configurações")}

    def __init__(self):
        # antes de o Tk nascer: senão, com zoom do Windows, ele acha que a tela é menor do que é
        # (1920x1080 em 150% virava 1280x720) e a janela abria pequena, com botões cortados
        ctk.ScalingTracker.activate_high_dpi_awareness()
        super().__init__(fg_color=BG)
        self.title(util.APP_TITLE)
        # cabe na tela (com escala de 125%/150% a janela fica bem maior em pixels)
        self._fit_screen()
        scale = ctk.ScalingTracker.get_window_scaling(self)
        sw, sh = self.winfo_screenwidth() / scale, self.winfo_screenheight() / scale
        w, h = int(min(1240, sw * 0.94)), int(min(780, sh * 0.86))
        self.geometry(f"{w}x{h}+{int((sw - w) / 2)}+{int(max(0, (sh - h) / 2 - 20))}")
        # sempre dá para encolher um pouco, mesmo em tela pequena ou com zoom do Windows
        CustomFrame.min_size = (min(960, int(w * 0.85)), min(560, int(h * 0.85)))
        self.minsize(*CustomFrame.min_size)
        _with_icon(self)
        self.report_callback_exception = util.log_error     # erro num botão: dados/erro.txt
        self._q = queue.Queue()
        self.busy = False
        self.closing = False
        self.restart_after_close = False
        self.starting = set()  # servidores sendo ligados (o processo ainda pode não existir)
        self.running = {}     # nome da instância -> processo
        self.game_logs = {}   # nome da instância -> linhas do log (console)
        self.servers = {}     # nome do servidor -> server.Running
        self.relaunch = set()  # instâncias para reabrir assim que o jogo fechar
        self.bridges = []      # pontes LAN para servidores de amigos
        self.game_closed_listeners = []
        icon = None
        try:
            from PIL import Image, ImageTk
            icon = ImageTk.PhotoImage(Image.open(util.resource("assets", "creeper.png")).resize(
                (20, 20)))
        except Exception:
            pass
        self.frame = CustomFrame(self, util.APP_TITLE, icon)
        self.root = self.frame.body
        self.root.grid_columnconfigure(1, weight=1)
        self.root.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.content = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)
        self._build_statusbar()

        self.pages = Pages(self)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show("HomePage")
        self.after(80, self._pump)
        self.after(1500, self._ask_folders)
        # packs vinculados a mundos: o editor sincroniza em segundo plano, então vai primeiro
        self._todo = sorted(self.pages.classes, key=lambda k: k != "DatapackPage" or
                            not datapack.links())
        self._pointer = None
        self.after(1200, self._prebuild)

        self.bg(boost.power_back)             # o launcher fechou com o jogo aberto

    def _prebuild(self):
        """Monta as outras telas uma por uma enquanto ninguém mexe: ao clicar, já estão prontas."""
        at = self.winfo_pointerxy()
        if at == self._pointer and not self.busy:
            while self._todo and self._todo[0] in self.pages:
                self._todo.pop(0)
            if self._todo:
                try:
                    self.pages[self._todo.pop(0)]
                except Exception:
                    util.log_error()
        self._pointer = at
        if self._todo and not self.closing:
            self.after(350, self._prebuild)

    def _fit_screen(self):
        """Tela pequena com zoom do Windows (ex.: 1280x720 em 150%): sem isto os botões do menu e
        das páginas ficavam fora da janela. Diminui a interface só o quanto precisa."""
        scale = ctk.ScalingTracker.get_window_scaling(self)
        f = min(1, self.winfo_screenwidth() / scale / 1240, self.winfo_screenheight() / scale / 720)
        f = max(f, 1 / scale, 0.6) if scale > 1 else 1
        if f < 0.98:
            ctk.set_widget_scaling(f)
            ctk.set_window_scaling(f)
            self._set_scaled_min_max()        # o customtkinter só soltaria o tamanho 1 s depois

    # ------------------------------------------------------------ infraestrutura
    def ui(self, fn, *a):
        """Agenda uma função para rodar na thread da interface."""
        self._q.put((fn, a))

    def _pump(self):
        try:
            while True:
                fn, a = self._q.get_nowait()
                try:
                    fn(*a)
                except Exception:
                    util.log_error()
        except queue.Empty:
            pass
        self.after(80, self._pump)

    def progress(self, text, frac=None):
        def upd():
            self.status.configure(text=text)
            if frac is None:
                if self.bar.cget("mode") != "indeterminate":
                    self.bar.configure(mode="indeterminate")
                    self.bar.start()
            else:
                if self.bar.cget("mode") != "determinate":
                    self.bar.stop()
                    self.bar.configure(mode="determinate")
                self.bar.set(frac)
        self.ui(upd)

    def task(self, fn, done=None, error_title="Erro"):
        """Roda fn() em segundo plano; done(resultado) volta na interface. Só uma por vez:
        devolve False se já houver outra."""
        if self.closing or self.warn_busy():
            return False
        self.busy = True

        def worker():
            try:
                r = fn()
                self.ui(self._finish, True, r, done, None, error_title)
            except Exception as e:
                util.log_error()
                self.ui(self._finish, False, None, done, e, error_title)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def warn_busy(self):
        """True (e avisa) se já houver uma tarefa: chamar antes de fechar uma janela que vai
        começar outra, para não perder o que foi preenchido."""
        if self.busy:
            messagebox.showinfo("Aguarde", "Já tem uma tarefa em andamento.")
        return self.busy

    def bg(self, fn, done=None, failed=None):
        """Tarefa leve em segundo plano, sem travar as outras. Erros vão para dados/erro.txt e
        para failed(erro), se houver."""
        def worker():
            try:
                r = fn()
                if done:
                    self.ui(done, r)
            except Exception as e:
                util.log_error()
                if failed:
                    self.ui(failed, e)
        threading.Thread(target=worker, daemon=True).start()

    def _finish(self, ok, r, done, err, title):
        self.busy = False
        self.bar.stop()
        self.bar.configure(mode="determinate")
        self.bar.set(0)
        if ok:
            self.status.configure(text="Pronto")
            if done:
                done(r)
        elif not self.closing:
            self.status.configure(text="Erro — veja a mensagem")
            messagebox.showerror(title, friendly_error(err))

    # ------------------------------------------------------------ layout
    def _build_sidebar(self):
        sb = ctk.CTkFrame(self.root, width=236, fg_color=PANEL, corner_radius=0)
        sb.grid(row=0, column=0, rowspan=2, sticky="nsw")
        sb.grid_propagate(False)
        sb.pack_propagate(False)
        # conta no topo (clique para trocar / vincular Microsoft)
        self.acc_card = ctk.CTkFrame(sb, fg_color=CARD, corner_radius=12, cursor="hand2")
        self.acc_card.pack(fill="x", padx=10, pady=(12, 8))
        self.acc_img = ctk.CTkLabel(self.acc_card, text="", width=44)
        self.acc_img.grid(row=0, column=0, rowspan=2, padx=(10, 8), pady=10)
        self.acc_name = ctk.CTkLabel(self.acc_card, text="", font=("Segoe UI", 14, "bold"),
                                     anchor="w", text_color=CREAM)
        self.acc_name.grid(row=0, column=1, sticky="sw")
        self.acc_label = ctk.CTkLabel(self.acc_card, text="", font=("Segoe UI", 11),
                                      anchor="w", text_color=MUTED)
        self.acc_label.grid(row=1, column=1, sticky="nw")
        for w in (self.acc_card, self.acc_img, self.acc_name, self.acc_label):
            w.bind("<Button-1>", lambda e: self.show("AccountsPage"))
        ctk.CTkFrame(sb, height=2, fg_color=CARD).pack(fill="x", padx=12, pady=(0, 6))
        self.nav = {}
        creeper = image("creeper.png", (22, 22))
        top_items = [("HomePage", "🏠", "Início", None),
                     ("MinecraftPage", "", "Minecraft: Java", creeper),
                     ("ModsPage", "🧩", "Mods e Packs", None),
                     ("WorldsPage", "🌍", "Mundos", None),
                     ("ServersPage", "🖧", "Servidores", None),
                     ("DatapackPage", "📜", "Datapacking Editor", None),
                     ("ModdingPage", "🛠", "Oficina de mods", None),
                     ("LabPage", "🔬", "Laboratório", None)]
        bottom_items = [("NewsPage", "📰", "Novidades", None),
                        ("AjustesPage", "⚙", "Ajustes e otimização", None),
                        ("HelpPage", "❓", "Ajuda", None)]
        for key, emoji, label, img in top_items:
            self._nav_button(sb, key, emoji, label, img).pack(fill="x", padx=10, pady=1)
        foot = ctk.CTkFrame(sb, fg_color="transparent")
        foot.pack(side="bottom", fill="x", pady=(2, 8))
        ctk.CTkLabel(foot, text=f"v{util.APP_VERSION}", text_color="#7a5a52",
                     font=("Segoe UI", 10)).pack(side="left", expand=True)
        from ui.extras import add_trigger
        add_trigger(foot, self).place(relx=1.0, rely=0.5, x=-10, anchor="e")   # 🎮 segredo
        for key, emoji, label, img in reversed(bottom_items):
            self._nav_button(sb, key, emoji, label, img).pack(side="bottom", fill="x", padx=10,
                                                              pady=2)
        ctk.CTkFrame(sb, height=2, fg_color=CARD).pack(side="bottom", fill="x", padx=12, pady=6)
        logo = image("logo_small.png", (138, 92))
        if logo:
            pic = ctk.CTkLabel(sb, text="", image=logo)

            def fit(_e=None):                 # em janela baixa o logo sai em vez de ficar cortado
                k = ctk.ScalingTracker.get_widget_scaling(sb)
                room = sb.winfo_height() - sum(w.winfo_reqheight() + 4 for w in sb.winfo_children()
                                               if w is not pic and w.winfo_manager() == "pack")
                if room < 120 * k:
                    pic.pack_forget()
                elif not pic.winfo_manager():
                    pic.pack(side="bottom", pady=(4, 0))
            sb.bind("<Configure>", fit, add="+")
        self.refresh_account_label()

    def _nav_button(self, parent, key, emoji, label, img):
        b = ctk.CTkButton(parent, text=(f"{emoji}  " if emoji else "  ") + label, anchor="w",
                          height=36, corner_radius=10, image=img, compound="left",
                          fg_color="transparent", hover_color=CARD, text_color=CREAM,
                          font=("Segoe UI", 14), command=lambda k=key: self.show(k))
        self.nav[key] = b
        return b

    def _build_statusbar(self):
        bar = ctk.CTkFrame(self.root, height=34, fg_color=PANEL, corner_radius=0)
        bar.grid(row=1, column=1, sticky="ew")
        bar.grid_columnconfigure(1, weight=1)
        self.status = ctk.CTkLabel(bar, text="Pronto", text_color=MUTED, anchor="w", width=360)
        self.status.grid(row=0, column=0, padx=14, pady=8, sticky="w")
        self.bar = ctk.CTkProgressBar(bar, progress_color=GOLD, height=8)
        self.bar.grid(row=0, column=1, padx=14, sticky="ew")
        self.bar.set(0)

    def show(self, key):
        tab = None
        if key in self.NESTED:
            key, tab = self.NESTED[key]
        for k, b in self.nav.items():
            sel = k == key
            b.configure(fg_color=CARD if sel else "transparent",
                        text_color=GOLD if sel else CREAM)
        page = self.pages[key]
        theme.only({k: p for k, p in self.pages.items() if k in self.pages.classes}, key)
        if tab and hasattr(page, "select"):
            page.select(tab)
        elif hasattr(page, "on_show"):
            page.on_show()

    def refresh_account_label(self):
        a = auth.selected()
        default = image("avatar.png", (44, 44))
        if not a:
            self.acc_name.configure(text="Sem conta")
            self.acc_label.configure(text="clique para entrar")
            self.acc_img.configure(image=default)
            return
        self.acc_name.configure(text=a["name"])
        if auth.is_premium(a):
            self.acc_label.configure(text="Conta Microsoft ✔")
            self.acc_img.configure(image=default)

            def done(path):
                img = theme.image_file(path, (44, 44)) if path else None
                if img and self.winfo_exists():
                    self.acc_img.configure(image=img)
            self.bg(lambda: skins.head(a["uuid"]), done)
        else:
            self.acc_label.configure(text="Offline • vincular Microsoft")
            self.acc_img.configure(image=default)
        if "MinecraftPage" in getattr(self, "pages", {}):
            self.pages["MinecraftPage"].playbar.refresh()

    def instances_changed(self):
        for k in ("InstancesPage", "HomePage"):
            if k in self.pages:
                self.pages[k].refresh() if k == "InstancesPage" else self.pages[k].on_show()
        if "MinecraftPage" in self.pages:
            self.pages["MinecraftPage"].playbar.refresh()

    # ------------------------------------------------------------ janela
    def minimize(self):
        self.frame.minimize()

    def destroy(self):
        from core import network
        for b in self.bridges:
            b.stop()
        network.PLAYIT.stop()
        try:
            if "DatapackPage" in self.pages:
                self.pages["DatapackPage"].stop()
        except Exception:
            pass
        super().destroy()

    def on_close(self):
        if self.closing:
            return
        if not self._can_close():
            self.restart_after_close = False
            return
        work = self.pages.get("ModdingPage")
        if work and not work.close():             # mod aberto na oficina que não deu para gravar
            self.restart_after_close = False
            return
        self.closing = True
        if not self.starting and not any(r.alive() or not r.finished.is_set()
                                         for r in self.servers.values()):
            self.destroy()
            return
        self.progress("Parando os servidores (salvando os mundos)...", None)

        def stop_all():
            limit = time.time() + 20      # um que ainda estava ligando desiste ou aparece aqui
            while self.starting and time.time() < limit:
                time.sleep(0.1)
            self.ui(self._close_end, [n for n, r in list(self.servers.items()) if not r.stop()])
        threading.Thread(target=stop_all, daemon=True).start()

    def _can_close(self):
        """Pergunta o que for preciso antes de fechar. False = o usuário quer continuar."""
        dpe = self.pages.get("DatapackPage")
        if dpe and not dpe._confirm_leave():      # arquivos do editor sem salvar
            return False
        alive = [n for n, r in self.servers.items() if r.alive()]
        names = "\n  ".join(alive)
        if alive and not messagebox.askyesno(
                "Servidores ligados", f"Estes servidores estão ligados:\n  {names}\n\n"
                                      "Parar (salvando os mundos) e sair?"):
            return False
        games = [n for n, p in self.running.items() if p.poll() is None]
        names = "\n  ".join(games)
        if games and not messagebox.askyesno(
                "Jogo aberto", f"O jogo ainda está aberto:\n  {names}\n\nEle continua rodando, mas "
                               "o tempo jogado e o log desta partida se perdem.\nFechar o launcher "
                               "mesmo assim?"):
            return False
        return not self.busy or messagebox.askyesno(
            "Tarefa em andamento", "O launcher ainda está trabalhando (download, instalação ou "
                                   "cópia). Se fechar agora, isso fica pela metade.\n\nFechar "
                                   "mesmo assim?")

    def _close_end(self, stuck):
        if not stuck:
            self.destroy()
            return
        if not self._ask_kill(stuck):
            self.closing = self.restart_after_close = False
            self.progress("Pronto", 0)
            return

        def kill_all():
            for n in stuck:
                self.servers[n].kill()
            self.ui(self.destroy)
        threading.Thread(target=kill_all, daemon=True).start()

    def _ask_kill(self, names):
        names = "\n  ".join(names)
        return messagebox.askyesno(
            "Servidor não respondeu", f"Estes servidores não pararam:\n  {names}\n\nForçar o "
                                      "fechamento? O que eles ainda não salvaram se perde.")

    # ------------------------------------------------------------ servidores
    def start_server(self, cfg):
        name = cfg["name"]
        if name in self.starting or name in self.servers and self.servers[name].alive():
            return

        def progress(text, frac=None):
            if self.closing:              # server.start avisa logo antes de abrir o processo
                raise RuntimeError("O launcher está fechando.")
            self.progress(text, frac)

        def work():
            try:
                run = server.start(cfg, progress)
                self.servers[name] = run          # já conta como ligado para quem for fechar
                return run
            finally:
                self.starting.discard(name)

        def started(run):
            def watch(line):
                if line is None or ("Done (" in line and "For help" in line):
                    self.ui(self.pages["ServersPage"].server_state_changed, name)
            run.listeners.append(watch)
            self.status.configure(text=f"Servidor {name} iniciando...")
            self.pages["ServersPage"].server_state_changed(name)
        self.starting.add(name)
        if not self.task(work, started, "Não foi possível ligar o servidor"):
            self.starting.discard(name)

    def stop_server(self, name):
        r = self.servers.get(name)
        if not r:
            return
        self.status.configure(text=f"Parando {name} (salvando o mundo)...")

        def done(stopped):
            if stopped is False and not self.closing:
                if self._ask_kill([name]):
                    self.bg(r.kill, done)
                return
            self.status.configure(text=f"Servidor {name} parado")
            self.pages["ServersPage"].server_state_changed(name)
        self.bg(r.stop, done)

    # ------------------------------------------------------------ jogar
    def _play_checked(self, cfg):
        """Antes de abrir o jogo: os mods ligados funcionam juntos? Com problema, pergunta."""
        name = cfg["name"]
        folder = os.path.join(instances.game_dir(name), "mods")

        def check():
            if not os.path.isdir(folder):
                return []
            return modmanager.problems(modmanager.list_mods(folder), cfg["mc_version"])

        def done(probs):
            if not probs:
                self.play(cfg, checked=True)
                return
            text = "\n".join("• " + i18n.tr(p["text"]) for p in probs[:6])
            if len(probs) > 6:
                text += "\n" + i18n.tr(f"… e mais {len(probs) - 6}")
            r = messagebox.askyesnocancel(
                "Conferir os mods", i18n.tr("O jogo pode não abrir com estes problemas:") +
                f"\n\n{text}\n\n" +
                i18n.tr("Sim = ver e arrumar\nNão = jogar assim mesmo"))
            if r:
                self.show("ModsPage")
                pg = self.pages["ModsPage"]
                pg.select_instance(name)
                pg.view("prob")
            elif r is False:
                self.play(cfg, checked=True)
        self.status.configure(text="Conferindo os mods…")
        self.task(check, done, "Não foi possível conferir os mods")

    def _ask_folders(self):
        """Instâncias do TLauncher importadas com a pasta errada: pergunta uma vez se troca."""
        items = instances.wrong_folder()
        if not items or self.closing:
            return
        names = "\n".join("• " + n for n, _ in items[:10]) + ("\n…" if len(items) > 10 else "")
        yes = messagebox.askyesno(
            "Pasta das instâncias",
            i18n.tr("Estas instâncias têm mods e mundos próprios, mas estão abrindo na .minecraft geral:") +
            f"\n\n{names}\n\n" +
            i18n.tr("Usar a pasta própria de cada uma? Nenhum arquivo é movido ou apagado."))
        instances.use_version_folders(items, yes)
        self.instances_changed()

    def _no_auth(self, name, why):
        """A conta não autenticou: pergunta se joga offline (ou pelo Horizon, quando é ele que
        não entrega mais a conta)."""
        head = i18n.tr("Não foi possível autenticar.") + "\n" + i18n.tr(friendly_error(why)) + "\n\n"
        only = i18n.tr("Offline só serve para um jogador, LAN e servidores que aceitam contas offline.")
        if not isinstance(why, horizon.NoSession):
            if messagebox.askyesno("Conta Microsoft", head + i18n.tr("Deseja entrar offline mesmo assim?") +
                                   "\n\n" + only):
                self.play(instances.get(name) or {"name": name}, checked=True, offline=True)
            return
        kind = instances.folder_kind(name)
        cfg = instances.get(name) or {}
        if cfg.get("horizon_link"):
            self._play_linked(name)
            return
        twin = instances.horizon_twin(name)
        if kind == "shared" and twin:
            self.play(twin)
            return
        yes = {"own": "Sim = abrir esta instância pelo Horizon, com a sua conta",
               "version": "Sim = mover os mundos, mods e configurações desta instância da pasta do TLauncher "
                          "para a do Chaortic e abrir com a sua conta (no TLauncher eles deixam de aparecer)",
               "shared": "Sim = fazer uma cópia desta instância que abre pelo Horizon, com a sua conta (a "
                         "original não muda)"}[kind]
        extra = i18n.tr("Os mundos e mods novos da cópia (Microsoft) vêm junto. A cópia continua na "
                        "lista.") + "\n\n" if twin else ""
        r = messagebox.askyesnocancel("Conta Microsoft", head + i18n.tr(yes) + "\n" +
                                      i18n.tr("Não = entrar offline mesmo assim") + "\n\n" + extra + only)
        if r is None:
            return
        if not r:
            self.play(instances.get(name) or {"name": name}, checked=True, offline=True)
            return
        if kind != "shared":
            self._play_linked(name)
            return
        worlds = messagebox.askyesno("Copiar a instância", "Copiar os mundos também?")

        def work():
            self.progress("Copiando a instância...", None)
            return instances.through_horizon(name, worlds=worlds)

        def done(new):
            self.instances_changed()
            self.play(new)
        self.task(work, done, "Não foi possível copiar")

    def _play_linked(self, name):
        """A própria instância, aberta pelo Horizon."""
        def work():
            self.progress("Preparando a instância...", None)
            instances.bring_home(name)
            instances.take_twin(name)
            return instances.link_horizon(name)

        def done(hname):
            self.instances_changed()
            self.play(instances.get(name) or {"name": name}, checked=True, through=hname)
        self.task(work, done, "Não foi possível preparar a instância")

    def play(self, cfg, checked=False, offline=False, through=None):
        name = cfg["name"]
        if name in self.running and self.running[name].poll() is None:
            messagebox.showinfo("Já aberto", f"'{name}' já está rodando.")
            return
        cfg = instances.get(name)         # a tela pode ter uma cópia velha
        if cfg is None:
            messagebox.showwarning("Instância", f"'{name}' não existe mais.")
            self.instances_changed()
            return
        st = auth.settings()

        def on_exit(code, info):
            self.ui(self._game_closed, name, code, info)

        if cfg["loader"] == "horizon":
            fn = lambda: horizon.play(name, self.progress, on_exit)
        elif through:
            def fn():
                horizon.set_java_options(through, cfg.get("ram_mb"), cfg.get("jvm_extra") or "")
                proc = horizon.play(through, self.progress, on_exit, java=True)
                instances.update(name, last_played=time.time())
                return proc
        elif cfg.get("engine") == "horizon":
            hname = cfg.get("horizon_instance", name)
            fn = lambda: horizon.play(hname, self.progress, on_exit, java=True)
        else:
            if auth.selected() is None:
                messagebox.showwarning("Conta", "Entre com a conta Microsoft ou adicione um nick "
                                                "offline antes de jogar.")
                self.show("AccountsPage")
                return
            if not checked and cfg["loader"] in ("fabric", "quilt", "forge", "neoforge"):
                self._play_checked(cfg)
                return
            self.game_logs[name] = []
            logs = self.game_logs[name]

            def on_output(line):
                logs.append(line)
                if len(logs) > 20000:
                    del logs[:5000]

            def fn():
                try:
                    return launch.launch(cfg, self.progress, on_exit, on_output, offline)
                except (horizon.NoSession, auth.AuthFailed) as e:
                    return e

        def started(proc):
            if isinstance(proc, Exception):
                self._no_auth(name, proc)
                return
            if proc.poll() is None:       # se já fechou, _game_closed cuida do resto
                self.running[name] = proc
            self.status.configure(text=f"{name} em execução")
            if st.get("close_on_launch", True):
                self.minimize()
            self.instances_changed()

        self.task(fn, started, "Não foi possível iniciar")

    def _game_closed(self, name, code, info):
        self.running.pop(name, None)
        for cb in list(getattr(self, "game_closed_listeners", [])):
            try:
                cb(name, code)
            except Exception:
                util.log_error()
        if name in self.relaunch:      # "reabrir quando eu fechar" (gerenciador de mods)
            self.relaunch.discard(name)
            cfg = instances.get(name)
            if cfg:
                self.after(800, lambda: self.play(cfg))
                return
        if self.frame.is_minimized():
            self.frame.restore()
        self.instances_changed()
        if code not in (0, None):
            if messagebox.askyesno("O jogo fechou com erro",
                                   f"O Minecraft fechou com código {code}.\nAbrir o log?"):
                if isinstance(info, str) and os.path.isfile(info):
                    os.startfile(info) if util.os_name() == "windows" else open_folder(
                        os.path.dirname(info))
                else:
                    messagebox.showinfo("Log", str(info)[-1500:])


def friendly_error(e):
    s = str(e)
    if "CERTIFICATE_VERIFY_FAILED" in s:
        return ("Este computador não conseguiu confirmar que o site é verdadeiro. Confira a data e a "
                "hora do Windows; um antivírus ou a rede também podem causar isto.") + "\n\n" + s
    if isinstance(e, (util.urllib.error.URLError,)) or "urlopen" in s or "getaddrinfo" in s:
        return "Sem conexão com a internet (ou o servidor não respondeu).\n\n" + s
    if isinstance(e, (TypeError, AttributeError, KeyError, IndexError)) and e.__traceback__:
        tb = e.__traceback__                    # defeito do launcher: diz onde foi
        while tb.tb_next:
            tb = tb.tb_next
        where = os.path.basename(tb.tb_frame.f_code.co_filename)
        return f"{e.__class__.__name__}: {s}\n({where}:{tb.tb_lineno}, v{util.APP_VERSION})"
    return s or e.__class__.__name__


# ====================================================================== Instâncias
class InstancesPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 8))
        ctk.CTkLabel(top, text="Suas instâncias", font=("Segoe UI", 24, "bold")).pack(side="left")
        ctk.CTkButton(top, text="＋ Nova instância", fg_color=ACCENT, hover_color=ACCENT_H,
                      height=38, font=("Segoe UI", 14, "bold"),
                      command=lambda: NewInstanceDialog(self.app, self)).pack(side="right")
        ctk.CTkButton(top, text="⬇ Importar do Minecraft", height=38, fg_color=CARD,
                      hover_color=PANEL, command=lambda: ImportMinecraftDialog(self.app, self)
                      ).pack(side="right", padx=8)
        ctk.CTkButton(top, text="📦 Importar modpack", height=38, fg_color=CARD,
                      hover_color=PANEL, command=self.import_modpack).pack(side="right",
                                                                           padx=(8, 0))
        ctk.CTkButton(top, text="📁", width=42, height=38, fg_color=CARD, hover_color=PANEL,
                      command=lambda: open_folder(util.INSTANCES)).pack(side="right")
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 12))
        self.list.grid_columnconfigure(0, weight=1)
        self.refresh()

    def on_show(self):
        self.refresh()

    def import_modpack(self):
        path = filedialog.askopenfilename(
            title="Escolha o modpack (.mrpack)", filetypes=[("Modpack do Modrinth", "*.mrpack")])
        if not path:
            return
        try:
            info = mrpack.read_info(path)
        except (mrpack.PackError, OSError) as e:
            messagebox.showerror("Importar modpack", str(e))
            return
        if not messagebox.askyesno(
                "Importar modpack", f"{info['name']} {info['version']}\n"
                f"Minecraft {info['mc_version']} · {info['loader']} · {len(info['files'])} mods"
                "\n\nCriar uma instância nova com este modpack?"):
            return

        def done(cfg):
            self.app.instances_changed()
            messagebox.showinfo("Importar modpack", f"Pronto! A instância '{cfg['name']}' foi "
                                                    "criada.")
        self.app.task(lambda: mrpack.install(path, self.app.progress), done,
                      "Não foi possível importar o modpack")

    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()
        items = instances.list_instances()
        if not items:
            box = ctk.CTkFrame(self.list, fg_color=CARD, corner_radius=14)
            box.grid(row=0, column=0, sticky="ew", padx=8, pady=8)
            ctk.CTkLabel(box, text="Nenhuma instância ainda", font=("Segoe UI", 18, "bold")).pack(
                pady=(28, 4))
            ctk.CTkLabel(box, text="Crie uma: cada instância tem os próprios mundos, mods e "
                                   "configurações, numa pasta separada.",
                         text_color=MUTED).pack(pady=(0, 14))
            ctk.CTkButton(box, text="Criar minha primeira instância", fg_color=ACCENT,
                          hover_color=ACCENT_H, height=40,
                          command=lambda: NewInstanceDialog(self.app, self)).pack(pady=(0, 8))
            ctk.CTkButton(box, text="⬇ Usar as versões e mundos do meu Minecraft", fg_color=CARD,
                          height=40, command=lambda: ImportMinecraftDialog(self.app, self)).pack(
                pady=(0, 28))
            return
        for i, cfg in enumerate(items):
            self._card(cfg, i)

    def _card(self, cfg, row):
        c = ctk.CTkFrame(self.list, fg_color=CARD, corner_radius=14)
        c.grid(row=row, column=0, sticky="ew", padx=8, pady=6)
        c.grid_columnconfigure(1, weight=1)
        eng = cfg.get("loader", "vanilla")
        icon = LOADER_ICONS.get(eng, "⛏")
        ctk.CTkLabel(c, text=icon, font=("Segoe UI Emoji", 30), width=60).grid(
            row=0, column=0, rowspan=2, padx=(14, 4), pady=14)
        ctk.CTkLabel(c, text=cfg["name"], font=("Segoe UI", 17, "bold"), anchor="w").grid(
            row=0, column=1, sticky="sw", pady=(14, 0))
        worlds = len(instances.list_worlds(cfg["name"]))
        mods = len([m for m in instances.list_mods(cfg["name"]) if m["enabled"]]) if eng != "horizon" else 0
        if eng == "horizon":
            parts = ["Motor Horizon (Rust)", "FPS máximo"]
        else:
            parts = [cfg.get("version_id") if cfg.get("source") == "minecraft" and cfg.get(
                "version_id") else cfg["mc_version"], LOADER_NAMES.get(eng, eng)]
            if cfg.get("engine") == "horizon":
                parts.append("conta Microsoft (Horizon)")
            elif instances.uses_shared_dir(cfg):
                parts.append("pasta .minecraft" if os.path.normcase(cfg["game_dir"]) ==
                             os.path.normcase(util.minecraft_dir()) else "pasta externa")
        if eng != "horizon":
            parts += [f"{mods} mods", f"{worlds} mundos", f"{cfg.get('ram_mb', 0) // 1024} GB RAM"]
        if cfg.get("play_seconds"):
            parts.append(f"jogado {fmt_time(cfg['play_seconds'])}")
        ctk.CTkLabel(c, text="  •  ".join(parts), text_color=MUTED, anchor="w").grid(
            row=1, column=1, sticky="nw", pady=(0, 14))
        running = cfg["name"] in self.app.running
        ctk.CTkButton(c, text="⚙", width=42, height=42, fg_color=PANEL, hover_color=BG,
                      font=("Segoe UI", 18), command=lambda: EditInstanceDialog(self.app, self, cfg)
                      ).grid(row=0, column=2, rowspan=2, padx=4)
        ctk.CTkButton(c, text="📁", width=42, height=42, fg_color=PANEL, hover_color=BG,
                      font=("Segoe UI", 16),
                      command=lambda: open_folder(instances.game_dir(cfg["name"]))
                      ).grid(row=0, column=3, rowspan=2, padx=4)
        ctk.CTkButton(c, text="RODANDO" if running else "▶  JOGAR", width=130, height=42,
                      fg_color=MUTED if running else GREEN, hover_color=GREEN_H,
                      text_color=GOLD_TXT, text_color_disabled="#5a4a44",
                      font=("Segoe UI", 15, "bold"), state="disabled" if running else "normal",
                      command=lambda: self.app.play(cfg)).grid(row=0, column=4, rowspan=2,
                                                               padx=(4, 16))


class NewInstanceDialog(ctk.CTkToplevel):
    def __init__(self, app, page):
        super().__init__(app, fg_color=BG)
        self.app, self.page = app, page
        self.title("Nova instância")
        self.geometry("520x600")
        self.transient(app)
        self.after(150, self.grab_set)
        self.after(200, self.lift)
        pad = {"padx": 24, "pady": (10, 2), "anchor": "w"}
        ctk.CTkLabel(self, text="Nova instância", font=("Segoe UI", 22, "bold")).pack(
            padx=24, pady=(20, 6), anchor="w")

        ctk.CTkLabel(self, text="Motor", text_color=MUTED).pack(**pad)
        self.engine = ctk.CTkOptionMenu(self, values=list(ENGINES.values()), height=36,
                                        font=("Segoe UI", 14, "bold"),
                                        dropdown_font=("Segoe UI", 13),
                                        command=self._engine_changed)
        self.engine.set(ENGINES["fabric"])
        self.engine.pack(fill="x", padx=24)
        self.engine_info = ctk.CTkLabel(self, text="", text_color=MUTED, wraplength=470,
                                        justify="left")
        self.engine_info.pack(padx=24, pady=(4, 0), anchor="w")

        ctk.CTkLabel(self, text="Nome", text_color=MUTED).pack(**pad)
        self.name = ctk.CTkEntry(self, placeholder_text="Ex.: Sobrevivência 1.21", height=36)
        self.name.pack(fill="x", padx=24)

        self.ver_label = ctk.CTkLabel(self, text="Versão do Minecraft", text_color=MUTED)
        self.ver_label.pack(**pad)
        self.version = ctk.CTkComboBox(self, values=["carregando..."], height=36)
        self.version.pack(fill="x", padx=24)
        vrow = ctk.CTkFrame(self, fg_color="transparent")
        vrow.pack(fill="x", padx=24, pady=(6, 0))
        self.snap = ctk.CTkCheckBox(vrow, text="Mostrar snapshots", command=self._load_versions)
        self.snap.pack(side="left")
        self.old = ctk.CTkCheckBox(vrow, text="Antigas e perdidas (alpha, classic, indev…)",
                                   command=self._load_versions)
        self.old.pack(side="left", padx=14)
        self.shared = ctk.CTkCheckBox(self, text="Jogar na pasta .minecraft (mesmos mundos e mods "
                                                 "do oficial)")
        self.shared.pack(padx=24, pady=(8, 0), anchor="w")

        self.opts = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        self.opts.pack(fill="x", padx=24, pady=14)
        self.fps = ctk.CTkCheckBox(self.opts, text="Instalar Pacote FPS (Sodium, Lithium, C2ME...)")
        self.fps.select()
        self.fps.pack(anchor="w", padx=14, pady=(12, 4))
        self.dh = ctk.CTkCheckBox(self.opts, text="Distant Horizons (ver muito longe — usa mais RAM)")
        self.dh.pack(anchor="w", padx=14, pady=4)
        self.iris = ctk.CTkCheckBox(self.opts, text="Iris Shaders (suporte a shaders)")
        self.iris.pack(anchor="w", padx=14, pady=4)
        self.opt = ctk.CTkCheckBox(self.opts, text="Gráficos leves no primeiro início (options.txt)")
        self.opt.select()
        self.opt.pack(anchor="w", padx=14, pady=(4, 12))

        ctk.CTkButton(self, text="Criar instância", fg_color=ACCENT, hover_color=ACCENT_H,
                      height=42, font=("Segoe UI", 15, "bold"), command=self.create).pack(
            fill="x", padx=24, pady=(4, 20), side="bottom")
        self._engine_changed(self.engine.get())
        self._load_versions()

    def _engine_key(self):
        return next(k for k, v in ENGINES.items() if v == self.engine.get())

    def _engine_changed(self, _):
        k = self._engine_key()
        info = {
            "fabric": "Recomendado. Minecraft Java original + Fabric + mods de otimização. "
                      "Funciona com quase todos os mods e servidores.",
            "vanilla": "Minecraft puro, sem mods. Qualquer versão: releases, snapshots, beta e "
                       "alpha.",
            "horizon_java": "Minecraft Java + Fabric aberto pelo Horizon, com a sua conta Microsoft "
                            "original (a mesma do launcher oficial: entre uma vez no Horizon). "
                            "Marque abaixo para copiar os mods e configs da sua .minecraft.",
            "minecraft": "Qualquer versão que já está na sua .minecraft (vanilla, snapshots, "
                         "Fabric, Forge, NeoForge, OptiFine...), sem baixar de novo.",
            "horizon": "Minecraft reescrito em Rust (playhorizon.dev). Maior FPS, mas só na versão "
                       "que o Horizon suporta, precisa de conta Microsoft original e não usa mods "
                       "Fabric. O Horizon precisa estar instalado.",
        }[k]
        self.engine_info.configure(text=info)
        java = k != "horizon"
        state = "normal" if java else "disabled"
        self.version.configure(state=state)
        own = "normal" if k in ("fabric", "vanilla", "horizon_java") else "disabled"
        self.shared.configure(text="Copiar mods e configs da .minecraft (cópia; os mundos não)"
                              if k == "horizon_java" else "Jogar na pasta .minecraft (mesmos "
                              "mundos e mods do oficial)")
        self.snap.configure(state=own)
        self.old.configure(state="normal" if k == "vanilla" else "disabled")
        self.shared.configure(state=state)
        if k == "minecraft":
            self.shared.select()
        else:
            self.shared.deselect()
        for cb in (self.fps, self.dh, self.iris):
            cb.configure(state="normal" if k in ("fabric", "horizon_java") else "disabled")
        self.opt.configure(state=state)
        if hasattr(self, "_loaded_once"):
            self._load_versions()
        self._loaded_once = True

    def _load_versions(self):
        snaps = bool(self.snap.get())
        old = bool(self.old.get())
        eng = self._engine_key()
        if eng == "minecraft":
            ids = mojang.installed_versions(mojang.layout_minecraft())
            self.version.configure(values=ids or ["(nenhuma versão na .minecraft)"])
            self.version.set(ids[0] if ids else "(nenhuma versão na .minecraft)")
            return

        def load():
            vs, latest = mojang.version_list(include_snapshots=snaps, include_old=old,
                                             include_archive=old)
            ids = [v["id"] for v in vs]
            if eng in ("fabric", "horizon_java"):
                try:
                    ok = set(fabric.game_versions(snaps))
                    ids = [i for i in ids if i in ok]
                except Exception:
                    pass
            return ids, latest

        def done(r):
            ids, latest = r
            if not self.winfo_exists() or self._engine_key() != eng or not ids:
                return
            self.version.configure(values=ids[:800])
            self.version.set(latest["release"] if latest["release"] in ids else ids[0])

        def worker():
            try:
                r = load()
                self.app.ui(done, r)
            except Exception:
                util.log_error()
                self.app.ui(lambda: self.winfo_exists() and self.version.set("sem internet?"))

        threading.Thread(target=worker, daemon=True).start()

    def create(self):
        eng = self._engine_key()
        ver = self.version.get().strip()
        if ver not in mojang.installed_versions(mojang.layout_minecraft()) \
                if eng == "minecraft" else \
                eng != "horizon" and (not ver or " " in ver or ver.startswith("(")):
            messagebox.showwarning("Versão", "Escolha uma versão válida.", parent=self)
            return
        name = self.name.get().strip() or ("Horizon" if eng == "horizon" else f"Minecraft {ver}")
        if eng == "horizon" and not horizon.find_exe():
            if messagebox.askyesno(
                    "Horizon não encontrado",
                    "O Horizon não está instalado (ou não achei o horizon-launcher.exe).\n\n"
                    "Abrir a página de instalação? Depois indique o arquivo em Configurações.",
                    parent=self):
                webbrowser.open(horizon.INSTALL_PAGE)
            return
        if eng == "horizon_java":
            if not horizon.find_exe():
                messagebox.showwarning("Horizon", "Instale o Horizon primeiro (Configurações → "
                                                  "Baixar Horizon).", parent=self)
                return
            if self.app.warn_busy():
                return
            copy = ("mods", "config") if self.shared.get() else ()
            want = (bool(self.fps.get()), bool(self.iris.get()), bool(self.dh.get()))
            self.destroy()

            def work_h():
                self.app.progress("Criando a instância no Horizon...", None)
                c = instances.create_horizon_java(name, ver, "fabric", copy_from_minecraft=copy)
                if any(want) and not copy:  # com os seus mods, não duplica Sodium etc.
                    return boost.fps_pack(c["name"], self.app.progress, *want)
                return None

            self.app.task(work_h, lambda r: self.app.instances_changed(), "Horizon")
            return
        shared_dir = util.minecraft_dir() if self.shared.get() and eng != "horizon" else None
        if eng == "minecraft":
            try:
                instances.create_from_minecraft(ver, self.name.get().strip() or None,
                                                shared=bool(shared_dir))
            except OSError as e:
                self._create_failed(e)
                return
            self.destroy()
            self.app.instances_changed()
            return
        use_dh = bool(self.dh.get()) and eng == "fabric"
        ram = instances.recommended_ram()
        if use_dh:
            ram = max(ram, 4096)
        want_fps = bool(self.fps.get()) and eng == "fabric"
        want_iris = bool(self.iris.get()) and eng == "fabric"
        more = eng == "horizon" or want_fps or use_dh or want_iris
        if more and self.app.warn_busy():
            return
        try:
            cfg = instances.create(name, ver if eng != "horizon" else "horizon", eng, ram,
                                   fps_options=bool(self.opt.get()) and eng != "horizon",
                                   shared_dir=shared_dir)
        except OSError as e:
            self._create_failed(e)
            return
        self.destroy()
        self.app.instances_changed()
        if not more:
            return

        def work():
            if eng == "horizon":
                horizon.create_instance(cfg["name"])
                return None
            if want_fps or use_dh or want_iris:
                return boost.fps_pack(cfg["name"], self.app.progress, want_fps, want_iris, use_dh)
            return None

        def done(r):
            self.app.instances_changed()
            if r and r[1]:
                messagebox.showinfo("Pacote FPS",
                                    i18n.tr(f"Instalados: {len(r[0])}. Ficaram de fora:") +
                                    "\n" + "\n".join(r[1]))

        self.app.task(work, done)

    def _create_failed(self, e):
        messagebox.showerror("Erro", f"Não consegui criar a instância: {e}", parent=self)


class ImportMinecraftDialog(ctk.CTkToplevel):
    """Traz para o launcher os perfis e versões que já existem na .minecraft."""

    def __init__(self, app, page):
        super().__init__(app, fg_color=BG)
        self.app, self.page = app, page
        self.title("Importar do Minecraft")
        self.geometry("640x640")
        self.transient(app)
        self.after(150, self.grab_set)
        self.after(200, self.lift)
        ctk.CTkLabel(self, text="Usar o meu Minecraft", font=("Segoe UI", 22, "bold")).pack(
            padx=20, pady=(18, 2), anchor="w")
        ctk.CTkLabel(self, text=f"Pasta: {util.minecraft_dir()}", text_color=MUTED).pack(
            padx=20, anchor="w")
        self.shared = ctk.CTkCheckBox(
            self, text="Jogar na pasta .minecraft (mundos, mods, configs e prints de lá, igual ao "
                       "launcher oficial)")
        self.shared.select()
        self.shared.pack(padx=20, pady=(10, 0), anchor="w")
        ctk.CTkLabel(self, text="Desmarcado: cada instância ganha uma pasta separada (vazia). "
                                "Os arquivos do jogo são reaproveitados da .minecraft nos dois "
                                "casos, sem baixar de novo.", text_color=MUTED, wraplength=590,
                     justify="left").pack(padx=20, anchor="w")
        self.box = ctk.CTkScrollableFrame(self, fg_color=PANEL)
        self.box.pack(fill="both", expand=True, padx=20, pady=10)
        self.checks = []
        existing = {(c.get("version_id"), c.get("game_dir") or "") for c in
                    instances.list_instances() if c.get("source") == "minecraft"}
        profiles = instances.minecraft_profiles()
        if profiles:
            ctk.CTkLabel(self.box, text="Perfis do launcher oficial",
                         font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=6, pady=(6, 2))
        for p in profiles:
            cb = ctk.CTkCheckBox(self.box, text=f"{p['name']}   [{p['version']}]")
            cb.pack(anchor="w", padx=10, pady=2)
            self.checks.append((cb, p["version"], p["name"], p["game_dir"], p["java_args"]))
        prof_versions = {p["version"] for p in profiles}
        try:
            versions = instances.minecraft_versions()
        except Exception:
            versions = []
        if versions:
            ctk.CTkLabel(self.box, text="Todas as versões instaladas",
                         font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=6, pady=(12, 2))
        for vid, loader, base in versions:
            if vid in prof_versions:
                continue
            extra = "" if loader == "vanilla" else f"  ({LOADER_NAMES.get(loader, loader)} {base})"
            cb = ctk.CTkCheckBox(self.box, text=vid + extra)
            cb.pack(anchor="w", padx=10, pady=2)
            self.checks.append((cb, vid, vid, None, ""))
        if not self.checks:
            ctk.CTkLabel(self.box, text="Nenhuma versão encontrada nessa pasta.\nTroque a pasta em "
                                        "Configurações.", text_color=MUTED).pack(pady=30)
        self._existing = existing
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(0, 16))
        ctk.CTkButton(row, text="Marcar perfis", fg_color=CARD,
                      command=lambda: [c[0].select() for c in self.checks if c[3]]).pack(
            side="left")
        ctk.CTkButton(row, text="Importar selecionadas", fg_color=ACCENT, hover_color=ACCENT_H,
                      height=40, font=("Segoe UI", 14, "bold"), command=self.go).pack(side="right")

    def go(self):
        shared = bool(self.shared.get())
        n = 0
        for cb, vid, name, gdir, jargs in self.checks:
            if not cb.get():
                continue
            gd = (gdir or instances.version_game_dir(vid) or util.minecraft_dir()) if shared else None
            if (vid, gd or "") in self._existing:
                continue
            try:
                instances.create_from_minecraft(vid, name, shared=shared, game_dir_path=gd,
                                                java_args=jargs)
            except OSError as e:
                messagebox.showerror("Erro", f"Não consegui criar a instância: {e}", parent=self)
                continue
            n += 1
        self.destroy()
        self.app.instances_changed()
        self.app.status.configure(text=f"{n} instância(s) importada(s) do Minecraft")


class EditInstanceDialog(ctk.CTkToplevel):
    def __init__(self, app, page, cfg):
        super().__init__(app, fg_color=BG)
        self.app, self.page, self.cfg = app, page, instances.get(cfg["name"]) or cfg
        self.title(f"Editar — {cfg['name']}")
        self.geometry("640x640")
        self.transient(app)
        self.after(150, self.grab_set)
        self.after(200, self.lift)
        horizon_mode = self.cfg["loader"] == "horizon"
        tabs = ctk.CTkTabview(self, fg_color=PANEL, segmented_button_selected_color=ACCENT)
        tabs.pack(fill="both", expand=True, padx=14, pady=14)
        g = tabs.add("Geral")
        if not horizon_mode:
            self._mods_tab(tabs.add("Mods"))
            self._worlds_tab(tabs.add("Mundos"))
        if horizon_mode or self.cfg.get("engine") == "horizon":
            self._horizon_tab(tabs.add("Horizon"))
        self._general_tab(g, horizon_mode)

    # ---- Geral
    def _general_tab(self, t, horizon_mode):
        ctk.CTkLabel(t, text="Nome", text_color=MUTED).pack(anchor="w", padx=10, pady=(8, 2))
        self.name = ctk.CTkEntry(t, height=34)
        self.name.insert(0, self.cfg["name"])
        self.name.pack(fill="x", padx=10)
        if not horizon_mode:
            total = util.total_ram_mb()
            self.ram_lbl = ctk.CTkLabel(t, text="", text_color=MUTED)
            self.ram_lbl.pack(anchor="w", padx=10, pady=(12, 2))
            maxr = max(2048, min(total - 2048, 16384)) // 512 * 512
            self.ram = ctk.CTkSlider(t, from_=1024, to=maxr, number_of_steps=(maxr - 1024) // 512,
                                     command=self._ram_changed, progress_color=ACCENT,
                                     button_color=ACCENT)
            self.ram_mb = int(self.cfg.get("ram_mb", 3072))   # só muda se mexer no controle
            self.ram.set(min(self.ram_mb, maxr))
            self.ram.pack(fill="x", padx=10)
            self._ram_label()
            ctk.CTkLabel(t, text=f"Seu PC tem {total // 1024} GB. Mais RAM nem sempre é mais FPS: "
                                 f"3–4 GB é o ideal com o pacote FPS; 6 GB+ com Distant Horizons.",
                         text_color=MUTED, wraplength=560, justify="left").pack(anchor="w", padx=10)
            self.fs = ctk.CTkSwitch(t, text="Abrir em tela cheia", progress_color=ACCENT)
            if self.cfg.get("fullscreen"):
                self.fs.select()
            self.fs.pack(anchor="w", padx=10, pady=10)
            ctk.CTkLabel(t, text="Argumentos extras do Java (avançado)", text_color=MUTED).pack(
                anchor="w", padx=10)
            self.jvm = ctk.CTkEntry(t, height=34)
            self.jvm.insert(0, self.cfg.get("jvm_extra", ""))
            self.jvm.pack(fill="x", padx=10)
        row = ctk.CTkFrame(t, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=16, side="bottom")
        ctk.CTkButton(row, text="Salvar", fg_color=ACCENT, hover_color=ACCENT_H,
                      command=self.save).pack(side="right")
        ctk.CTkButton(row, text="Duplicar", fg_color=CARD, command=self.duplicate).pack(
            side="right", padx=8)
        ctk.CTkButton(row, text="Excluir", fg_color=RED, hover_color="#b91c1c",
                      command=self.delete).pack(side="left")

    def _ram_changed(self, v):
        self.ram_mb = round(v / 512) * 512
        self._ram_label()

    def _ram_label(self):
        self.ram_lbl.configure(text=f"Memória RAM: {self.ram_mb / 1024:.1f} GB")

    def _in_use(self):
        """Com o jogo aberto não dá para renomear nem excluir a pasta."""
        p = self.app.running.get(self.cfg["name"])
        if p is None or p.poll() is not None:
            return False
        messagebox.showinfo("Jogo aberto", "Feche o jogo primeiro.", parent=self)
        return True

    def save(self):
        old = self.cfg["name"]
        typed = self.name.get().strip()
        new = old if typed in ("", old) else instances.unique_name(typed, old)
        if new != old and self._in_use():
            return
        changes = {}
        if self.cfg["loader"] != "horizon":
            changes = {"ram_mb": self.ram_mb, "fullscreen": bool(self.fs.get()),
                       "jvm_extra": self.jvm.get().strip()}
            self.cfg.update(changes)
        if self.cfg.get("engine") == "horizon":
            try:  # memória e argumentos valem no Horizon, que é quem abre o jogo
                horizon.set_java_options(self.cfg.get("horizon_instance", self.cfg["name"]),
                                         self.cfg["ram_mb"], self.cfg["jvm_extra"])
            except Exception as e:
                messagebox.showwarning("Horizon", f"Não consegui passar a RAM ao Horizon: {e}",
                                       parent=self)
        instances.update(old, **changes)
        if new != old:
            hname = None
            try:
                if self.cfg["loader"] == "horizon" or self.cfg.get("engine") == "horizon":
                    hname = self.cfg.get("horizon_instance", old)
                    try:
                        horizon.run("instance", "rename", hname, new)
                    except Exception:
                        hname = None
                        # o motor Rust acha a instância pelo nome: os dois têm de mudar juntos
                        # (o Java guarda o nome do Horizon em horizon_instance)
                        if self.cfg["loader"] == "horizon":
                            raise
                instances.rename(old, new)
                if hname and self.cfg.get("engine") == "horizon":
                    instances.update(new, horizon_instance=new)
            except Exception as e:
                if hname:
                    try:
                        horizon.run("instance", "rename", new, hname)
                    except Exception:
                        util.log_error()
                messagebox.showerror("Erro", f"Não foi possível renomear: {e}", parent=self)
        self.destroy()
        self.app.instances_changed()

    def duplicate(self):
        name = self.cfg["name"]
        if self.app.warn_busy():
            return
        self.destroy()

        def work():                       # os mundos podem ser grandes
            self.app.progress("Copiando a instância (mundos e mods)...", None)
            return instances.duplicate(name)
        self.app.task(work, lambda _n: self.app.instances_changed(),
                      "Não foi possível duplicar")

    def delete(self):
        if self._in_use():
            return
        if instances.uses_shared_dir(self.cfg):
            msg = (f"Remover '{self.cfg['name']}' do launcher?\n\nA pasta do jogo "
                   f"({self.cfg['game_dir']}) NÃO será apagada: seus mundos e mods continuam lá.")
        else:
            msg = (f"Excluir '{self.cfg['name']}' com TODOS os mundos e mods?\n"
                   "Isso não pode ser desfeito.")
        if not messagebox.askyesno("Excluir", msg, parent=self):
            return
        try:
            if self.cfg["loader"] == "horizon":
                horizon.delete_instance(self.cfg["name"])
            instances.delete(self.cfg["name"])
        except OSError as e:
            messagebox.showerror("Excluir", "Não consegui excluir: algum arquivo está em uso "
                                            f"(jogo ou pasta aberta?). Nada foi apagado.\n\n{e}",
                                 parent=self)
            return
        except RuntimeError as e:
            messagebox.showerror("Excluir", str(e), parent=self)
            return
        self.destroy()
        self.app.instances_changed()

    # ---- Mods
    def _mods_tab(self, t):
        bar = ctk.CTkFrame(t, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 6))
        ctk.CTkButton(bar, text="🔎 Buscar mods", fg_color=ACCENT, hover_color=ACCENT_H,
                      command=self._goto_store).pack(side="left", padx=4)
        if self.cfg["loader"] == "fabric" and self.cfg.get("source") != "minecraft":
            ctk.CTkButton(bar, text="🚀 Pacote FPS", fg_color=GREEN, hover_color=GREEN_H, text_color=GOLD_TXT,
                          command=self._fps_pack).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="＋ Arquivo .jar", fg_color=CARD, command=self._add_jar).pack(
            side="left", padx=4)
        ctk.CTkButton(bar, text="📁", width=40, fg_color=CARD,
                      command=lambda: open_folder(instances.mods_dir(self.cfg["name"]))).pack(
            side="right", padx=4)
        self.mods_list = ctk.CTkScrollableFrame(t, fg_color=BG)
        self.mods_list.pack(fill="both", expand=True)
        self._refresh_mods()

    def _refresh_mods(self):
        for w in self.mods_list.winfo_children():
            w.destroy()
        mods = instances.list_mods(self.cfg["name"])
        if not mods:
            ctk.CTkLabel(self.mods_list, text="Nenhum mod instalado.", text_color=MUTED).pack(pady=20)
        for m in mods:
            r = ctk.CTkFrame(self.mods_list, fg_color=CARD, corner_radius=8)
            r.pack(fill="x", pady=2, padx=2)
            sw = ctk.CTkSwitch(r, text=m["file"].replace(".disabled", ""), progress_color=GREEN,
                               command=lambda f=m["file"]: self._toggle(f))
            if m["enabled"]:
                sw.select()
            sw.pack(side="left", padx=10, pady=6)
            ctk.CTkButton(r, text="🗑", width=34, fg_color="transparent", hover_color=RED,
                          command=lambda f=m["file"]: self._remove(f)).pack(side="right", padx=6)

    def _change_mods(self, fn, *a):
        try:
            fn(self.cfg["name"], *a)
        except OSError as e:
            messagebox.showwarning("Mods", f"Não consegui mudar (o jogo está usando?):\n{e}",
                                   parent=self)
        self._refresh_mods()

    def _toggle(self, f):
        self._change_mods(instances.toggle_mod, f)

    def _remove(self, f):
        if not messagebox.askyesno("Remover mod", f"Remover {f}?\n(vai para dados\\lixeira, "
                                                  "dá para recuperar)", parent=self):
            return
        self._change_mods(instances.remove_mod, f)

    def _add_jar(self):
        files = filedialog.askopenfilenames(parent=self, filetypes=[("Mods", "*.jar")])
        if files:
            self._change_mods(instances.add_mod_files, files)

    def _fps_pack(self):
        def done(r):
            here = self.winfo_exists()        # a janela pode ter sido fechada no meio
            if here:
                self._refresh_mods()
            messagebox.showinfo("Pacote FPS", i18n.tr(f"Instalados: {len(r[0])}") + (
                "\n" + i18n.tr("Ficaram de fora:") + "\n" + "\n".join(r[1]) if r[1] else ""),
                                parent=self if here else self.app)
        self.app.task(lambda: boost.fps_pack(self.cfg["name"], self.app.progress), done)

    def _goto_store(self):
        self.destroy()
        self.app.show("ModsPage")
        self.app.pages["ModsPage"].select_instance(self.cfg["name"])

    # ---- Mundos
    def _worlds_tab(self, t):
        bar = ctk.CTkFrame(t, fg_color="transparent")
        bar.pack(fill="x", pady=(4, 6))
        ctk.CTkButton(bar, text="⬇ Importar do .minecraft / TLauncher", fg_color=ACCENT,
                      hover_color=ACCENT_H, command=self._import_dialog).pack(side="left", padx=4)
        ctk.CTkButton(bar, text="📁 Abrir pasta de mundos", fg_color=CARD,
                      command=lambda: open_folder(os.path.join(instances.game_dir(self.cfg["name"]),
                                                               "saves"))).pack(side="left", padx=4)
        self.worlds = ctk.CTkScrollableFrame(t, fg_color=BG)
        self.worlds.pack(fill="both", expand=True)
        self._refresh_worlds()

    def _refresh_worlds(self):
        for w in self.worlds.winfo_children():
            w.destroy()
        ws = instances.list_worlds(self.cfg["name"])
        if not ws:
            ctk.CTkLabel(self.worlds, text="Nenhum mundo ainda. Crie um no jogo ou importe.",
                         text_color=MUTED).pack(pady=20)
        for w in ws:
            ctk.CTkLabel(self.worlds, text="🌍  " + w, anchor="w").pack(fill="x", padx=8, pady=3)

    def _import_dialog(self):
        found = instances.importable_worlds(
            exclude=os.path.join(instances.game_dir(self.cfg["name"]), "saves"))
        if not found:
            messagebox.showinfo("Importar", "Não achei mundos na pasta .minecraft.", parent=self)
            return
        d = ctk.CTkToplevel(self, fg_color=BG)
        d.title("Importar mundos")
        d.geometry("520x460")
        d.transient(self)
        d.after(150, d.grab_set)
        ctk.CTkLabel(d, text="Escolha os mundos (serão COPIADOS, o original fica intacto)",
                     text_color=MUTED).pack(padx=14, pady=10)
        box = ctk.CTkScrollableFrame(d, fg_color=PANEL)
        box.pack(fill="both", expand=True, padx=14)
        checks = []
        for origin, world, path in found:
            cb = ctk.CTkCheckBox(box, text=f"{world}   [{origin}]")
            cb.pack(anchor="w", pady=3, padx=6)
            checks.append((cb, path))

        def go():
            paths = [p for cb, p in checks if cb.get()]
            d.destroy()
            name = self.cfg["name"]
            self.app.task(lambda: [instances.import_world(name, p) for p in paths],
                          lambda r: self.winfo_exists() and self._refresh_worlds())

        ctk.CTkButton(d, text="Importar selecionados", fg_color=ACCENT, command=go).pack(pady=12)

    # ---- Horizon
    def _horizon_tab(self, t):
        java = self.cfg.get("engine") == "horizon"
        ctk.CTkLabel(t, text="Minecraft Java aberto pelo Horizon, com a sua conta Microsoft." if java
                     else "Esta instância usa o motor Horizon (Rust).",
                     font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        ctk.CTkLabel(t, text=(f"Pasta do jogo: {self.cfg.get('game_dir')}\nEntre uma vez com a mesma "
                              "conta do launcher oficial; o Horizon lembra depois.") if java else
                     "Mundos, opções e packs ficam na instância do próprio Horizon, "
                     "com o mesmo nome. Mods Fabric não funcionam aqui; use a aba "
                     "'Mods e Packs' com a origem Horizon.",
                     text_color=MUTED, wraplength=560, justify="left").pack(anchor="w", padx=10)
        ctk.CTkButton(t, text="Entrar com conta Microsoft no Horizon", fg_color=ACCENT,
                      command=self._horizon_login).pack(anchor="w", padx=10, pady=12)
        self.acc_info = ctk.CTkLabel(t, text="", text_color=MUTED, justify="left")
        self.acc_info.pack(anchor="w", padx=10)
        self._show_horizon_account()
        ctk.CTkButton(t, text="Ver log do último jogo", fg_color=CARD,
                      command=lambda: self._safe(lambda: messagebox.showinfo(
                          "Log", horizon.run("logs", "--lines", "40")[-3000:], parent=self))
                      ).pack(anchor="w", padx=10)

    def _show_horizon_account(self):
        def work():
            try:
                d = horizon.run_json("account", "list")
                return d.get("accounts", []) if isinstance(d, dict) else []
            except Exception:
                return None

        def done(accs):
            if not self.winfo_exists():
                return
            if accs is None:
                txt = ""
            elif accs:
                names = [a.get("name") or a.get("username") or str(a) if isinstance(a, dict)
                         else str(a) for a in accs]
                txt = "✔ Conta no Horizon: " + ", ".join(names)
            else:
                txt = "Nenhuma conta Microsoft no Horizon ainda."
            self.acc_info.configure(text=txt)

        threading.Thread(target=lambda: self.app.ui(done, work()), daemon=True).start()

    def _horizon_login(self):
        if getattr(self, "_login_busy", False):
            return
        self._login_busy = True
        self.acc_info.configure(text="Pedindo o código ao Horizon...")

        def work():
            try:
                self.app.ui(self._login_code, *horizon.sign_in_start())
            except Exception as e:
                self.app.ui(self._login_failed, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _login_failed(self, msg):
        self._login_busy = False
        if self.winfo_exists():
            self.acc_info.configure(text="")
        messagebox.showerror("Horizon", msg)

    def _login_code(self, proc, url, code):
        self.app.clipboard_clear()
        self.app.clipboard_append(code)
        webbrowser.open(url)
        d = ctk.CTkToplevel(self.app, fg_color=BG)
        d.title("Entrar com Microsoft")
        d.geometry("460x300")
        d.transient(self.app)
        d.after(200, d.lift)
        ctk.CTkLabel(d, text="1. No navegador que abriu, digite o código:",
                     font=("Segoe UI", 14)).pack(padx=20, pady=(22, 6), anchor="w")
        ctk.CTkLabel(d, text=code, font=("Consolas", 34, "bold"), text_color=GOLD).pack()
        ctk.CTkLabel(d, text="(já está copiado: é só colar com Ctrl+V)", text_color=MUTED).pack()
        ctk.CTkLabel(d, text=f"2. Entre com a mesma conta do launcher oficial.\n"
                             f"Se o navegador não abriu: {url}", justify="left",
                     font=("Segoe UI", 13)).pack(padx=20, pady=10, anchor="w")
        status = ctk.CTkLabel(d, text="Esperando você confirmar...", text_color=MUTED)
        status.pack(pady=(0, 10))

        def wait():
            code_ = proc.wait()
            self.app.ui(finished, code_)

        def finished(rc):
            self._login_busy = False
            out = "".join(getattr(proc, "fpsl_lines", []))
            if d.winfo_exists():
                d.destroy()
            if rc == 0:
                messagebox.showinfo("Horizon", "Pronto! Conta conectada. Agora é só clicar em "
                                               "▶ JOGAR.")
            elif cancelled:
                pass
            else:
                messagebox.showerror("Horizon", "O login não terminou.\n\n" + out[-800:])
            if self.winfo_exists():
                self._show_horizon_account()

        cancelled = []

        def cancel():
            cancelled.append(1)
            try:
                proc.kill()
            except OSError:
                pass

        d.protocol("WM_DELETE_WINDOW", lambda: (cancel(), d.destroy()))
        threading.Thread(target=wait, daemon=True).start()

    def _safe(self, fn):
        try:
            fn()
        except Exception as e:
            messagebox.showerror("Horizon", str(e), parent=self)


# Mods: ui/modmanager.py (ModsPage)


# ====================================================================== Otimizar PC
class OptimizePage(ctk.CTkFrame):
    """Windows: winopt (registro/powercfg). Linux: linuxopt (GameMode, PRIME, perfil de energia).
    Os dois salvam backup e têm 'Restaurar padrões'."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.linux = util.os_name() == "linux"
        self.opt = linuxopt if self.linux else winopt
        sc = ctk.CTkScrollableFrame(self, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=16, pady=10)
        ctk.CTkLabel(sc, text="Otimizar o PC para jogar", font=("Segoe UI", 24, "bold")).pack(
            anchor="w", padx=8, pady=(10, 2))
        sub = ("Ajustes seguros para Linux, sem sudo. Quase tudo vale só para o Minecraft; tudo "
               "pode ser desfeito em 'Restaurar padrões'." if self.linux else
               "Ajustes seguros do Windows 11. Tudo é salvo em backup e pode ser desfeito em "
               "'Restaurar padrões'.")
        ctk.CTkLabel(sc, text=sub, text_color=MUTED, wraplength=760, justify="left").pack(
            anchor="w", padx=8)

        if util.os_name() == "osx":
            self._mac(sc)
            return
        card = ctk.CTkFrame(sc, fg_color=CARD, corner_radius=14)
        card.pack(fill="x", padx=8, pady=14)
        self.switches = {}
        if self.linux:
            items = [("gamemode", "GameMode (Feral)",
                      "O jogo abre com gamemoderun: CPU no máximo e mais prioridade enquanto você "
                      "joga. É o ajuste que mais ajuda no Linux."),
                     ("gpu", "Usar a placa de vídeo dedicada no Minecraft",
                      "Em notebook com duas placas, faz só o jogo rodar na dedicada (PRIME)."),
                     ("glthread", "OpenGL em várias threads (AMD/Intel)",
                      "Liga o mesa_glthread só no Minecraft: costuma dar bem mais FPS com Mesa."),
                     ("power", "Perfil de energia Desempenho",
                      "Troca o perfil para 'performance' (o anterior volta no Restaurar). "
                      "Em notebook, use na tomada."),
                     ("playing", "Energia no máximo só enquanto joga",
                      "Liga quando o jogo abre e volta ao seu perfil quando ele fecha."),
                     ("unlock", "FPS acima do monitor",
                      "Alguns drivers prendem o jogo nos Hz da tela mesmo com o VSync desligado. "
                      "Isto solta.")]
        else:
            items = [("priority", "Minecraft antes dos outros programas",
                      "O Windows dá o processador primeiro para o jogo."),
                     ("playing", "Energia no máximo só enquanto joga",
                      "O plano de energia sobe quando o jogo abre e volta ao seu quando ele fecha."),
                     ("gpu", "Usar a placa de vídeo dedicada no Minecraft",
                      "O mais importante em notebook: sem isso o jogo pode rodar na Intel "
                      "integrada e perder MUITO FPS."),
                     ("power", "Plano de energia Desempenho Máximo sempre",
                      "Mesmo fora do jogo. A CPU para de economizar energia. Em notebook, use na tomada (esquenta e "
                      "gasta mais bateria)."),
                     ("game_mode", "Modo de Jogo do Windows",
                      "O Windows dá prioridade ao jogo e segura atualizações."),
                     ("dvr", "Desligar gravação do Xbox Game Bar",
                      "A gravação em segundo plano rouba FPS e pode dar travadinhas."),
                     ("effects", "Desligar a transparência do Windows",
                      "Ajuda um pouco em placa de vídeo fraca. O menu e a barra ficam lisos.")]
        for key, title, desc in items:
            self.switches[key] = self._opt(card, title, desc)
        for key in ("power", "effects"):            # estes a pessoa escolhe
            if key in self.switches:
                self.switches[key].deselect()
        row = ctk.CTkFrame(sc, fg_color="transparent")
        row.pack(fill="x", padx=8)
        ctk.CTkButton(row, text="🚀 Aplicar otimizações", height=44, fg_color=GREEN,
                      hover_color=GREEN_H, text_color=GOLD_TXT, font=("Segoe UI", 15, "bold"),
                      command=self.apply).pack(side="left")
        ctk.CTkButton(row, text="↩ Restaurar padrões", height=44, fg_color=CARD,
                      command=self.restore).pack(side="left", padx=10)
        if not self.linux:
            ctk.CTkButton(row, text="Agendamento de GPU (admin)", height=44, fg_color=CARD,
                          command=self.hags).pack(side="left")

        self.log = ctk.CTkTextbox(sc, height=130, fg_color=PANEL)
        self.log.pack(fill="x", padx=8, pady=12)

        ctk.CTkLabel(sc, text="Programas usando mais memória agora",
                     font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=8, pady=(10, 2))
        ctk.CTkLabel(sc, text="Feche o que não precisar antes de jogar (navegador com muitas abas "
                              "é o vilão mais comum).", text_color=MUTED).pack(anchor="w", padx=8)
        self.procs = ctk.CTkFrame(sc, fg_color=CARD, corner_radius=14)
        self.procs.pack(fill="x", padx=8, pady=8)

        tips = ctk.CTkFrame(sc, fg_color=CARD, corner_radius=14)
        tips.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(tips, text="Dicas que fazem diferença", font=("Segoe UI", 15, "bold")).pack(
            anchor="w", padx=14, pady=(12, 4))
        if self.linux:
            tip_list = ["NVIDIA: use o driver proprietário (no Ubuntu/Mint: app 'Drivers "
                        "adicionais'). O driver nouveau é bem mais lento.",
                        "AMD/Intel: mantenha o sistema atualizado; o Mesa novo traz mais FPS.",
                        "Sessão X11 costuma rodar o Minecraft um pouco melhor que Wayland em "
                        "placas NVIDIA.",
                        "No jogo: distância de renderização 8–12 e simulação 6 já ficam ótimas "
                        "com Sodium.",
                        "Fabric + Pacote FPS é o que mais aumenta o FPS, em qualquer sistema."]
        else:
            tip_list = ["Atualize o driver de vídeo (NVIDIA App / AMD Adrenalin / Intel Arc "
                        "Control).",
                        "Notebook: jogue na tomada — na bateria a GPU fica limitada.",
                        "No jogo: distância de renderização 8–12 e simulação 6 já ficam ótimas "
                        "com Sodium.",
                        "Use o motor Horizon para o máximo de FPS no vanilla, ou Fabric + Pacote "
                        "FPS para jogar com mods."]
        for t in tip_list:
            ctk.CTkLabel(tips, text="•  " + t, anchor="w", justify="left", wraplength=760).pack(
                anchor="w", padx=14, pady=2)
        ctk.CTkFrame(tips, height=10, fg_color="transparent").pack()

    def _opt(self, parent, title, desc):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.pack(fill="x", padx=14, pady=8)
        sw = ctk.CTkSwitch(f, text=title, font=("Segoe UI", 14, "bold"), progress_color=GREEN)
        sw.select()
        sw.pack(anchor="w")
        lab = ctk.CTkLabel(f, text=desc, text_color=MUTED, anchor="w", justify="left",
                           wraplength=740)
        lab.pack(anchor="w", padx=(50, 0))
        return sw

    def _log(self, s):
        self.app.ui(lambda: (self.log.insert("end", s + "\n"), self.log.see("end")))

    def _mac(self, sc):
        """No Mac não mexemos no sistema: só dicas (o macOS já cuida bem da GPU)."""
        card = ctk.CTkFrame(sc, fg_color=CARD, corner_radius=14)
        card.pack(fill="x", padx=8, pady=14)
        tips = [
            ("🔋", "Na tomada e sem 'Modo de Pouca Energia' (Ajustes do Sistema → Bateria)."),
            ("🍎", "Mac com chip Apple (M1/M2/M3/M4): o launcher já usa o Java nativo ARM — "
                  "versões 1.19+ rodam muito melhor que as antigas."),
            ("🧩", "Fabric + Pacote FPS (Sodium etc.) é o que mais aumenta o FPS no Mac."),
            ("🪟", "Feche abas do navegador e apps pesados antes de jogar (Monitor de "
                  "Atividade mostra quem usa memória)."),
            ("🎮", "No macOS 14+, jogue em tela cheia: o Modo Jogo liga sozinho."),
        ]
        for ico, t in tips:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=6)
            ctk.CTkLabel(row, text=ico, width=30).pack(side="left")
            ctk.CTkLabel(row, text=t, wraplength=700, justify="left", anchor="w").pack(
                side="left", fill="x", expand=True)
        ctk.CTkLabel(sc, text="O macOS não deixa (nem precisa) mudar plano de energia ou GPU "
                              "por aplicativo, então aqui não há nada para aplicar ou desfazer.",
                     text_color=MUTED, wraplength=760, justify="left").pack(anchor="w", padx=8)

    def on_show(self):
        if util.os_name() == "osx":
            return
        if not self.opt.available():
            self.log.delete("1.0", "end")
            self.log.insert("end", "O otimizador funciona no Windows e no Linux.\n")
            return
        self._update_status(clear=True)

    def _update_status(self, clear=False):
        """clear=False: acrescenta o estado sem apagar o resultado que acabou de sair."""
        self.app.bg(lambda: (self.opt.status(), self.opt.heavy_processes()),
                    lambda r: self._show_status(r, clear))

    def _status_text(self, st):
        if self.linux:
            on = st.get("enabled") or {}
            names = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel", "outra": "outra"}
            g = ", ".join(names.get(x, x) for x in st.get("gpus", [])) or "não detectada"
            return (f"Placas de vídeo: {g}{' (notebook híbrido)' if st.get('hybrid') else ''}\n"
                    f"GameMode: {'instalado' if st.get('gamemode') else 'não instalado — ' + linuxopt.install_hint()}"
                    f"{' • ligado no jogo' if on.get('gamemode') else ''}\n"
                    f"Perfil de energia: {st.get('power') or 'sem power-profiles-daemon'}\n"
                    f"Ajustes ativos no jogo: "
                    f"{', '.join(k for k in linuxopt.OPTIONS if on.get(k)) or 'nenhum'}\n")
        return (f"Plano de energia atual: {st.get('power')}\n"
                f"Energia no máximo só enquanto joga: "
                f"{'ligado' if auth.settings().get('power_playing') else 'desligado'}\n"
                f"Modo de Jogo: {'ligado' if st.get('game_mode') else 'desligado'}\n"
                f"Gravação Game Bar: {'desligada' if st.get('dvr_off') else 'ligada'}\n"
                f"Agendamento de GPU: {'ligado' if st.get('hags') else 'desligado'}\n")

    def _show_status(self, r, clear=True):
        st, procs = r
        if clear:
            self.log.delete("1.0", "end")
        self.log.insert("end", ("" if clear else "\n") + self._status_text(st))
        self.log.see("end")
        for w in self.procs.winfo_children():
            w.destroy()
        self.procs.grid_columnconfigure(0, weight=1)
        for i, (name, mb) in enumerate(procs):
            ctk.CTkLabel(self.procs, text=name, anchor="w").grid(
                row=i, column=0, sticky="w", padx=14, pady=2)
            ctk.CTkLabel(self.procs, text=f"{mb} MB", text_color=MUTED).grid(
                row=i, column=1, sticky="e", padx=14)

    def apply(self):
        opts = {k: bool(sw.get()) for k, sw in self.switches.items()}
        st = auth.settings()
        st["power_playing"] = opts.pop("playing")
        if "priority" in opts:
            st["high_priority"] = opts.pop("priority")
        auth.save_settings(st)
        if self.linux:
            self.app.task(lambda: linuxopt.apply(log=self._log, **opts),
                          lambda r: self._update_status())
            return
        hz = horizon.find_exe()
        extras = [hz] if hz else []
        st = auth.settings()
        st["auto_gpu"] = opts["gpu"]
        auth.save_settings(st)
        self.app.task(lambda: winopt.apply(extras, log=self._log, **opts),
                      lambda r: self._update_status())

    def restore(self):
        st = auth.settings()
        st["power_playing"] = False
        if not self.linux:
            st["auto_gpu"] = False
        auth.save_settings(st)
        self.app.task(lambda: self.opt.restore(log=self._log), lambda r: self._update_status())

    def hags(self):
        if messagebox.askyesno("Agendamento de GPU acelerado por hardware",
                               "Isso pede permissão de administrador e só vale depois de reiniciar."
                               "\nAjuda em muitas placas NVIDIA/AMD recentes. Continuar?"):
            winopt.enable_hags(self._log)


# ====================================================================== Contas
class AccountsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        ctk.CTkLabel(self, text="Contas", font=("Segoe UI", 24, "bold")).pack(
            anchor="w", padx=24, pady=(22, 8))
        add = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        add.pack(fill="x", padx=24, pady=6)
        ctk.CTkLabel(add, text="Conta offline", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 0))
        ctk.CTkLabel(add, text="Para singleplayer, LAN e servidores em modo offline.",
                     text_color=MUTED).grid(row=1, column=0, sticky="w", padx=14)
        self.nick = ctk.CTkEntry(add, placeholder_text="Seu nick", width=220, height=36)
        self.nick.grid(row=0, column=1, rowspan=2, padx=8)
        ctk.CTkButton(add, text="Adicionar", fg_color=ACCENT, hover_color=ACCENT_H,
                      command=self.add_offline).grid(row=0, column=2, rowspan=2, padx=(0, 14),
                                                     pady=14)
        add.grid_columnconfigure(0, weight=1)

        ms = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        ms.pack(fill="x", padx=24, pady=6)
        ms.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(ms, text="Conta Microsoft (original)", font=("Segoe UI", 15, "bold")).grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 0))
        ctk.CTkLabel(ms, text="Vale para TODAS as instâncias: sua skin, servidores premium e "
                              "Realms. Você entra uma vez com um código no site da Microsoft "
                              "(a senha não passa pelo launcher).",
                     text_color=MUTED, wraplength=560, justify="left").grid(
            row=1, column=0, sticky="w", padx=14, pady=(0, 12))
        ctk.CTkButton(ms, text="Entrar com Microsoft", height=42, fg_color=GOLD,
                      hover_color=GREEN_H, text_color=GOLD_TXT, font=("Segoe UI", 14, "bold"),
                      command=self.ms_login).grid(row=0, column=1, rowspan=2, padx=14)

        ctk.CTkLabel(self, text="Contas salvas", font=("Segoe UI", 16, "bold")).pack(
            anchor="w", padx=24, pady=(16, 4))
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=16, pady=(0, 12))

    def on_show(self):
        for w in self.list.winfo_children():
            w.destroy()
        data = auth.load()
        for a in data["accounts"]:
            sel = a["uuid"] == data["selected"]
            r = ctk.CTkFrame(self.list, fg_color=CARD if not sel else CARD_H, corner_radius=10,
                             border_width=2 if sel else 0, border_color=GOLD)
            r.pack(fill="x", padx=8, pady=3)
            kind = "Microsoft" if auth.is_premium(a) else "Offline"
            ctk.CTkLabel(r, text=("✔ " if sel else "   ") + f"{a['name']}   ({kind})",
                         font=("Segoe UI", 14)).pack(side="left", padx=12, pady=10)
            ctk.CTkButton(r, text="Remover", width=80, fg_color="transparent", hover_color=RED,
                          command=lambda u=a["uuid"]: self._remove(u)).pack(side="right", padx=6)
            if not sel:
                ctk.CTkButton(r, text="Usar", width=70, fg_color=ACCENT,
                              command=lambda u=a["uuid"]: self._select(u)).pack(side="right")
        self.app.refresh_account_label()

    def _select(self, u):
        auth.select(u)
        self.on_show()

    def _remove(self, u):
        auth.remove(u)
        self.on_show()

    def add_offline(self):
        try:
            auth.add_offline(self.nick.get())
            self.nick.delete(0, "end")
            self.on_show()
        except ValueError as e:
            messagebox.showwarning("Nick inválido", str(e))

    def ms_login(self):
        ms_login.start(self.app, lambda accs: self.on_show())


# ====================================================================== Configurações
class SettingsPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        ctk.CTkLabel(self, text="Configurações", font=("Segoe UI", 24, "bold")).pack(
            anchor="w", padx=24, pady=(22, 8))
        f = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        f.pack(fill="x", padx=24, pady=6)
        st = auth.settings()
        lang = ctk.CTkFrame(f, fg_color="transparent")
        lang.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(lang, text="🌐 Idioma / Language / Idioma").pack(side="left")
        self.lang_names = {"auto": "Automático", "pt": "Português", "en": "English",
                           "es": "Español"}
        self.lang = ctk.CTkOptionMenu(lang, values=list(self.lang_names.values()), width=180,
                                      fg_color=CARD_H, button_color=CARD_H,
                                      button_hover_color=ACCENT, command=self._lang_changed)
        self.lang.set(self.lang_names.get(st.get("language") or "auto", "Automático"))
        self.lang.pack(side="left", padx=12)
        self.close = ctk.CTkSwitch(f, text="Minimizar o launcher quando o jogo abrir",
                                   progress_color=ACCENT)
        self.high = ctk.CTkSwitch(f, text="Rodar o jogo com prioridade alta (mais FPS)",
                                  progress_color=ACCENT)
        self.gpu = ctk.CTkSwitch(f, text="Forçar GPU dedicada automaticamente a cada jogo",
                                 progress_color=ACCENT)
        for sw in (self.close, self.high, self.gpu):
            sw.pack(anchor="w", padx=14, pady=8)
        self.icon_alt = ctk.CTkSwitch(f, text="Ícone alternativo (a arte no lugar do creeper)",
                                      progress_color=ACCENT)
        self.native = ctk.CTkSwitch(f, text="Usar a moldura padrão do Windows (reinicie o "
                                            "launcher)", progress_color=ACCENT)
        for sw in (self.icon_alt, self.native):
            if sw is self.native and util.os_name() != "windows":
                continue                      # moldura própria só existe no Windows
            sw.pack(anchor="w", padx=14, pady=8)

        h = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        h.pack(fill="x", padx=24, pady=6)
        h.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(h, text="Horizon (horizon-launcher.exe)").grid(row=0, column=0, padx=14,
                                                                    pady=12, sticky="w")
        self.hpath = ctk.CTkEntry(h, height=34)
        self.hpath.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(h, text="Procurar", width=90, fg_color=CARD, border_width=1,
                      command=self._browse).grid(row=0, column=2, padx=8)
        ctk.CTkButton(h, text="Baixar Horizon", width=120, fg_color=ACCENT,
                      command=lambda: webbrowser.open(horizon.INSTALL_PAGE)).grid(
            row=0, column=3, padx=(0, 14))

        mc = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14)
        mc.pack(fill="x", padx=24, pady=6)
        mc.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(mc, text="Pasta do Minecraft (.minecraft)").grid(row=0, column=0, padx=14,
                                                                     pady=12, sticky="w")
        self.mcdir = ctk.CTkEntry(mc, height=34)
        self.mcdir.grid(row=0, column=1, sticky="ew")
        ctk.CTkButton(mc, text="Procurar", width=90, fg_color=CARD, border_width=1,
                      command=self._browse_mc).grid(row=0, column=2, padx=(8, 14))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=14)
        ctk.CTkButton(row, text="Salvar", fg_color=ACCENT, hover_color=ACCENT_H,
                      command=self.save).pack(side="left")
        ctk.CTkButton(row, text="📁 Abrir pasta de dados", fg_color=CARD,
                      command=lambda: open_folder(util.DATA)).pack(side="left", padx=10)
        ctk.CTkLabel(self, text=f"{util.APP_TITLE} {util.APP_VERSION} • dados em {util.DATA}",
                     text_color=MUTED).pack(side="bottom", pady=10)
        self._load()

    def _load(self):
        """Põe na tela o que está gravado (outras telas também mudam, ex.: Otimizar PC)."""
        st = auth.settings()
        for sw, key, default in ((self.close, "close_on_launch", True),
                                 (self.high, "high_priority", True), (self.gpu, "auto_gpu", True),
                                 (self.icon_alt, "icon_alt", False),
                                 (self.native, "native_frame", False)):
            (sw.select if st.get(key, default) else sw.deselect)()
        self.mcdir.delete(0, "end")
        self.mcdir.insert(0, util.minecraft_dir())

    def on_show(self):
        self._load()
        self.hpath.delete(0, "end")
        self.hpath.insert(0, horizon.find_exe() or "")

    def _browse(self):
        p = filedialog.askopenfilename(filetypes=[("Programa", "*.exe"), ("Todos", "*.*")])
        if p:
            self.hpath.delete(0, "end")
            self.hpath.insert(0, p)

    def _browse_mc(self):
        p = filedialog.askdirectory(initialdir=util.minecraft_dir())
        if p:
            self.mcdir.delete(0, "end")
            self.mcdir.insert(0, os.path.normpath(p))

    def _lang_changed(self, name):
        code = next(k for k, v in self.lang_names.items() if v == name)
        st = auth.settings()
        if (st.get("language") or "auto") == code:
            return
        st["language"] = code
        auth.save_settings(st)
        new = i18n.system_lang() if code == "auto" else code
        msg = {"pt": "Reiniciar o launcher agora para trocar o idioma?",
               "en": "Restart the launcher now to change the language?",
               "es": "¿Reiniciar el launcher ahora para cambiar el idioma?"}[new]
        if messagebox.askyesno("🌐", msg, parent=self):
            self.app.restart_after_close = True     # main() abre de novo depois de fechar
            self.app.on_close()

    def save(self):
        st = auth.settings()
        mcd = self.mcdir.get().strip()
        if mcd and not os.path.isdir(mcd) and os.path.normcase(mcd) != os.path.normcase(
                util.default_minecraft_dir()):
            messagebox.showwarning("Configurações", f"Esta pasta não existe:\n{mcd}\n\nEscolha a "
                                                    "sua .minecraft ou deixe em branco para usar "
                                                    "a padrão.", parent=self)
            return
        st["minecraft_dir"] = "" if not mcd or os.path.normcase(mcd) == os.path.normcase(
            util.default_minecraft_dir()) else mcd
        st["close_on_launch"] = bool(self.close.get())
        st["high_priority"] = bool(self.high.get())
        st["auto_gpu"] = bool(self.gpu.get())
        st["icon_alt"] = bool(self.icon_alt.get())
        st["native_frame"] = bool(self.native.get())
        st["horizon_path"] = self.hpath.get().strip()
        auth.save_settings(st)
        _with_icon(self.app)
        self.app.status.configure(text="Configurações salvas")


# ====================================================================== Minecraft: Java
class PlayBar(ctk.CTkFrame):
    """Barra de baixo: acesso rápido às instâncias, JOGAR, console e conta (como no oficial)."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=PANEL, corner_radius=0, height=84)
        self.app = app
        self.grid_propagate(False)
        self.grid_columnconfigure(3, weight=1)
        self.names = []
        self.pick = ctk.CTkOptionMenu(self, values=["—"], width=300, height=52,
                                      font=("Segoe UI", 14, "bold"), fg_color=CARD,
                                      button_color=CARD_H, button_hover_color=ACCENT,
                                      dropdown_font=("Segoe UI", 13), command=self._picked)
        self.pick.grid(row=0, column=0, padx=(18, 10), pady=16)
        self.play_btn = ctk.CTkButton(self, text="▶  JOGAR", width=240, height=56,
                                      fg_color=GOLD, hover_color=GREEN_H, text_color=GOLD_TXT,
                                      font=("Segoe UI Black", 20), command=self._play)
        self.play_btn.grid(row=0, column=1, padx=6)
        ctk.CTkButton(self, text="🖥", width=52, height=52, fg_color=CARD, hover_color=CARD_H,
                      font=("Segoe UI Emoji", 20), command=self._console).grid(row=0, column=2,
                                                                                padx=6)
        self.who = ctk.CTkLabel(self, text="", text_color=MUTED, font=("Segoe UI", 13),
                                cursor="hand2")
        self.who.grid(row=0, column=4, padx=18, sticky="e")
        self.who.bind("<Button-1>", lambda e: app.show("AccountsPage"))

    def refresh(self):
        items = instances.list_instances()
        self.cfgs = {}
        labels = []
        for c in items:
            ver = "Horizon" if c.get("loader") == "horizon" else c.get("mc_version", "")
            lab = f"{c['name']}  ·  {ver}"
            self.cfgs[lab] = c
            labels.append(lab)
        cur = auth.settings().get("last_pick")
        self.pick.configure(values=labels or ["Nenhuma instância"])
        choice = next((l for l in labels if self.cfgs[l]["name"] == cur), labels[0] if labels
                      else "Nenhuma instância")
        self.pick.set(choice)
        self._update_btn()
        a = auth.selected()
        self.who.configure(text=(f"👤 {a['name']}" + ("  ✔ Microsoft" if auth.is_premium(a) else
                                                      "  (offline)")) if a else
                           "👤 Entrar na conta")

    def _picked(self, lab):
        c = self.cfgs.get(lab)
        if c:
            st = auth.settings()
            st["last_pick"] = c["name"]
            auth.save_settings(st)
        self._update_btn()

    def current(self):
        return self.cfgs.get(self.pick.get()) if hasattr(self, "cfgs") else None

    def _update_btn(self):
        c = self.current()
        running = c and c["name"] in self.app.running
        self.play_btn.configure(text="RODANDO…" if running else "▶  JOGAR",
                                state="disabled" if running or not c else "normal")

    def _play(self):
        c = self.current()
        if not c:
            NewInstanceDialog(self.app, self.app.pages["InstancesPage"])
            return
        self.app.play(c)

    def _console(self):
        c = self.current()
        if c:
            w = ConsoleWindow(self.app, c["name"])
            i18n.raw(w.text)              # linhas do jogo aparecem como o jogo escreveu
            if self.app.game_logs.get(c["name"]):
                w._redraw()


class MinecraftPage(ctk.CTkFrame):
    TABS = ("Jogar", "Instâncias", "Notas de versão")

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(12, 0))
        ctk.CTkLabel(head, text="MINECRAFT: JAVA EDITION", font=("Segoe UI", 10, "bold"),
                     text_color=MUTED).pack(anchor="w")
        self.tabbar = ctk.CTkFrame(head, fg_color="transparent")
        self.tabbar.pack(anchor="w", pady=(2, 0))
        self.tab_btns = {}
        for t in self.TABS:
            b = ctk.CTkButton(self.tabbar, text=t, width=10, height=34, corner_radius=0,
                              fg_color="transparent", hover_color=CARD,
                              font=("Segoe UI", 15, "bold"), command=lambda t=t: self.select(t))
            b.pack(side="left", padx=(0, 6))
            self.tab_btns[t] = b
        self.underline = ctk.CTkFrame(head, height=3, fg_color=FRAME_RED)
        self.body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.body.grid(row=1, column=0, sticky="nsew")
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(0, weight=1)
        self.views = {"Jogar": PlayView(self.body, app),
                      "Instâncias": InstancesPage(self.body, app),
                      "Notas de versão": NotesView(self.body, app)}
        for v in self.views.values():
            v.grid(row=0, column=0, sticky="nsew")
        app.pages["InstancesPage"] = self.views["Instâncias"]
        app.pages["PlayView"] = self.views["Jogar"]
        self.playbar = PlayBar(self, app)
        self.playbar.grid(row=2, column=0, sticky="ew")
        self.current = "Jogar"

    def select(self, tab):
        self.current = tab
        for t, b in self.tab_btns.items():
            b.configure(text_color=GOLD if t == tab else CREAM)
        b = self.tab_btns[tab]
        self.update_idletasks()
        self.underline.place(in_=b, relx=0, rely=1.0, relwidth=1, anchor="sw")
        theme.only(self.views, tab)
        v = self.views[tab]
        if isinstance(v, NotesView) and not self.app.busy and not v.side.winfo_children():
            v.loaded = False              # a última tentativa foi recusada ou falhou
        if hasattr(v, "on_show"):
            v.on_show()
        elif hasattr(v, "refresh"):
            v.refresh()
        self.playbar.refresh()

    def on_show(self):
        self.select(self.current)


class PlayView(ctk.CTkFrame):
    """Aba Jogar: arte grande e as últimas novidades do Minecraft."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.loaded = False
        sc = ctk.CTkScrollableFrame(self, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        self.sc = sc
        ban = image("banner.png", (960, 297))
        if ban:
            ctk.CTkLabel(sc, text="", image=ban).pack(padx=16, pady=(10, 8))
        ctk.CTkLabel(sc, text="Novidades do Minecraft", font=("Segoe UI", 16, "bold"),
                     text_color=GOLD).pack(anchor="w", padx=22, pady=(6, 4))
        self.cards = ctk.CTkFrame(sc, fg_color="transparent")
        self.cards.pack(fill="x", padx=16)
        for i in range(3):
            self.cards.grid_columnconfigure(i, weight=1)

    def on_show(self):
        if self.loaded:
            return
        self.loaded = True
        from ui import news

        def done(entries):
            for w in self.cards.winfo_children():
                w.destroy()
            for i, e in enumerate(entries[:3]):
                c = ctk.CTkFrame(self.cards, fg_color=CARD, corner_radius=12)
                c.grid(row=0, column=i, sticky="nsew", padx=6, pady=4)
                ctk.CTkLabel(c, text=("SNAPSHOT" if e.get("type") == "snapshot" else "VERSÃO") +
                             "  •  " + e.get("date", "")[:10], text_color=ACCENT,
                             font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
                ctk.CTkLabel(c, text=e.get("title", ""), font=("Segoe UI", 14, "bold"),
                             wraplength=270, justify="left", anchor="w").pack(anchor="w", padx=12)
                ctk.CTkLabel(c, text=(e.get("shortText") or "")[:150] + "…", text_color=MUTED,
                             wraplength=270, justify="left", anchor="w").pack(anchor="w", padx=12)
                ctk.CTkButton(c, text="Ler notas", width=90, fg_color=PANEL, hover_color=CARD_H,
                              command=lambda e=e: self._open(e)).pack(anchor="w", padx=12,
                                                                    pady=10)
        self.app.bg(news.fetch_notes, done, lambda _e: setattr(self, "loaded", False))

    def _open(self, entry):
        mp = self.app.pages["MinecraftPage"]
        mp.select("Notas de versão")
        mp.views["Notas de versão"].show(entry)


# ====================================================================== Ajustes
class AjustesPage(ctk.CTkFrame):
    TABS = ("Otimizar Minecraft", "Otimizar PC", "Configurações")

    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.seg = ctk.CTkSegmentedButton(self, values=list(self.TABS), height=36,
                                          font=("Segoe UI", 14, "bold"), command=self.select)
        self.seg.grid(row=0, column=0, sticky="w", padx=22, pady=(16, 0))
        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)
        self.views = {"Otimizar Minecraft": BoostPage(body, app),
                      "Otimizar PC": OptimizePage(body, app),
                      "Configurações": SettingsPage(body, app)}
        for v in self.views.values():
            v.grid(row=0, column=0, sticky="nsew")
        app.pages["OptimizePage"] = self.views["Otimizar PC"]
        app.pages["SettingsPage"] = self.views["Configurações"]
        app.pages["BoostPage"] = self.views["Otimizar Minecraft"]
        self.current = "Otimizar Minecraft"

    def select(self, tab):
        self.current = tab
        self.seg.set(tab)
        v = self.views[tab]
        theme.only(self.views, tab)
        if hasattr(v, "on_show"):
            v.on_show()

    def on_show(self):
        self.select(self.current)


# ====================================================================== Início
class HomePage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.inner = ctk.CTkScrollableFrame(self, fg_color=BG, corner_radius=0)
        self.inner.pack(fill="both", expand=True)
        self.inner.grid_columnconfigure(0, weight=1)
        ban = image("banner.png", (920, 284))
        if ban:
            ctk.CTkLabel(self.inner, text="", image=ban).grid(row=0, column=0, padx=20, pady=(18, 8))
        self.hello = ctk.CTkLabel(self.inner, text="", font=("Segoe UI", 24, "bold"), text_color=CREAM)
        self.hello.grid(row=1, column=0, sticky="w", padx=28, pady=(6, 0))
        self.sub = ctk.CTkLabel(self.inner, text="", text_color=MUTED)
        self.sub.grid(row=2, column=0, sticky="w", padx=28)
        self.cont = ctk.CTkFrame(self.inner, fg_color=CARD, corner_radius=16, border_width=1,
                                 border_color="#4a2a2e")
        self.cont.grid(row=3, column=0, sticky="ew", padx=24, pady=14)
        acts = ctk.CTkFrame(self.inner, fg_color="transparent")
        acts.grid(row=4, column=0, sticky="ew", padx=24)
        for i in range(4):
            acts.grid_columnconfigure(i, weight=1)
        items = [("＋", "Nova instância", "qualquer versão",
                  lambda: (self.app.show("InstancesPage"),
                           NewInstanceDialog(self.app, self.app.pages["InstancesPage"]))),
                 ("⬇", "Meu Minecraft", "versões e mundos da .minecraft",
                  lambda: (self.app.show("InstancesPage"),
                           ImportMinecraftDialog(self.app, self.app.pages["InstancesPage"]))),
                 ("🖧", "Criar servidor", "jogue com os amigos", lambda: self.app.show(
                     "ServersPage")),
                 ("❓", "Ajuda", "guia e problemas comuns", lambda: self.app.show("HelpPage"))]
        for i, (ico, title, desc, cmd) in enumerate(items):
            b = ctk.CTkButton(acts, text=f"{ico}  {title}\n{desc}", height=64, corner_radius=14,
                              fg_color=CARD, hover_color=CARD_H, text_color=CREAM,
                              font=("Segoe UI", 13), command=cmd)
            b.grid(row=0, column=i, sticky="ew", padx=4)
        self.stats = ctk.CTkLabel(self.inner, text="", text_color=MUTED)
        self.stats.grid(row=5, column=0, sticky="w", padx=28, pady=(14, 20))

    def on_show(self):
        acc = auth.selected()
        nick = acc["name"] if acc else "jogador"
        self.hello.configure(text=f"Olá, {nick}!")
        self.sub.configure(text="Entre o caos e a luz, escolha o seu mundo." if acc else
                           "Comece adicionando o seu nick em Contas.")
        for w in self.cont.winfo_children():
            w.destroy()
        items = instances.list_instances()
        self.cont.grid_columnconfigure(1, weight=1)
        if not items:
            ctk.CTkLabel(self.cont, text="Nenhuma instância ainda", font=("Segoe UI", 17, "bold"),
                         text_color=CREAM).grid(row=0, column=1, sticky="w", padx=18, pady=(16, 0))
            ctk.CTkLabel(self.cont, text="Crie uma nova ou traga as versões do seu Minecraft.",
                         text_color=MUTED).grid(row=1, column=1, sticky="w", padx=18, pady=(0, 16))
            ctk.CTkButton(self.cont, text="Usar o meu Minecraft", height=44, fg_color=GOLD,
                          hover_color=GREEN_H, text_color=GOLD_TXT, font=("Segoe UI", 14, "bold"),
                          command=lambda: ImportMinecraftDialog(
                              self.app, self.app.pages["InstancesPage"])).grid(
                row=0, column=2, rowspan=2, padx=18)
        else:
            cfg = items[0]
            eng = cfg.get("loader", "vanilla")
            ctk.CTkLabel(self.cont, text=LOADER_ICONS.get(eng, "⛏"), font=("Segoe UI Emoji", 34),
                         width=70).grid(row=0, column=0, rowspan=2, padx=(14, 0), pady=14)
            ctk.CTkLabel(self.cont, text="CONTINUAR JOGANDO", font=("Segoe UI", 10, "bold"),
                         text_color=GOLD).grid(row=0, column=1, sticky="sw", pady=(16, 0))
            ver = "Horizon" if eng == "horizon" else (
                f"{cfg.get('mc_version', '')} · {LOADER_NAMES.get(eng, eng.title())}")
            ctk.CTkLabel(self.cont, text=f"{cfg['name']}   ·   {ver}",
                         font=("Segoe UI", 18, "bold"), text_color=CREAM).grid(
                row=1, column=1, sticky="nw", pady=(0, 16))
            running = cfg["name"] in self.app.running
            ctk.CTkButton(self.cont, text="Outras", width=90, height=44, fg_color=PANEL,
                          hover_color=BG, command=lambda: self.app.show("InstancesPage")).grid(
                row=0, column=2, rowspan=2, padx=6)
            ctk.CTkButton(self.cont, text="RODANDO" if running else "▶  JOGAR", width=160,
                          height=48, fg_color=MUTED if running else GOLD, hover_color=GREEN_H,
                          text_color=GOLD_TXT, font=("Segoe UI", 17, "bold"),
                          state="disabled" if running else "normal",
                          command=lambda: self.app.play(cfg)).grid(row=0, column=3, rowspan=2,
                                                                  padx=(6, 18))
        total = sum(c.get("play_seconds", 0) for c in items)
        self.stats.configure(text=f"{len(items)} instância(s)   •   {fmt_time(total)} jogados   •   "
                                  f"{util.APP_TITLE} {util.APP_VERSION}")


# ====================================================================== Ajuda
HELP = [
    ("🚀 Primeiros passos", [
        "Em Contas, digite o seu nick e clique em Adicionar (conta offline: singleplayer e LAN).",
        "Em Instâncias, clique em ＋ Nova instância, escolha o motor e a versão e depois em JOGAR.",
        "Já tem Minecraft? Use ⬇ Importar do Minecraft para jogar as versões, mundos e mods de lá.",
        "Rode uma vez Otimizar PC → Aplicar otimizações (Windows e Linux; dá para desfazer em "
        "Restaurar padrões).",
    ]),
    ("👤 Contas", [
        "Offline: só o nick. Funciona em singleplayer, LAN e servidores sem verificação de conta.",
        "Conta Microsoft original (skin, servidores premium, Realms): em Contas, clique em \"Entrar "
        "com Microsoft\" e cole o código no site que abrir. Vale para todas as instâncias. O login "
        "é feito pelo Horizon, que precisa estar instalado.",
        "O launcher nunca pede nem guarda a sua senha: o login é feito no site da Microsoft.",
    ]),
    ("🗂 Usar o meu Minecraft", [
        "⬇ Importar do Minecraft lista os perfis do launcher oficial e todas as versões da "
        ".minecraft (vanilla, snapshots, Fabric, Forge, NeoForge, OptiFine).",
        "Marcado \"Jogar na pasta .minecraft\": usa os mesmos mundos, mods e configs do oficial.",
        "A pasta mods é uma só para todas as versões, como no launcher oficial: mods de uma versão "
        "podem não abrir em outra. Nesse caso, importe com pasta separada.",
        "Remover uma instância daqui NUNCA apaga a sua .minecraft.",
    ]),
    ("🧩 Mods e Packs", [
        "Em Mods e Packs, escolha a instância, busque e clique em Instalar: as dependências "
        "(ex.: Fabric API) vêm junto.",
        "No ⚙ da instância → Mods você liga/desliga cada mod. Remover manda o arquivo para "
        "dados/lixeira (dá para recuperar).",
        "🚀 Pacote FPS: Sodium, Lithium, FerriteCore, EntityCulling e outros, em 1 clique (Fabric).",
    ]),
    ("⚡ Mais FPS", [
        "Notebook: jogue na tomada e aplique \"Usar a placa de vídeo dedicada\" em Otimizar PC.",
        "Fabric + Pacote FPS rende muito mais que o vanilla. Distância de renderização 8–12 basta.",
        "RAM: 3–4 GB é o ideal com mods leves. Mais RAM não dá mais FPS. Ajuste no ⚙ da instância.",
        "Atualize o driver de vídeo (NVIDIA App, AMD Adrenalin ou Intel).",
    ]),
    ("🛠 Problemas comuns", [
        "O jogo fecha ao abrir: o launcher oferece abrir o log. Quase sempre é um mod incompatível: "
        "desligue-o no ⚙ → Mods.",
        "\"O Windows protegeu o computador\": o launcher não tem assinatura digital paga. Clique em "
        "Mais informações → Executar assim mesmo (só se você recebeu de alguém de confiança).",
        "Sem internet: a primeira vez de cada versão precisa baixar o jogo; depois abre offline.",
        "Login Microsoft não vai: confira a data/hora do PC e tente de novo em Contas.",
        "Erro do launcher: ele grava dados/erro.txt. Mande esse arquivo para quem te ajuda.",
    ]),
    ("📁 Onde ficam as coisas", [
        "Instâncias, Java e arquivos do jogo ficam na pasta de dados (botão abaixo).",
        {"windows": "Desinstalar (versão instalada): Configurações do Windows → Aplicativos → "
                    "Chaortic Launcher. Ele pergunta antes de apagar os seus mundos.",
         "osx": "Desinstalar no Mac: rode no Terminal \"~/Applications/Chaortic Launcher.app/"
                "Contents/MacOS/chaortic-launcher\" --desinstalar. Ele pergunta antes de apagar "
                "os seus mundos.",
         "linux": "Desinstalar no Linux: rode chaortic-launcher --desinstalar. Ele pergunta "
                  "antes de apagar os seus mundos."}[util.os_name()],
    ]),
]


class HelpPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self.app = app
        self.inner = ctk.CTkScrollableFrame(self, fg_color=BG, corner_radius=0)
        self.inner.pack(fill="both", expand=True)
        self.inner.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(self.inner, fg_color=CARD, corner_radius=16)
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 10))
        head.grid_columnconfigure(1, weight=1)
        pic = image("ajuda.png", (96, 96))
        if pic:
            ctk.CTkLabel(head, text="", image=pic).grid(row=0, column=0, rowspan=2, padx=16,
                                                       pady=14)
        ctk.CTkLabel(head, text="Precisa de ajuda?", font=("Segoe UI", 24, "bold"),
                     text_color=GOLD).grid(row=0, column=1, sticky="sw")
        ctk.CTkLabel(head, text="Clique num tópico para abrir. Se nada resolver, use os botões no "
                                "fim da página e mande as informações para quem te ajuda.",
                     text_color=MUTED, wraplength=620, justify="left").grid(
            row=1, column=1, sticky="nw", pady=(0, 14))
        self.boxes = []
        for i, (title, lines) in enumerate(HELP):
            self._section(i + 1, title, lines, open_=(i == 0))
        tools = ctk.CTkFrame(self.inner, fg_color="transparent")
        tools.grid(row=len(HELP) + 1, column=0, sticky="w", padx=20, pady=(10, 24))
        ctk.CTkButton(tools, text="📁 Abrir pasta de dados", fg_color=CARD, hover_color=CARD_H,
                      command=lambda: open_folder(util.DATA)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(tools, text="📄 Abrir último log do jogo", fg_color=CARD,
                      hover_color=CARD_H, command=self._last_log).pack(side="left", padx=8)
        ctk.CTkButton(tools, text="📋 Copiar informações do sistema", fg_color=ACCENT,
                      command=self._copy_info).pack(side="left", padx=8)

    def _section(self, row, title, lines, open_=False):
        box = ctk.CTkFrame(self.inner, fg_color=CARD, corner_radius=12)
        box.grid(row=row, column=0, sticky="ew", padx=20, pady=4)
        box.grid_columnconfigure(0, weight=1)
        body = ctk.CTkLabel(box, text="\n".join("•  " + l for l in lines), justify="left",
                            anchor="w", wraplength=820, text_color=CREAM, font=("Segoe UI", 13))
        state = {"open": open_}

        def toggle():
            state["open"] = not state["open"]
            btn.configure(text=("▾  " if state["open"] else "▸  ") + title)
            if state["open"]:
                body.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 14))
            else:
                body.grid_forget()

        btn = ctk.CTkButton(box, text=("▸  ") + title, anchor="w", height=42,
                            fg_color="transparent", hover_color=CARD_H, text_color=GOLD,
                            font=("Segoe UI", 15, "bold"), command=toggle)
        btn.grid(row=0, column=0, sticky="ew", padx=6, pady=4)
        state["open"] = not open_
        toggle()

    def _last_log(self):
        items = [c for c in instances.list_instances() if c.get("last_played")]
        if not items:
            messagebox.showinfo("Log", "Nenhum jogo foi aberto ainda.")
            return
        path = os.path.join(util.INSTANCES, items[0]["name"], "ultimo_log.txt")
        if os.path.isfile(path):
            if util.os_name() == "windows":
                os.startfile(path)  # noqa
            else:
                open_folder(os.path.dirname(path))
        else:
            messagebox.showinfo("Log", "Essa instância ainda não tem log.")

    def _copy_info(self):
        import platform
        lines = [f"{util.APP_TITLE} {util.APP_VERSION}",
                 f"Sistema: {platform.platform()} ({util.os_arch()})",
                 f"RAM: {util.total_ram_mb() // 1024} GB",
                 f"Python: {platform.python_version()}",
                 f"Horizon: {'sim' if horizon.find_exe() else 'não'}",
                 f"Instâncias: " + ", ".join(f"{c['name']} [{c.get('loader')} "
                                            f"{c.get('version_id') or c.get('mc_version')}]"
                                            for c in instances.list_instances()[:10])]
        err = os.path.join(util.DATA, "erro.txt")
        if os.path.isfile(err):
            with open(err, encoding="utf-8", errors="replace") as f:
                lines.append("Último erro:\n" + f.read()[-1500:])
        self.clipboard_clear()
        self.clipboard_append("\n".join(lines))
        messagebox.showinfo("Copiado", "Informações copiadas (sem senhas nem contas).\n"
                                       "Cole numa mensagem com Ctrl+V.")


def main():
    if "--desinstalar" in sys.argv:
        from core import instalacao
        instalacao.run_uninstaller()
        return
    if "--mundo" in sys.argv:                 # desenho do mapa, sem janela
        from core import worldmap
        worldmap.run(sys.argv[sys.argv.index("--mundo") + 1])
        return
    app = App()
    app.mainloop()
    if getattr(app, "restart_after_close", False):
        i18n.restart()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        util.log_error()
        raise
