"""Telas de rede: aba Rede do servidor, entrar com código de amigo e abrir mundo (e4mc)."""
import os
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from core import instances, modrinth, network, server

from . import theme as T

MODES = {"tunnel": ("🛡 Túnel (IP escondido)",
                    "Seu IP fica escondido e a porta NÃO abre para fora: o servidor só aceita o "
                    "túnel do playit.gg rodando neste PC. Funciona em qualquer internet, sem mexer "
                    "no roteador."),
         "lan": ("🏠 Só a minha casa (LAN)",
                 "Só quem está no mesmo Wi-Fi/cabo entra. Nada é aberto na internet."),
         "open": ("🌍 Aberto na internet",
                  "Pede para o roteador abrir a porta (UPnP) enquanto o servidor estiver ligado e "
                  "fecha quando desligar. Quem entrar consegue ver o seu IP.")}


def server_address(cfg, run=None):
    """Endereço que os amigos usam, conforme o modo."""
    port = server.read_properties(cfg["name"]).get("server-port", "25565") or "25565"
    mode = cfg.get("net_mode", "lan")
    if mode == "tunnel":
        return cfg.get("tunnel_addr") or None
    if mode == "open":
        ip = (getattr(run, "net", None) or {}).get("public_ip")
        return f"{ip}:{port}" if ip else None
    return f"{network.lan_ip()}:{port}"


class NetTab(ctk.CTkScrollableFrame):
    def __init__(self, master, view):
        super().__init__(master, fg_color="transparent")
        self.view, self.cfg, self.app = view, view.cfg, view.app
        ctk.CTkLabel(self, text="Como seus amigos entram", font=("Segoe UI", 16, "bold"),
                     text_color=T.GOLD).pack(anchor="w", padx=8, pady=(4, 2))
        self.mode = ctk.CTkSegmentedButton(self, values=[v[0] for v in MODES.values()],
                                           height=36, selected_color=T.ACCENT,
                                           command=self._mode_changed)
        self.mode.pack(anchor="w", padx=8, pady=4)
        self.mode_info = ctk.CTkLabel(self, text="", wraplength=820, justify="left",
                                      text_color=T.MUTED, anchor="w")
        self.mode_info.pack(anchor="w", padx=10)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(anchor="w", padx=8, pady=8)
        ctk.CTkLabel(row, text="Porta:").pack(side="left")
        self.port = ctk.CTkEntry(row, width=90)
        self.port.pack(side="left", padx=6)
        ctk.CTkButton(row, text="Salvar porta", width=110, fg_color=T.CARD, hover_color=T.CARD_H,
                      command=self._save_port).pack(side="left")
        ctk.CTkLabel(row, text="  (1024–65535; troque se tiver outro servidor na mesma porta)",
                     text_color=T.MUTED).pack(side="left")
        # ---- túnel
        self.tunnel = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12)
        self.t_status = ctk.CTkLabel(self.tunnel, text="", font=("Segoe UI", 13, "bold"))
        self.t_status.pack(anchor="w", padx=14, pady=(10, 2))
        self.t_steps = ctk.CTkLabel(self.tunnel, text="", justify="left", anchor="w",
                                    wraplength=800)
        self.t_steps.pack(anchor="w", padx=14)
        tb = ctk.CTkFrame(self.tunnel, fg_color="transparent")
        tb.pack(anchor="w", padx=10, pady=6)
        self.t_btn = ctk.CTkButton(tb, text="▶ Ligar o túnel", fg_color=T.GOLD,
                                   text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                                   command=self._tunnel_toggle)
        self.t_btn.pack(side="left", padx=4)
        ctk.CTkButton(tb, text="Abrir o playit.gg", fg_color=T.PANEL, hover_color=T.CARD_H,
                      command=self._open_playit).pack(side="left", padx=4)
        ar = ctk.CTkFrame(self.tunnel, fg_color="transparent")
        ar.pack(anchor="w", padx=10, pady=(0, 10))
        ctk.CTkLabel(ar, text="Endereço do túnel:").pack(side="left", padx=4)
        self.t_addr = ctk.CTkEntry(ar, width=300, placeholder_text="ex.: algo.joinmc.link")
        self.t_addr.pack(side="left", padx=4)
        ctk.CTkButton(ar, text="Salvar", width=80, fg_color=T.ACCENT,
                      command=self._save_addr).pack(side="left", padx=4)
        # ---- aberto
        self.open = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12)
        self.o_info = ctk.CTkLabel(self.open, text="", justify="left", anchor="w",
                                   wraplength=800)
        self.o_info.pack(anchor="w", padx=14, pady=10)
        # ---- convite
        share = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12)
        share.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(share, text="🔗 Convite", font=("Segoe UI", 14, "bold"),
                     text_color=T.GOLD).pack(anchor="w", padx=14, pady=(10, 0))
        self.s_info = ctk.CTkLabel(share, text="", justify="left", anchor="w", wraplength=800)
        self.s_info.pack(anchor="w", padx=14)
        sb = ctk.CTkFrame(share, fg_color="transparent")
        sb.pack(anchor="w", padx=10, pady=(4, 10))
        self.copy_code = ctk.CTkButton(sb, text="Copiar código (amigos com Chaortic)",
                                       fg_color=T.GOLD, text_color=T.GOLD_TXT,
                                       hover_color=T.GREEN_H, command=lambda: self._copy(True))
        self.copy_code.pack(side="left", padx=4)
        self.copy_addr = ctk.CTkButton(sb, text="Copiar endereço (qualquer launcher)",
                                       fg_color=T.PANEL, hover_color=T.CARD_H,
                                       command=lambda: self._copy(False))
        self.copy_addr.pack(side="left", padx=4)
        # ---- proteção
        prot = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12)
        prot.pack(fill="x", padx=8, pady=(0, 8))
        ctk.CTkLabel(prot, text="🔒 Proteção", font=("Segoe UI", 14, "bold"),
                     text_color=T.GOLD).pack(anchor="w", padx=14, pady=(10, 0))
        self.p_info = ctk.CTkLabel(prot, text="", justify="left", anchor="w", wraplength=800)
        self.p_info.pack(anchor="w", padx=14, pady=(0, 4))
        pr = ctk.CTkFrame(prot, fg_color="transparent")
        pr.pack(anchor="w", padx=10, pady=(0, 10))
        self.wl = ctk.CTkSwitch(pr, text="Lista branca (só convidados entram)",
                                progress_color=T.GOLD, command=self._whitelist)
        self.wl.pack(side="left", padx=4)
        self.wl_name = ctk.CTkEntry(pr, width=170, placeholder_text="nick do amigo")
        self.wl_name.pack(side="left", padx=(16, 4))
        ctk.CTkButton(pr, text="Convidar", width=90, fg_color=T.ACCENT,
                      command=self._invite).pack(side="left")
        network.PLAYIT.listeners.append(self._playit_line)
        self.refresh()

    # ------------------------------------------------------------ estado
    def refresh(self):
        if not self.winfo_exists():
            return
        mode = self.cfg.get("net_mode", "lan")
        self.mode.set(MODES[mode][0])
        self.mode_info.configure(text=MODES[mode][1])
        props = server.read_properties(self.cfg["name"])
        self.port.delete(0, "end")
        self.port.insert(0, props.get("server-port", "25565") or "25565")
        self.tunnel.pack_forget()
        self.open.pack_forget()
        anchor = self.port.master
        if mode == "tunnel":
            self.tunnel.pack(fill="x", padx=8, pady=4, after=anchor)
            self._tunnel_state()
        elif mode == "open":
            self.open.pack(fill="x", padx=8, pady=4, after=anchor)
            r = self.view.run()
            net = getattr(r, "net", None) or {}
            if r and net.get("mode") != "open":
                self.o_info.configure(text="Reinicie o servidor para valer.")
            elif not r:
                self.o_info.configure(text="Ligue o servidor: o launcher pede ao roteador para "
                                           "abrir a porta e mostra o endereço aqui.")
            elif net.get("public_ip"):
                self.o_info.configure(text=f"✔ Porta aberta no roteador. Endereço: "
                                           f"{net['public_ip']}:{props.get('server-port')}\n"
                                           "Ela fecha sozinha quando o servidor desligar.")
            elif net.get("error"):
                self.o_info.configure(text=f"✖ {net['error']}\nSem UPnP: abra a porta "
                                           f"{props.get('server-port')} (TCP) para o IP "
                                           f"{network.lan_ip()} nas configurações do roteador, "
                                           "ou use o modo Túnel (mais fácil e esconde o IP).")
            else:
                self.o_info.configure(text="⏳ Pedindo ao roteador para abrir a porta…")
        addr = server_address(self.cfg, self.view.run())
        if addr:
            self.s_info.configure(text=f"Endereço: {addr}\nCódigo: "
                                       f"{network.make_code(self.cfg['name'], addr)[:46]}…\n"
                                       "Quem usa o Chaortic cola o código em Servidores → Entrar "
                                       "com código (aparece em Multijogador e em Jogos em LAN).")
            state = "normal"
        else:
            self.s_info.configure(text="O convite aparece quando o endereço estiver pronto.")
            state = "disabled"
        for b in (self.copy_code, self.copy_addr):
            b.configure(state=state)
        online = props.get("online-mode", "true") == "true"
        wl = props.get("white-list", "false") == "true"
        tips = []
        tips.append("✔ Só contas originais (online-mode)" if online else
                    "⚠ online-mode desligado: qualquer um entra com qualquer nick. Use a lista "
                    "branca!")
        tips.append("✔ Lista branca ligada" if wl else "• Lista branca desligada: qualquer um com "
                                                       "o endereço entra.")
        run = self.view.run()
        if run and (getattr(run, "net", None) or {}).get("mode", mode) != mode:
            tips.append("⚠ O servidor ainda está no modo anterior: reinicie para valer.")
        elif mode == "tunnel":
            tips.append("✔ Porta fechada para fora (servidor só em 127.0.0.1)")
        self.p_info.configure(text="\n".join(tips))
        (self.wl.select() if wl else self.wl.deselect())

    def _tunnel_state(self):
        p = network.PLAYIT
        port = self.port.get() or "25565"
        if p.alive():
            self.t_status.configure(text="🟢 Túnel ligado (fica online enquanto o launcher "
                                         "estiver aberto)", text_color="#6fd08c")
            self.t_btn.configure(text="■ Desligar o túnel", fg_color=T.ACCENT,
                                 text_color=T.CREAM)
        else:
            self.t_status.configure(text="⚫ Túnel desligado (liga sozinho junto com o servidor)",
                                    text_color=T.MUTED)
            self.t_btn.configure(text="▶ Ligar o túnel", fg_color=T.GOLD, text_color=T.GOLD_TXT)
        steps = ("Primeira vez:\n"
                 "1. Clique em 'Ligar o túnel'. Abre o site do playit.gg: entre (ou crie a conta "
                 "grátis) e aprove este PC.\n"
                 f"2. No site, crie um túnel 'Minecraft Java' com endereço local 127.0.0.1 e "
                 f"porta {port}.\n"
                 "3. Cole aqui o endereço que o site mostrar e salve. Pronto: das próximas vezes "
                 "é só ligar o servidor.")
        if p.claim_url:
            steps += f"\n\n➡ Aprove este PC em: {p.claim_url}"
        self.t_steps.configure(text=steps)
        if not self.t_addr.get() and (self.cfg.get("tunnel_addr") or p.addresses):
            self.t_addr.insert(0, self.cfg.get("tunnel_addr") or p.addresses[0])

    def _playit_line(self, line):
        if line is None or (line and ("claim" in line or network.ADDR_RE.search(line))):
            self.app.ui(self._after_playit, line)

    def _after_playit(self, line):
        if not self.winfo_exists():
            if self._playit_line in network.PLAYIT.listeners:
                network.PLAYIT.listeners.remove(self._playit_line)
            return
        if line and network.CLAIM_RE.search(line) and not getattr(self, "_opened", False):
            self._opened = True
            webbrowser.open(network.CLAIM_RE.search(line).group(0))
        self.refresh()

    # ------------------------------------------------------------ ações
    def _mode_changed(self, label):
        mode = next(k for k, v in MODES.items() if v[0] == label)
        if mode == "open" and not messagebox.askyesno(
                "Aberto na internet", "No modo aberto quem entrar no servidor pode ver o seu IP "
                                      "(dá para descobrir mais ou menos a sua cidade).\n\nO modo "
                                      "Túnel esconde o IP. Usar o modo aberto mesmo assim?"):
            self.refresh()
            return
        self.cfg["net_mode"] = mode
        server.save(self.cfg)
        if self.view.run():
            messagebox.showinfo("Rede", "Reinicie o servidor para valer.")
        self.refresh()
        self.view.update_state()

    def _save_port(self):
        p = self.port.get().strip()
        if not p.isdigit() or not 1024 <= int(p) <= 65535:
            messagebox.showwarning("Porta", "Use um número entre 1024 e 65535.")
            return
        cur = server.read_properties(self.cfg["name"]).get("server-port")
        if p != cur and not server.port_free(p):
            messagebox.showwarning("Porta", f"A porta {p} já está em uso neste PC.")
            return
        server.write_properties(self.cfg["name"], {"server-port": p})
        messagebox.showinfo("Porta", f"Porta {p} salva." + (
            "\nReinicie o servidor para valer." if self.view.run() else "") + (
            "\nNo playit.gg, ajuste o túnel para essa porta." if self.cfg.get(
                "net_mode") == "tunnel" else ""))
        self.refresh()
        self.view.update_state()

    def _tunnel_toggle(self):
        p = network.PLAYIT
        if p.alive():
            p.stop()
            self.refresh()
            return
        self.app.task(lambda: p.start(self.app.progress), lambda _r: self.refresh(),
                      "Não foi possível ligar o túnel")

    def _open_playit(self):
        webbrowser.open(network.PLAYIT.claim_url or "https://playit.gg/account/tunnels")

    def _save_addr(self):
        a = self.t_addr.get().strip()
        try:
            if a:                         # vazio: esquece o endereço salvo
                a = network.format_address(network.parse_code(a))
        except ValueError:
            messagebox.showwarning("Endereço", "Endereço inválido.")
            return
        self.t_addr.delete(0, "end")
        self.t_addr.insert(0, a)
        self.cfg["tunnel_addr"] = a
        server.save(self.cfg)
        self.refresh()
        self.view.update_state()

    def _copy(self, code):
        addr = server_address(self.cfg, self.view.run())
        if not addr:
            return
        self.clipboard_clear()
        self.clipboard_append(network.make_code(self.cfg["name"], addr) if code else addr)
        self.app.status.configure(text="Copiado: " + ("código de convite" if code else addr))

    def _whitelist(self):
        on = bool(self.wl.get())
        server.write_properties(self.cfg["name"], {"white-list": "true" if on else "false",
                                                   "enforce-whitelist": "true" if on else
                                                   "false"})
        r = self.view.run()
        if r:
            r.send("whitelist " + ("on" if on else "off"))
        self.refresh()

    def _invite(self):
        nick = self.wl_name.get().strip()
        if not nick or len(nick) > 16:
            return
        r = self.view.run()
        if not r:
            messagebox.showinfo("Convidar", "Ligue o servidor para adicionar à lista branca.")
            return
        r.send(f"whitelist add {nick}")
        self.wl_name.delete(0, "end")
        self.app.status.configure(text=f"{nick} adicionado à lista branca")


# ====================================================================== entrar com código
class JoinDialog(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app, fg_color=T.BG)
        self.app = app
        self.title("Entrar no servidor de um amigo")
        self.geometry("560x420")
        self.transient(app)
        ctk.CTkLabel(self, text="🔗 Entrar com código", font=("Segoe UI", 20, "bold"),
                     text_color=T.GOLD).pack(pady=(18, 4))
        ctk.CTkLabel(self, text="Cole o código CHAOS-… (ou um endereço como mc.exemplo.com:25565)",
                     text_color=T.MUTED).pack()
        self.code = ctk.CTkEntry(self, width=480, height=38)
        self.code.pack(pady=10)
        try:
            clip = app.clipboard_get()
            if clip.strip().upper().startswith("CHAOS-"):
                self.code.insert(0, clip.strip())
        except Exception:
            pass
        insts = [c["name"] for c in instances.list_instances() if c.get("loader") != "horizon"]
        ctk.CTkLabel(self, text="Colocar na lista de Multijogador da instância:").pack()
        self.inst = ctk.CTkOptionMenu(self, values=insts or ["—"], width=320)
        self.inst.pack(pady=4)
        self.lan = ctk.CTkCheckBox(self, text="Mostrar também em 'Jogos em LAN' (como se fosse da "
                                              "mesma casa)")
        self.lan.select()
        self.lan.pack(pady=8)
        ctk.CTkButton(self, text="Entrar", height=42, fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, font=("Segoe UI", 15, "bold"),
                      command=self.go).pack(pady=8)
        self.msg = ctk.CTkLabel(self, text="", wraplength=500, justify="left")
        self.msg.pack(padx=20)

    def go(self):
        try:
            info = network.parse_code(self.code.get())
        except ValueError:
            messagebox.showwarning("Código", "Código ou endereço inválido.", parent=self)
            return
        addr = network.format_address(info)
        inst = self.inst.get()
        lan = bool(self.lan.get())

        def work():
            ok = network.ping(info["host"], info["port"])
            path = None
            if instances.get(inst):
                path = network.add_to_server_list(instances.game_dir(inst), info["name"], addr)
            return ok, path

        def done(r):
            ok, path = r
            lines = []
            if path:
                lines.append(f"✔ '{info['name']}' está no topo do Multijogador de {inst}.")
            if lan:
                for old in [b for b in self.app.bridges if (b.host, b.port) ==
                            (info["host"], info["port"])]:
                    old.stop()            # clicou de novo: uma ponte só por servidor
                    self.app.bridges.remove(old)
                b = network.LanBridge(info["name"], info["host"], info["port"]).start()
                self.app.bridges.append(b)
                lines.append("✔ Também aparece em 'Jogos em LAN' enquanto o launcher estiver "
                             "aberto.")
            lines.append("🟢 O servidor respondeu." if ok else
                         "⚠ O servidor não respondeu agora (está ligado?). Ficou salvo mesmo assim.")
            text = "\n".join(lines)
            if self.winfo_exists():
                self.msg.configure(text=text)
            else:
                messagebox.showinfo("Entrar no servidor de um amigo", text)
            self.app.pages["MinecraftPage"].playbar.refresh()
        self.app.task(work, done, "Não foi possível adicionar")


# ====================================================================== e4mc
class E4mcDialog(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app, fg_color=T.BG)
        self.app = app
        self.title("Abrir meu mundo para amigos")
        self.geometry("580x400")
        self.transient(app)
        ctk.CTkLabel(self, text="🌍 Abrir meu mundo (e4mc)", font=("Segoe UI", 20, "bold"),
                     text_color=T.GOLD).pack(pady=(18, 4))
        ctk.CTkLabel(self, text="O mod e4mc transforma 'Abrir para LAN' num endereço que funciona "
                                "pela internet, sem abrir porta e sem mostrar o seu IP.\nNão "
                                "precisa de conta.", wraplength=520, justify="left").pack(
            padx=20, pady=6)
        self.cfgs = {c["name"]: c for c in instances.list_instances()
                     if c.get("loader") in ("fabric", "quilt", "forge", "neoforge")}
        ctk.CTkLabel(self, text="Instância (com mods):").pack(pady=(8, 2))
        self.inst = ctk.CTkOptionMenu(self, values=list(self.cfgs) or ["Nenhuma com mods"],
                                      width=320)
        self.inst.pack()
        ctk.CTkButton(self, text="Instalar o e4mc nela", height=40, fg_color=T.GOLD,
                      text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                      command=self.install).pack(pady=12)
        ctk.CTkLabel(self, text="Depois, no jogo: Esc → Abrir para LAN → Iniciar mundo em LAN.\n"
                                "O chat mostra um endereço (clique para copiar). Mande para os "
                                "amigos: quem usa o Chaortic cola em Servidores → Entrar com "
                                "código.", wraplength=520, justify="left",
                     text_color=T.MUTED).pack(padx=20)

    def install(self):
        c = self.cfgs.get(self.inst.get())
        if not c:
            return

        def work():
            return modrinth.install("e4mc", c["mc_version"], c["loader"],
                                    instances.mods_dir(c["name"]), self.app.progress)

        def done(files):
            messagebox.showinfo("e4mc", "Instalado em " + c["name"] + ":\n" + "\n".join(files),
                                parent=self if self.winfo_exists() else self.app)
        self.app.task(work, done, "O e4mc ainda não tem versão para essa instância")
