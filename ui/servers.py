"""Tela de Servidores: criar, ligar/desligar, console, configurações, arquivos, mods e jogadores."""
import os
import shutil
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import customtkinter as ctk

from core import i18n, modrinth, server, util

from . import theme as T
from .nbt_view import NbtEditor

TEXT_EXT = {".properties", ".json", ".json5", ".yml", ".yaml", ".toml", ".txt", ".cfg",
            ".conf", ".ini", ".log", ".mcmeta", ".csv", ".md", ".sk", ".js", ".properties"}
NBT_EXT = {".dat", ".dat_old", ".nbt", ".schematic", ".litematic"}
DIFFS = {"peaceful": "Pacífico", "easy": "Fácil", "normal": "Normal", "hard": "Difícil"}
MODES = {"survival": "Sobrevivência", "creative": "Criativo", "adventure": "Aventura",
         "spectator": "Espectador"}


class ServersPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.view = None
        self.listing = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.listing.pack(fill="both", expand=True)
        top = ctk.CTkFrame(self.listing, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(20, 6))
        ctk.CTkLabel(top, text="Servidores", font=("Segoe UI", 24, "bold")).pack(side="left")
        ctk.CTkButton(top, text="＋ Criar servidor", height=38, font=("Segoe UI", 14, "bold"),
                      command=lambda: CreateServerDialog(self.app, self)).pack(side="right")
        ctk.CTkButton(top, text="📁 Pasta", width=90, height=38, fg_color=T.CARD,
                      hover_color=T.CARD_H, command=lambda: T.open_path(server.SERVERS)).pack(
            side="right", padx=8)
        from .network_ui import E4mcDialog, JoinDialog
        ctk.CTkButton(top, text="🌍 Abrir meu mundo", height=38, fg_color=T.CARD,
                      hover_color=T.CARD_H, command=lambda: E4mcDialog(self.app)).pack(
            side="right")
        ctk.CTkButton(top, text="🔗 Entrar com código", height=38, fg_color=T.GOLD,
                      text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                      command=lambda: JoinDialog(self.app)).pack(side="right", padx=8)
        ctk.CTkLabel(self.listing, text="Rode um servidor neste PC para jogar com os amigos. "
                     "Paper é o mais rápido; Fabric aceita mods. Tudo fica dentro do launcher.",
                     text_color=T.MUTED, anchor="w").pack(fill="x", padx=26)
        self.list = ctk.CTkScrollableFrame(self.listing, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=14, pady=10)

    def on_show(self):
        if self.view:
            self.view.on_show()
            return
        self.refresh()

    def refresh(self):
        for w in self.list.winfo_children():
            w.destroy()
        items = server.list_servers()
        if not items:
            box = ctk.CTkFrame(self.list, fg_color=T.CARD, corner_radius=16)
            box.pack(fill="x", padx=10, pady=10)
            ctk.CTkLabel(box, text="🖧", font=("Segoe UI Emoji", 40)).pack(pady=(20, 0))
            ctk.CTkLabel(box, text="Nenhum servidor ainda", font=("Segoe UI", 18, "bold")).pack()
            ctk.CTkLabel(box, text="Crie um em 1 minuto: o launcher baixa, otimiza e configura.",
                         text_color=T.MUTED).pack()
            ctk.CTkButton(box, text="Criar meu primeiro servidor", height=40,
                          command=lambda: CreateServerDialog(self.app, self)).pack(pady=18)
            return
        for cfg in items:
            self._card(cfg)

    def _card(self, cfg):
        run = self.app.servers.get(cfg["name"])
        on = bool(run and run.alive())
        c = ctk.CTkFrame(self.list, fg_color=T.CARD, corner_radius=14)
        c.pack(fill="x", padx=10, pady=6)
        c.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(c, text={"paper": "📜", "fabric": "🧵"}.get(cfg["kind"], "⛏"),
                     font=("Segoe UI Emoji", 28), width=56).grid(row=0, column=0, rowspan=2,
                                                                padx=(12, 0), pady=12)
        ctk.CTkLabel(c, text=cfg["name"], font=("Segoe UI", 17, "bold"), anchor="w").grid(
            row=0, column=1, sticky="sw", pady=(12, 0))
        state = ("🟢 ligado" + (f" • {len(run.players)} online" if run.ready else
                               " • iniciando…")) if on else "⚫ desligado"
        ctk.CTkLabel(c, text=f"{state}   •   {server.KINDS[cfg['kind']].split(' (')[0]} "
                             f"{cfg['mc_version']}   •   {cfg.get('ram_mb', 2048) // 1024} GB RAM",
                     text_color=T.MUTED, anchor="w").grid(row=1, column=1, sticky="nw",
                                                         pady=(0, 12))
        ctk.CTkButton(c, text="Abrir", width=90, height=40, fg_color=T.PANEL,
                      hover_color=T.BG, command=lambda: self.open(cfg["name"])).grid(
            row=0, column=2, rowspan=2, padx=6)
        ctk.CTkButton(c, text="■ Parar" if on else "▶ Ligar", width=120, height=40,
                      fg_color=T.ACCENT if on else T.GOLD,
                      hover_color=T.ACCENT_H if on else T.GREEN_H,
                      text_color=T.CREAM if on else T.GOLD_TXT, font=("Segoe UI", 14, "bold"),
                      command=lambda: (self.app.stop_server(cfg["name"]) if on else
                                       self.app.start_server(cfg))).grid(
            row=0, column=3, rowspan=2, padx=(6, 14))

    def open(self, name):
        cfg = server.get(name)
        if not cfg:
            return
        self.listing.pack_forget()
        self.view = ServerView(self, self.app, cfg)
        self.view.pack(fill="both", expand=True)

    def back(self):
        if self.view:
            self.view.close()
            self.view.destroy()
            self.view = None
        self.listing.pack(fill="both", expand=True)
        self.refresh()

    def server_state_changed(self, name):
        if self.view and self.view.cfg["name"] == name:
            self.view.update_state()
        elif not self.view:
            self.refresh()


def max_ram(total):
    """Limite do controle de memória, em passos de 512 MB."""
    return max(2048, min(16384, total - 2048)) // 512 * 512


# ====================================================================== criar
class CreateServerDialog(ctk.CTkToplevel):
    def __init__(self, app, page):
        super().__init__(app, fg_color=T.BG)
        self.app, self.page = app, page
        self.title("Criar servidor")
        self.geometry("560x660")
        self.transient(app)
        self.grab_set()
        ctk.CTkLabel(self, text="Novo servidor", font=("Segoe UI", 22, "bold")).pack(
            anchor="w", padx=24, pady=(20, 8))
        self.name = self._entry("Nome", "Ex.: Servidor dos amigos")
        ctk.CTkLabel(self, text="Tipo", text_color=T.MUTED).pack(anchor="w", padx=24,
                                                                 pady=(10, 2))
        self.kind = ctk.CTkOptionMenu(self, values=list(server.KINDS.values()),
                                      command=lambda _v: self._load_versions())
        self.kind.pack(fill="x", padx=24)
        ctk.CTkLabel(self, text="Versão do Minecraft", text_color=T.MUTED).pack(
            anchor="w", padx=24, pady=(10, 2))
        self.version = ctk.CTkComboBox(self, values=["carregando…"])
        self.version.pack(fill="x", padx=24)
        self.snap = ctk.CTkCheckBox(self, text="Mostrar snapshots/testes",
                                    command=self._load_versions)
        self.snap.pack(anchor="w", padx=24, pady=6)
        total = util.total_ram_mb()
        rec = 2048 if total < 8192 else 4096
        self.ram_lbl = ctk.CTkLabel(self, text="", text_color=T.MUTED)
        self.ram_lbl.pack(anchor="w", padx=24, pady=(8, 0))
        maxr = max_ram(total)
        self.ram = ctk.CTkSlider(self, from_=1024, to=maxr, number_of_steps=(maxr - 1024) // 512,
                                 command=self._ram)
        self.ram.set(rec)
        self.ram.pack(fill="x", padx=24)
        self._ram(rec)
        self.opt = ctk.CTkCheckBox(self, text="Otimizar (distâncias equilibradas e, no Fabric, "
                                              "Lithium/Krypton/FerriteCore)")
        self.opt.select()
        self.opt.pack(anchor="w", padx=24, pady=(12, 4))
        self.vanilla = ctk.CTkCheckBox(self, text="Paper: mecânicas 100% vanilla (duper de TNT, "
                                                  "quebrar bedrock, farms...) com plugins")
        self.vanilla.pack(anchor="w", padx=24, pady=4)
        eula = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=10)
        eula.pack(fill="x", padx=24, pady=10)
        self.eula = ctk.CTkCheckBox(eula, text="Li e aceito o EULA do Minecraft (obrigatório "
                                               "para ligar o servidor)")
        self.eula.pack(anchor="w", padx=12, pady=(10, 2))
        link = ctk.CTkLabel(eula, text="Abrir o EULA (aka.ms/MinecraftEULA)", text_color=T.GOLD,
                            cursor="hand2")
        link.pack(anchor="w", padx=44, pady=(0, 10))
        link.bind("<Button-1>", lambda e: webbrowser.open(server.EULA_URL))
        ctk.CTkButton(self, text="Criar servidor", height=44, fg_color=T.GOLD,
                      hover_color=T.GREEN_H, text_color=T.GOLD_TXT,
                      font=("Segoe UI", 15, "bold"), command=self.create).pack(
            fill="x", padx=24, pady=(10, 20))
        self._load_versions()

    def _entry(self, label, ph):
        ctk.CTkLabel(self, text=label, text_color=T.MUTED).pack(anchor="w", padx=24, pady=(6, 2))
        e = ctk.CTkEntry(self, placeholder_text=ph)
        e.pack(fill="x", padx=24)
        return e

    def _kind(self):
        return next(k for k, v in server.KINDS.items() if v == self.kind.get())

    def _ram(self, v):
        self.ram_lbl.configure(text=f"Memória do servidor: {int(v) / 1024:.1f} GB  "
                                    f"(2 GB até ~5 amigos; 4 GB com mods)")

    def _load_versions(self):
        kind, snaps = self._kind(), bool(self.snap.get())
        self.version.configure(values=["carregando…"])
        self.version.set("carregando…")

        def now():                    # não trocou o tipo enquanto carregava
            return self.winfo_exists() and (self._kind(), bool(self.snap.get())) == (kind, snaps)

        def done(vs):
            if now():
                vs = vs[:300] or ["(nenhuma)"]
                self.version.configure(values=vs)
                self.version.set(vs[0])
        self.app.bg(lambda: server.game_versions(kind, snaps), done,
                    lambda _e: now() and self.version.set("sem internet?"))

    def create(self):
        name = self.name.get().strip() or "Meu servidor"
        mc = self.version.get().strip()
        if not mc or mc.startswith("(") or mc.endswith(("…", "?")):
            messagebox.showwarning("Versão", "Escolha uma versão.", parent=self)
            return
        eula = bool(self.eula.get())
        if not eula and not messagebox.askyesno(
                "EULA", "Sem aceitar o EULA o servidor é criado mas não liga.\nCriar mesmo "
                        "assim? (dá para aceitar depois)", parent=self):
            return
        kind, ram, opt = self._kind(), round(self.ram.get() / 512) * 512, bool(self.opt.get())
        vanilla = bool(self.vanilla.get()) and kind == "paper"
        if self.app.warn_busy():
            return
        self.destroy()

        def done(cfg):
            if vanilla:
                cfg["paper_mode"] = "vanilla"
                server.save(cfg)
            self.page.refresh()
            self.page.open(cfg["name"])
        self.app.task(lambda: server.create(name, kind, mc, self.app.progress, ram, opt, eula),
                      done, "Não foi possível criar o servidor")


# ====================================================================== um servidor
class ServerView(ctk.CTkFrame):
    def __init__(self, page, app, cfg):
        super().__init__(page, fg_color=T.BG, corner_radius=0)
        self.page, self.app, self.cfg = page, app, cfg
        self._listener = None
        head = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=0)
        head.pack(fill="x")
        ctk.CTkButton(head, text="←", width=40, height=36, fg_color="transparent",
                      hover_color=T.CARD_H, font=("Segoe UI", 18),
                      command=page.back).pack(side="left", padx=(10, 4), pady=10)
        box = ctk.CTkFrame(head, fg_color="transparent")
        box.pack(side="left")
        ctk.CTkLabel(box, text=cfg["name"], font=("Segoe UI", 19, "bold"), anchor="w").pack(
            anchor="w")
        self.state_lbl = ctk.CTkLabel(box, text="", text_color=T.MUTED, anchor="w")
        self.state_lbl.pack(anchor="w")
        self.power = ctk.CTkButton(head, text="", width=130, height=40,
                                   font=("Segoe UI", 14, "bold"), command=self._power)
        self.power.pack(side="right", padx=14)
        self.addr = ctk.CTkButton(head, text="", height=36, fg_color=T.PANEL, hover_color=T.BG,
                                  command=self._copy_addr)
        self.addr.pack(side="right")
        tabs = ctk.CTkTabview(self, fg_color=T.PANEL, segmented_button_selected_color=T.ACCENT,
                              command=self._tab_changed)
        tabs.pack(fill="both", expand=True, padx=12, pady=10)
        self.tabs = tabs
        for name in ("Console", "Configurações", "Rede", "Arquivos",
                     "Plugins" if cfg["kind"] == "paper" else "Mods", "Jogadores"):
            tabs.add(name)
        self._build_console(tabs.tab("Console"))
        self._build_settings(tabs.tab("Configurações"))
        from .network_ui import NetTab
        self.net = NetTab(tabs.tab("Rede"), self)
        self.net.pack(fill="both", expand=True)
        self._build_files(tabs.tab("Arquivos"))
        self._build_addons(tabs.tab("Plugins" if cfg["kind"] == "paper" else "Mods"))
        self._build_players(tabs.tab("Jogadores"))
        self.update_state()
        self._tick()

    # ------------------------------------------------------------ estado
    def run(self):
        r = self.app.servers.get(self.cfg["name"])
        return r if r and r.alive() else None

    def update_state(self):
        r = self.run()
        from .network_ui import server_address
        a = server_address(self.cfg, r)
        icon = {"tunnel": "🛡", "open": "🌍"}.get(self.cfg.get("net_mode", "lan"), "🏠")
        self.addr.configure(text=f"{icon} {a}" if a else f"{icon} endereço: aba Rede")
        if r:
            self.state_lbl.configure(text=("🟢 ligado" if r.ready else "🟡 iniciando…") +
                                     f"   •   {len(r.players)} jogador(es) online   •   "
                                     f"{server.KINDS[self.cfg['kind']].split(' (')[0]} "
                                     f"{self.cfg['mc_version']}")
            self.power.configure(text="■ Parar", fg_color=T.ACCENT, hover_color=T.ACCENT_H,
                                 text_color=T.CREAM)
            self._attach()
        else:
            self.state_lbl.configure(text=f"⚫ desligado   •   "
                                          f"{server.KINDS[self.cfg['kind']].split(' (')[0]} "
                                          f"{self.cfg['mc_version']}")
            self.power.configure(text="▶ Ligar", fg_color=T.GOLD, hover_color=T.GREEN_H,
                                 text_color=T.GOLD_TXT)

    def _tick(self):
        if not self.winfo_exists():
            return
        if self.run():
            self.update_state()
        self.after(2000, self._tick)

    def _power(self):
        if self.run():
            self.app.stop_server(self.cfg["name"])
        else:
            if not server.eula_accepted(self.cfg["name"]):
                self.tabs.set("Configurações")
                messagebox.showinfo("EULA", "Marque \"aceito o EULA do Minecraft\" em "
                                            "Configurações e salve, depois ligue o servidor.")
                return
            self.app.start_server(self.cfg)

    def _copy_addr(self):
        from core import network
        from .network_ui import server_address
        a = server_address(self.cfg, self.run())
        if not a:
            self.tabs.set("Rede")
            self.net.refresh()
            return
        self.clipboard_clear()
        self.clipboard_append(network.make_code(self.cfg["name"], a))
        messagebox.showinfo("Convite copiado",
                            f"Copiei o código de convite.\n\nAmigos com o Chaortic: Servidores → "
                            f"Entrar com código.\nOutros launchers: Multijogador → Conexão direta "
                            f"→ {a}")

    def on_show(self):
        self.update_state()

    def close(self):
        r = self.app.servers.get(self.cfg["name"])
        if r and self._listener in r.listeners:
            r.listeners.remove(self._listener)

    def _tab_changed(self):
        t = self.tabs.get()
        if t == "Jogadores":
            self._load_players()
        elif t in ("Mods", "Plugins"):
            self._load_addons()
        elif t == "Arquivos":
            self._load_files()
        elif t == "Rede":
            self.net.refresh()
        elif t == "Configurações":
            self._load_settings()

    # ------------------------------------------------------------ console
    def _build_console(self, t):
        self.console = ctk.CTkTextbox(t, fg_color="#0c0402", text_color="#e8dccb",
                                      font=("Consolas", 12), wrap="none")
        self.console.pack(fill="both", expand=True, padx=4, pady=(4, 6))
        self.console.configure(state="disabled")
        i18n.raw(self.console)        # linhas do servidor aparecem como ele escreveu
        row = ctk.CTkFrame(t, fg_color="transparent")
        row.pack(fill="x", padx=4)
        self.cmd = ctk.CTkEntry(row, placeholder_text="Comando (ex.: op SeuNick, time set day)")
        self.cmd.pack(side="left", fill="x", expand=True)
        self.cmd.bind("<Return>", lambda e: self._send())
        ctk.CTkButton(row, text="Enviar", width=90, command=self._send).pack(side="left", padx=6)
        quick = ctk.CTkFrame(t, fg_color="transparent")
        quick.pack(fill="x", padx=4, pady=(6, 2))
        for label, c in (("💾 Salvar mundo", "save-all"), ("👥 Quem está on", "list"),
                         ("☀ Dia", "time set day"), ("🌤 Sem chuva", "weather clear"),
                         ("⏱ TPS/Desempenho", "tps" if self.cfg["kind"] == "paper" else
                          "debug start")):
            ctk.CTkButton(quick, text=label, width=10, fg_color=T.CARD, hover_color=T.CARD_H,
                          command=lambda c=c: self._send(c)).pack(side="left", padx=(0, 6))
        self._fill_console()

    def _fill_console(self):
        r = self.app.servers.get(self.cfg["name"])
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        if r:
            self.console.insert("end", "\n".join(r.lines[-1500:]) + "\n")
        else:
            self.console.insert("end", i18n.tr("O servidor está desligado. Clique em ▶ Ligar.\n"))
        self.console.see("end")
        self.console.configure(state="disabled")

    def _attach(self):
        r = self.app.servers.get(self.cfg["name"])
        if not r or self._listener in r.listeners:
            return
        self._fill_console()

        def listener(line):
            self.app.ui(self._append, line)
        self._listener = listener
        r.listeners.append(listener)

    def _append(self, line):
        if not self.winfo_exists():
            return
        if line is None:
            self.update_state()
            return
        self.console.configure(state="normal")
        self.console.insert("end", line + "\n")
        if int(self.console.index("end-1c").split(".")[0]) > 3000:
            self.console.delete("1.0", "500.0")
        self.console.see("end")
        self.console.configure(state="disabled")

    def _send(self, text=None):
        r = self.run()
        cmd = text if text is not None else self.cmd.get()
        if not r:
            messagebox.showinfo("Console", "Ligue o servidor primeiro.")
            return
        r.send(cmd)
        if text is None:
            self.cmd.delete(0, "end")

    # ------------------------------------------------------------ configurações
    def _build_settings(self, t):
        sc = ctk.CTkScrollableFrame(t, fg_color="transparent")
        sc.pack(fill="both", expand=True)
        sc.grid_columnconfigure(1, weight=1)
        self.fields, self.shown = {}, {}   # shown: o que estava gravado quando apareceu na tela
        row = [0]

        def lab(text, hint=None):
            ctk.CTkLabel(sc, text=text, anchor="w").grid(row=row[0], column=0, sticky="w",
                                                         padx=(8, 14), pady=5)
            if hint:
                ctk.CTkLabel(sc, text=hint, text_color=T.MUTED, anchor="w", wraplength=520,
                             justify="left").grid(row=row[0] + 1, column=1, sticky="w")

        def entry(key, text, default="", hint=None):
            lab(text, hint)
            e = ctk.CTkEntry(sc)
            e.grid(row=row[0], column=1, sticky="ew", padx=8)
            self.fields[key] = ("entry", e, default)
            row[0] += 2 if hint else 1

        def option(key, text, mapping, default):
            lab(text)
            o = ctk.CTkOptionMenu(sc, values=list(mapping.values()))
            o.grid(row=row[0], column=1, sticky="w", padx=8)
            self.fields[key] = ("option", o, default, mapping)
            row[0] += 1

        def switch(key, text, default, hint=None):
            lab(text, hint)
            s = ctk.CTkSwitch(sc, text="")
            s.grid(row=row[0], column=1, sticky="w", padx=8)
            self.fields[key] = ("switch", s, default)
            row[0] += 2 if hint else 1

        entry("motd", "Mensagem (MOTD)", "Servidor Chaortic")
        entry("max-players", "Máximo de jogadores", "10")
        option("difficulty", "Dificuldade", DIFFS, "easy")
        option("gamemode", "Modo de jogo", MODES, "survival")
        switch("pvp", "PvP", "true")
        switch("online-mode", "Só contas originais (online-mode)", "true",
               "Desligue só se algum amigo não tiver Minecraft original. Desligado, qualquer "
               "um entra com qualquer nick: use a lista branca.")
        switch("white-list", "Lista branca (só convidados)", "false")
        switch("allow-flight", "Permitir voo (evita kick em mods)", "false")
        entry("view-distance", "Distância de visão (chunks)", "10",
              "8–10 é o equilíbrio. Mais que 12 pesa muito no servidor.")
        entry("simulation-distance", "Distância de simulação", "8")
        entry("server-port", "Porta", "25565")
        entry("level-seed", "Semente do mundo", "", "Só vale antes do mundo ser criado.")
        entry("spawn-protection", "Proteção do spawn (blocos)", "0")
        lab("Memória (RAM)")
        self.ram_lbl = ctk.CTkLabel(sc, text="")
        self.ram_lbl.grid(row=row[0], column=1, sticky="w", padx=8)
        row[0] += 1
        total = util.total_ram_mb()
        maxr = max_ram(total)
        self.ram_mb = self.cfg.get("ram_mb", 2048)      # só muda se mexer no controle

        def ram(v):
            self.ram_mb = round(v / 512) * 512
            self.ram_lbl.configure(text=f"{self.ram_mb / 1024:.1f} GB")
        self.ram = ctk.CTkSlider(sc, from_=1024, to=maxr, number_of_steps=(maxr - 1024) // 512,
                                 command=ram)
        self.ram.set(min(self.ram_mb, maxr))
        self.ram_lbl.configure(text=f"{self.ram_mb / 1024:.1f} GB")
        self.ram.grid(row=row[0], column=1, sticky="ew", padx=8, pady=(0, 6))
        row[0] += 1
        if self.cfg["kind"] == "paper":
            self._paper_card(sc, row[0])
            row[0] += 1
        self.eula = ctk.CTkCheckBox(sc, text="Aceito o EULA do Minecraft (aka.ms/MinecraftEULA)")
        if server.eula_accepted(self.cfg["name"]):
            self.eula.select()
            self.eula.configure(state="disabled")
        self.eula.grid(row=row[0], column=0, columnspan=2, sticky="w", padx=8, pady=10)
        row[0] += 1
        btns = ctk.CTkFrame(sc, fg_color="transparent")
        btns.grid(row=row[0], column=0, columnspan=2, sticky="ew", padx=8, pady=(6, 12))
        ctk.CTkButton(btns, text="Salvar", width=130, fg_color=T.GOLD, hover_color=T.GREEN_H,
                      text_color=T.GOLD_TXT, command=self._save_settings).pack(side="left")
        ctk.CTkButton(btns, text="Editar server.properties completo", fg_color=T.CARD,
                      hover_color=T.CARD_H, command=lambda: TextEditor(
                          self, os.path.join(server.server_dir(self.cfg["name"]),
                                             "server.properties"),
                          on_saved=self._load_settings)).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="🗑 Excluir servidor", fg_color=T.RED, hover_color="#b3383c",
                      command=self._delete).pack(side="right")
        self._load_settings()

    def _field(self, key):
        """Valor que está na tela, como vai para o arquivo."""
        kind, w, _default, *more = self.fields[key]
        if kind == "entry":
            return w.get().strip()
        if kind == "option":
            return next(k for k, v in more[0].items() if v == w.get())
        return "true" if w.get() else "false"

    def _load_settings(self):
        """Mostra o que está no server.properties: a aba Rede, o editor completo e o próprio
        servidor também mudam. O que o usuário já mexeu aqui e não salvou fica."""
        p = server.read_properties(self.cfg["name"])
        for key, (kind, w, default, *more) in self.fields.items():
            if key in self.shown and self._field(key) != self.shown[key]:
                continue
            v = p.get(key, default)
            if kind == "entry":
                w.delete(0, "end")
                w.insert(0, v)
            elif kind == "option":
                w.set(more[0].get(v, more[0][default]))
            else:
                (w.select if v == "true" else w.deselect)()
            self.shown[key] = self._field(key)

    # ------------------------------------------------------------ Paper: vanilla / padrão
    def _paper_card(self, sc, r):
        from core import paperconf
        card = ctk.CTkFrame(sc, fg_color=T.CARD, corner_radius=12, border_width=1,
                            border_color=T.GOLD)
        card.grid(row=r, column=0, columnspan=2, sticky="ew", padx=8, pady=(10, 4))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(card, text="📝 pq vc usaria isso? ok mas vamos disponibilizar o vanilla "
                                "packet então", font=("Segoe UI", 13, "italic"),
                     text_color=T.GOLD).grid(row=0, column=0, columnspan=2, sticky="w", padx=14,
                                             pady=(10, 2))
        ctk.CTkLabel(card, text="O Paper muda algumas mecânicas para ficar mais leve e evitar "
                                "dupes. Escolha como ele deve se comportar:",
                     text_color=T.MUTED, wraplength=760, justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", padx=14)
        self.paper_mode = ctk.CTkSegmentedButton(
            card, values=["Vanilla com plugins", "Paper padrão"], height=34,
            selected_color=T.ACCENT, command=self._paper_mode_changed)
        self.paper_mode.set("Vanilla com plugins" if self.cfg.get("paper_mode") == "vanilla"
                            else "Paper padrão")
        self.paper_mode.grid(row=2, column=0, sticky="w", padx=14, pady=8)
        ctk.CTkButton(card, text="↺ Redefinir configs do Paper", fg_color=T.PANEL,
                      hover_color=T.CARD_H, command=self._paper_reset).grid(
            row=2, column=1, sticky="e", padx=14)
        self.paper_info = ctk.CTkLabel(card, text="", text_color=T.CREAM, wraplength=760,
                                       justify="left", anchor="w")
        self.paper_info.grid(row=3, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 12))
        self._paper_info()

    def _paper_info(self):
        from core import paperconf
        root = server.server_dir(self.cfg["name"])
        if self.cfg.get("paper_mode") == "vanilla":
            txt = ("Vanilla com plugins: TNT/tapete/trilho duper, quebrar bedrock e portal com "
                   "pistão, fio duper, farms e mobs longe dos jogadores, hoppers, TNT sem limite, "
                   "cristal do End, redstone VANILLA e geração de mundo vanilla. ")
            if not paperconf.generated(root):
                txt += "\n⏳ Vale a partir da 2ª vez que ligar (o Paper cria os arquivos na 1ª)."
            elif paperconf.is_vanilla(root):
                txt += "\n✔ Ativo."
            else:
                txt += "\n⏳ Aplica na próxima vez que ligar."
        else:
            txt = ("Paper padrão: mais leve, mas sem dupes de TNT/tapete/trilho, sem quebrar "
                   "bedrock e com mobs longe dos jogadores 'congelados'.")
        txt += ("\nObs.: algumas correções do Paper não têm opção para desligar. Para 100% "
                "vanilla use um servidor Fabric.")
        self.paper_info.configure(text=txt)

    def _paper_mode_changed(self, value):
        self.cfg["paper_mode"] = "vanilla" if value.startswith("Vanilla") else "paper"
        server.save(self.cfg)
        if self.cfg["paper_mode"] == "vanilla" and not self.run():
            from core import paperconf
            paperconf.apply_vanilla(server.server_dir(self.cfg["name"]))
        elif self.cfg["paper_mode"] == "paper":
            messagebox.showinfo("Paper padrão", "Para voltar tudo ao padrão do Paper use "
                                                "'Redefinir configs do Paper' (com o servidor "
                                                "parado).")
        self._paper_info()

    def _paper_reset(self):
        from core import paperconf
        if self.run():
            messagebox.showinfo("Paper", "Pare o servidor antes de redefinir.")
            return
        if not messagebox.askyesno("Redefinir configs do Paper",
                                   "As configurações do Paper (paper-global.yml e "
                                   "paper-world-defaults.yml) voltam ao padrão na próxima vez que "
                                   "ligar. No spigot.yml, só as que o modo vanilla muda.\nUma cópia fica em config/backup-<data>. O mundo não "
                                   "é tocado. Continuar?"):
            return
        dest = paperconf.reset_defaults(server.server_dir(self.cfg["name"]))
        self.cfg["paper_mode"] = "paper"
        server.save(self.cfg)
        self.paper_mode.set("Paper padrão")
        self._paper_info()
        messagebox.showinfo("Paper", f"Pronto. Cópia das antigas em:\n{dest}")

    def _save_settings(self):
        # só o que mudou aqui (ou ainda não está no arquivo): o resto pode ter sido mudado na
        # aba Rede ou à mão depois que esta tela abriu
        have = server.read_properties(self.cfg["name"])
        changes = {k: self._field(k) for k in self.fields
                   if k not in have or self._field(k) != self.shown[k]}
        for k in ("max-players", "view-distance", "simulation-distance", "server-port",
                  "spawn-protection"):
            if changes.get(k) and not changes[k].isdigit():
                messagebox.showwarning("Configurações", f"'{k}' precisa ser um número.")
                return
        if "server-port" in changes and not server.valid_port(changes["server-port"]):
            messagebox.showwarning("Porta", "Use um número entre 1024 e 65535.")
            return
        server.write_properties(self.cfg["name"], changes)
        self.shown.update(changes)
        self._load_settings()
        self.cfg["ram_mb"] = self.ram_mb
        server.save(self.cfg)
        if self.eula.get() and not server.eula_accepted(self.cfg["name"]):
            server.accept_eula(self.cfg["name"])
            self.eula.configure(state="disabled")
        self.update_state()
        messagebox.showinfo("Salvo", "Configurações salvas." +
                            ("\nReinicie o servidor para aplicar." if self.run() else ""))

    def _delete(self):
        if self.run() or self.cfg["name"] in self.app.starting:
            messagebox.showinfo("Excluir", "Pare o servidor antes de excluir.")
            return
        if not messagebox.askyesno("Excluir servidor",
                                   f"Excluir '{self.cfg['name']}' COM O MUNDO dele?\n\nA pasta "
                                   "vai para dados/lixeira (dá para recuperar de lá).",
                                   icon="warning", default="no"):
            return
        if not messagebox.askyesno("Tem certeza?", "O mundo do servidor sai da lista. Continuar?",
                                   icon="warning", default="no"):
            return
        try:
            dest = server.delete(self.cfg["name"])
        except OSError as e:
            messagebox.showerror("Excluir", "Não consegui excluir: algum arquivo está em uso "
                                            f"(jogo ou pasta aberta?). Nada foi apagado.\n\n{e}")
            return
        messagebox.showinfo("Excluído", f"Movido para:\n{dest}")
        self.page.back()

    # ------------------------------------------------------------ arquivos
    def _build_files(self, t):
        bar = ctk.CTkFrame(t, fg_color="transparent")
        bar.pack(fill="x", padx=4, pady=(4, 6))
        ctk.CTkButton(bar, text="📁 Abrir no Explorer", fg_color=T.CARD, hover_color=T.CARD_H,
                      command=lambda: T.open_path(server.server_dir(self.cfg["name"]))).pack(
            side="left")
        ctk.CTkButton(bar, text="⟳ Atualizar", fg_color=T.CARD, hover_color=T.CARD_H,
                      command=self._load_files).pack(side="left", padx=6)
        ctk.CTkLabel(bar, text="Clique duas vezes: texto abre no editor, .dat abre no editor NBT",
                     text_color=T.MUTED).pack(side="left", padx=10)
        box = tk.Frame(t, bg=T.PANEL)
        box.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.ftree = ttk.Treeview(box, style=T.tree_style(self), columns=("tam", "mod"),
                                  show="tree headings")
        self.ftree.heading("#0", text="Arquivo")
        self.ftree.heading("tam", text="Tamanho")
        self.ftree.heading("mod", text="Modificado")
        self.ftree.column("tam", width=90, stretch=False, anchor="e")
        self.ftree.column("mod", width=140, stretch=False)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.ftree.yview)
        self.ftree.configure(yscrollcommand=sb.set)
        self.ftree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.fpaths = {}
        self.ftree.bind("<<TreeviewOpen>>", lambda e: self._expand(self.ftree.focus()))
        self.ftree.bind("<Double-1>", lambda e: self._open_file())

    def _load_files(self):
        self.ftree.delete(*self.ftree.get_children())
        self.fpaths.clear()
        self._list_dir("", server.server_dir(self.cfg["name"]))

    def _list_dir(self, parent, path):
        try:
            names = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(
                os.path.join(path, n)), n.lower()))
        except OSError:
            return
        for n in names:
            full = os.path.join(path, n)
            isdir = os.path.isdir(full)
            try:
                st = os.stat(full)
            except OSError:
                continue
            iid = self.ftree.insert(parent, "end", text=("📁 " if isdir else "📄 ") + n,
                                    values=("" if isdir else T.human_size(st.st_size),
                                            time.strftime("%d/%m %H:%M",
                                                          time.localtime(st.st_mtime))))
            self.fpaths[iid] = full
            if isdir:
                self.ftree.insert(iid, "end", text="…")

    def _expand(self, iid):
        kids = self.ftree.get_children(iid)
        if len(kids) == 1 and kids[0] not in self.fpaths:
            self.ftree.delete(kids[0])
            self._list_dir(iid, self.fpaths[iid])

    def _open_file(self):
        path = self.fpaths.get(self.ftree.focus())
        if not path or os.path.isdir(path):
            return
        ext = os.path.splitext(path)[1].lower()
        busy = self._nbt_busy()
        if ext in NBT_EXT:
            NbtEditor(self, path, readonly_reason=self._nbt_busy)
        elif ext in TEXT_EXT or os.path.getsize(path) < 512 * 1024 and _looks_text(path):
            TextEditor(self, path, warn=None if ext in (".log",) else busy and
                       "O servidor está ligado: mudanças só valem depois de reiniciar.")
        else:
            T.open_path(os.path.dirname(path))

    def _nbt_busy(self):
        """Motivo para não salvar um .dat agora, ou None. Também vale enquanto ele liga."""
        if self.run() or self.cfg["name"] in self.app.starting:
            return "Pare o servidor para salvar: com ele ligado o arquivo seria sobrescrito."

    # ------------------------------------------------------------ mods / plugins
    def _build_addons(self, t):
        kind = self.cfg["kind"]
        if kind == "vanilla":
            ctk.CTkLabel(t, text="Servidor vanilla não aceita mods nem plugins.\nCrie um "
                                 "servidor Paper (plugins) ou Fabric (mods).",
                         text_color=T.MUTED).pack(pady=40)
            self.addon_list = None
            return
        bar = ctk.CTkFrame(t, fg_color="transparent")
        bar.pack(fill="x", padx=4, pady=4)
        self.addon_q = ctk.CTkEntry(bar, placeholder_text="Buscar " + (
            "plugins" if kind == "paper" else "mods de servidor") + " no Modrinth…")
        self.addon_q.pack(side="left", fill="x", expand=True)
        self.addon_q.bind("<Return>", lambda e: self._search_addons())
        ctk.CTkButton(bar, text="Buscar", width=90, command=self._search_addons).pack(
            side="left", padx=6)
        ctk.CTkButton(bar, text="📁", width=40, fg_color=T.CARD, hover_color=T.CARD_H,
                      command=lambda: T.open_path(server.addons_dir(self.cfg))).pack(side="left")
        self.addon_list = ctk.CTkScrollableFrame(t, fg_color="transparent")
        self.addon_list.pack(fill="both", expand=True)

    def _load_addons(self):
        if self.addon_list is None:
            return
        for w in self.addon_list.winfo_children():
            w.destroy()
        items = server.list_addons(self.cfg)
        ctk.CTkLabel(self.addon_list, text=f"Instalados ({len(items)})",
                     font=("Segoe UI", 14, "bold"), text_color=T.GOLD).pack(anchor="w", padx=6,
                                                                           pady=(4, 2))
        if not items:
            ctk.CTkLabel(self.addon_list, text="Nenhum ainda. Busque acima.",
                         text_color=T.MUTED).pack(anchor="w", padx=8)
        for a in items:
            r = ctk.CTkFrame(self.addon_list, fg_color=T.CARD, corner_radius=8)
            r.pack(fill="x", padx=4, pady=2)
            sw = ctk.CTkSwitch(r, text=a["file"].replace(".disabled", ""),
                               command=lambda f=a["file"]: self._toggle_addon(f))
            if a["enabled"]:
                sw.select()
            sw.pack(side="left", padx=10, pady=6)
            ctk.CTkLabel(r, text=f"{a['size_kb']} KB", text_color=T.MUTED).pack(side="right",
                                                                              padx=6)
            ctk.CTkButton(r, text="Remover", width=80, fg_color=T.PANEL, hover_color=T.RED,
                          command=lambda f=a["file"]: self._remove_addon(f)).pack(side="right")

    def _toggle_addon(self, f):
        self._change_addon(server.toggle_addon, f)

    def _change_addon(self, fn, f):
        try:
            fn(self.cfg, f)
        except OSError as e:
            messagebox.showwarning("Mods", "Não consegui mudar (o servidor está usando?):\n"
                                           f"{e}")
        self._load_addons()

    def _remove_addon(self, f):
        if not messagebox.askyesno("Remover", f"Remover {f}?\n(vai para dados/lixeira)"):
            return
        self._change_addon(server.remove_addon, f)

    def _search_addons(self):
        q = self.addon_q.get().strip()
        loader = server.addon_loader(self.cfg)
        ptype = "plugin" if self.cfg["kind"] == "paper" else "mod"

        def done(hits):
            if not self.winfo_exists():
                return
            self._load_addons()
            ctk.CTkLabel(self.addon_list, text=f"Resultados para “{q}”",
                         font=("Segoe UI", 14, "bold"), text_color=T.GOLD).pack(
                anchor="w", padx=6, pady=(12, 2))
            for h in hits:
                if self.cfg["kind"] == "fabric" and h.get("server_side") == "unsupported":
                    continue
                r = ctk.CTkFrame(self.addon_list, fg_color=T.CARD, corner_radius=8)
                r.pack(fill="x", padx=4, pady=2)
                ctk.CTkLabel(r, text=h["title"], font=("Segoe UI", 13, "bold"),
                             anchor="w").pack(anchor="w", padx=10, pady=(6, 0))
                ctk.CTkLabel(r, text=(h.get("description") or "")[:140], text_color=T.MUTED,
                             anchor="w", wraplength=620, justify="left").pack(anchor="w",
                                                                              padx=10)
                ctk.CTkButton(r, text="Instalar", width=90, fg_color=T.GOLD,
                              hover_color=T.GREEN_H, text_color=T.GOLD_TXT,
                              command=lambda s=h["slug"]: self._install_addon(s)).pack(
                    anchor="e", padx=10, pady=(0, 6))
        self.app.task(lambda: modrinth.search(q, self.cfg["mc_version"], loader, ptype),
                      done, "Busca falhou")

    def _install_addon(self, slug):
        def done(_r):
            if self.winfo_exists():
                self._load_addons()
            messagebox.showinfo("Instalado", "Pronto! Reinicie o servidor para carregar."
                                if self.run() else "Pronto!")
        self.app.task(lambda: modrinth.install(slug, self.cfg["mc_version"],
                                               server.addon_loader(self.cfg),
                                               server.addons_dir(self.cfg), self.app.progress),
                      done, "Não foi possível instalar")

    # ------------------------------------------------------------ jogadores
    def _build_players(self, t):
        top = ctk.CTkFrame(t, fg_color="transparent")
        top.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(top, text="Jogadores que já entraram neste mundo",
                     font=("Segoe UI", 14, "bold"), text_color=T.GOLD).pack(side="left")
        ctk.CTkButton(top, text="⟳", width=40, fg_color=T.CARD, hover_color=T.CARD_H,
                      command=self._load_players).pack(side="right")
        ctk.CTkButton(top, text="🌍 level.dat", fg_color=T.CARD, hover_color=T.CARD_H,
                      command=self._open_level).pack(side="right", padx=6)
        self.plist = ctk.CTkScrollableFrame(t, fg_color="transparent")
        self.plist.pack(fill="both", expand=True)

    def _open_level(self):
        p = os.path.join(server.world_dir(self.cfg), "level.dat")
        if not os.path.isfile(p):
            messagebox.showinfo("Mundo", "O mundo ainda não foi criado. Ligue o servidor uma vez.")
            return
        NbtEditor(self, p, readonly_reason=self._nbt_busy)

    def _player(self, path, name):
        from .playeredit import PlayerEditor
        from .worlds import ServerWorld
        PlayerEditor(self, {"name": name, "path": path, "sub": []},
                     ServerWorld(self.cfg, self._nbt_busy))

    def _load_players(self):
        for w in self.plist.winfo_children():
            w.destroy()
        root = server.server_dir(self.cfg["name"])
        names = server.names_by_uuid(root)
        lists = server.lists(self.cfg)
        r = self.run()
        online = r.players if r else set()
        files = server.player_files(server.world_dir(self.cfg))
        if not files:
            ctk.CTkLabel(self.plist, text="Ninguém entrou ainda (ou o mundo não foi criado).",
                         text_color=T.MUTED).pack(pady=20)
            return
        for f in files:
            uid = os.path.splitext(os.path.basename(f))[0]
            name = names.get(uid.lower(), uid if len(uid) <= 16 else uid[:8] + "…")
            row = ctk.CTkFrame(self.plist, fg_color=T.CARD, corner_radius=10)
            row.pack(fill="x", padx=4, pady=3)
            tags = []
            if name in online:
                tags.append("🟢 online")
            if name in lists["ops"]:
                tags.append("⭐ OP")
            if name in lists["whitelist"]:
                tags.append("✅ lista branca")
            if name in lists["banned"]:
                tags.append("⛔ banido")
            ctk.CTkLabel(row, text=name, font=("Segoe UI", 14, "bold"), anchor="w").pack(
                side="left", padx=12, pady=8)
            ctk.CTkLabel(row, text="   ".join(tags), text_color=T.MUTED).pack(side="left")
            ctk.CTkButton(row, text="Ver", width=70, fg_color=T.ACCENT,
                          command=lambda f=f, n=name: self._player(f, n)).pack(
                side="right", padx=8)
            if r and len(name) <= 16 and "…" not in name:
                for label, cmd in (("Kick", f"kick {name}"), ("OP", f"op {name}")):
                    ctk.CTkButton(row, text=label, width=56, fg_color=T.PANEL,
                                  hover_color=T.CARD_H,
                                  command=lambda c=cmd: self._send(c)).pack(side="right",
                                                                            padx=2)


def _looks_text(path):
    try:
        with open(path, "rb") as f:
            chunk = f.read(2048)
        chunk.decode("utf-8")
        return b"\x00" not in chunk
    except (OSError, UnicodeDecodeError):
        return False


class TextEditor(ctk.CTkToplevel):
    """Editor simples de arquivos de configuração (salva com backup .bak). Grava na mesma
    codificação e com o mesmo fim de linha do arquivo."""

    def __init__(self, master, path, warn=None, on_saved=None):
        super().__init__(master, fg_color=T.BG)
        self.path, self.on_saved, self.backed_up = path, on_saved, False
        self.title(os.path.basename(path))
        self.geometry("820x620")
        top = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkLabel(top, text=os.path.basename(path), font=("Segoe UI", 15, "bold"),
                     text_color=T.GOLD).pack(side="left", padx=12, pady=8)
        ro = path.lower().endswith(".log")
        if not ro:
            ctk.CTkButton(top, text="💾 Salvar", width=100, fg_color=T.GOLD,
                          hover_color=T.GREEN_H, text_color=T.GOLD_TXT,
                          command=self.save).pack(side="right", padx=10)
        if warn:
            ctk.CTkLabel(self, text="⚠ " + warn, text_color="#ffb14a").pack(anchor="w", padx=12)
        self.text = ctk.CTkTextbox(self, font=("Consolas", 12), wrap="none",
                                   fg_color="#0c0402")
        self.text.pack(fill="both", expand=True, padx=8, pady=8)
        i18n.raw(self.text)
        self.mtime = T.file_mtime(path)
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            messagebox.showerror("Erro", str(e), parent=master)
            self.after(10, self.destroy)
            return
        self.enc = "utf-8"
        try:
            data = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                data, self.enc = raw.decode("cp1252"), "cp1252"
            except UnicodeDecodeError:
                data, self.enc = raw.decode("latin-1"), "latin-1"
        self.crlf = "\r\n" in data
        self.text.insert("1.0", data.replace("\r\n", "\n"))
        if ro:
            self.text.configure(state="disabled")

    def save(self):
        data = self.text.get("1.0", "end-1c")
        if self.crlf:
            data = data.replace("\n", "\r\n")
        try:
            raw = data.encode(self.enc)
        except UnicodeEncodeError:            # digitou algo que a codificação antiga não tem
            raw, self.enc = data.encode("utf-8"), "utf-8"
        if not T.confirm_overwrite(self, self.path, self.mtime):
            return
        try:
            if os.path.isfile(self.path) and not self.backed_up:   # o .bak é de quando abriu
                shutil.copy2(self.path, self.path + ".bak")
                self.backed_up = True
            with open(self.path, "wb") as f:
                f.write(raw)
        except OSError as e:
            messagebox.showerror("Salvar", f"Não foi possível salvar:\n{e}", parent=self)
            return
        self.mtime = T.file_mtime(self.path)
        if self.on_saved:
            self.on_saved()
        messagebox.showinfo("Salvo", "Arquivo salvo (cópia anterior em .bak).", parent=self)
