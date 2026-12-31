"""Aba Otimizar Minecraft: mods por função, vídeo, memória e Java de uma instância, com desfazer.
Embaixo, liberar espaço."""
from tkinter import messagebox

import customtkinter as ctk

from core import boost as B, i18n, limpeza

from . import theme as T


def _size(n):
    return f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{n / 1024 ** 2:.0f} MB"


class BoostPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app, self.t, self.list, self._n = app, None, [], 0
        self.boxes, self.marks, self.space = {}, {}, {}
        sc = self.sc = ctk.CTkScrollableFrame(self, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=16, pady=10)
        ctk.CTkLabel(sc, text="Otimizar o Minecraft", font=("Segoe UI", 24, "bold")).pack(
            anchor="w", padx=8, pady=(10, 2))
        self._muted(sc, "Escolha o Minecraft e clique em Otimizar tudo. O launcher instala só os "
                        "mods que existem para a versão, confere se funcionam juntos e anota o que "
                        "mudou para poder desfazer.").pack(anchor="w", padx=8)

        c = self.top = self._card("Qual Minecraft?")
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=14)
        self.which = ctk.CTkOptionMenu(row, values=["—"], width=380, height=38,
                                       command=self._choose)
        self.which.pack(side="left")
        self.b_all = ctk.CTkButton(row, text="🚀 Otimizar tudo", height=42, width=170,
                                   fg_color=T.GREEN, hover_color=T.GREEN_H, text_color=T.GOLD_TXT,
                                   font=("Segoe UI", 15, "bold"), command=self.everything)
        self.b_all.pack(side="left", padx=10)
        self.b_undo = ctk.CTkButton(row, text="↩ Desfazer tudo", height=42, width=130,
                                    fg_color=T.CARD_H, command=self.undo)
        self.b_undo.pack(side="left")
        self.state = self._muted(c, "")
        self.state.pack(anchor="w", padx=14, pady=(8, 12))

        c = self._card("Mods de desempenho")
        self.note = self._muted(c, "")
        self.note.pack(anchor="w", padx=14)
        self.grid_ = ctk.CTkFrame(c, fg_color="transparent")
        self.grid_.pack(fill="x", padx=8, pady=4)
        self.grid_.grid_columnconfigure((0, 1), weight=1, uniform="c")
        self.b_mods = ctk.CTkButton(c, text="⬇ Instalar só os marcados", height=34, fg_color=T.ACCENT,
                                    hover_color=T.ACCENT_H, command=self.mods)
        self.b_mods.pack(anchor="w", padx=14, pady=(4, 12))

        c = self.c_game = self._card("Vídeo, memória e Java")
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=4)
        self.names = {i18n.tr(v[0]): k for k, v in B.LEVELS.items()}
        self.level = ctk.CTkSegmentedButton(row, values=list(self.names), height=32,
                                            command=lambda _v: self._level_text())
        self.level.pack(side="left")
        self.b_video = ctk.CTkButton(row, text="Usar este vídeo", height=32, width=130,
                                     fg_color=T.CARD_H, command=self.video)
        self.b_video.pack(side="left", padx=8)
        self.level_note = self._muted(c, "")
        self.level_note.pack(anchor="w", padx=14)
        self.level.set(list(self.names)[1])
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(10, 4))
        self.b_ram = ctk.CTkButton(row, text="", height=32, width=150, fg_color=T.CARD_H,
                                   command=self.ram)
        self.b_ram.pack(side="left")
        self.ram_note = self._muted(row, "")
        self.ram_note.pack(side="left", padx=10)
        self.java = ctk.CTkSwitch(c, text="Argumentos do Java que a Mojang recomenda (versões 26 em "
                                          "diante)", progress_color=T.GREEN, command=self._java)
        self.java.pack(anchor="w", padx=14, pady=(8, 2))
        self._muted(c, "Travadinhas mais curtas quando o jogo tem 3 GB ou mais. O que você escreveu nos argumentos "
                       "da instância continua valendo mais.").pack(anchor="w", padx=(64, 14),
                                                                   pady=(0, 12))

        self.log = ctk.CTkTextbox(sc, height=190, fg_color=T.PANEL)     # aparece com o resultado

        c = self._card("Liberar espaço")
        self._muted(c, "Mundos, mods e a sua .minecraft nunca entram aqui.").pack(anchor="w",
                                                                                   padx=14)
        self.space_box = ctk.CTkFrame(c, fg_color="transparent")
        self.space_box.pack(fill="x", padx=14, pady=4)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(2, 12))
        ctk.CTkButton(row, text="🔎 Procurar", height=32, width=110, fg_color=T.CARD_H,
                      command=self.look).pack(side="left")
        self.b_clean = ctk.CTkButton(row, text="🗑 Apagar os marcados", height=32, width=160,
                                     fg_color=T.CARD_H, command=self.clean, state="disabled")
        self.b_clean.pack(side="left", padx=8)
        self._level_text()

    # ------------------------------------------------------------ peças
    def _card(self, title):
        f = ctk.CTkFrame(self.sc, fg_color=T.CARD, corner_radius=14)
        f.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=14,
                                                                         pady=(12, 6))
        return f

    @staticmethod
    def _muted(parent, text):
        return ctk.CTkLabel(parent, text=text, text_color=T.MUTED, wraplength=760, justify="left")

    def say(self, lines):
        if not self.winfo_exists():
            return
        self.log.pack(fill="x", padx=8, pady=4, after=self.top)
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join(i18n.tr(ln) for ln in lines) + "\n")
        self.sc._parent_canvas.yview_moveto(0)

    # ------------------------------------------------------------ escolher
    def on_show(self):
        self.list = B.targets()
        now = (self.t.kind, self.t.name) if self.t else None
        keep = next((x for x in self.list if x[:2] == now), self.list[0] if self.list else None)
        self.which.configure(values=[x[2] for x in self.list] or ["—"])
        if keep is None:
            self.t = None
            self.which.set("—")
            self.state.configure(text="Crie uma instância primeiro, depois volte aqui.")
            self._buttons(False)
            return
        self._choose(keep[2])

    def select(self, name):
        """Abrir já com esta instância escolhida."""
        self.on_show()
        x = next((x for x in self.list if x[:2] == ("client", name)), None)
        if x:
            self._choose(x[2])

    def _buttons(self, on):
        for b in (self.b_all, self.b_undo, self.b_mods, self.b_video, self.b_ram):
            b.configure(state="normal" if on else "disabled")

    def _choose(self, text):
        x = next((x for x in self.list if x[2] == text), None)
        if x is None:
            return
        self.which.set(text)
        try:
            t = B.Target(x[0], x[1])
        except LookupError:
            return
        if self.t is None or (t.kind, t.name) != (self.t.kind, self.t.name):
            self.marks = {}
        self.t = t
        self._n += 1
        self.app.bg(lambda: (B.active(t), B.good_ram(t) if t.kind == "client" else 0),
                    lambda r, n=self._n: self._fill(r) if n == self._n and self.winfo_exists()
                    else None)

    def _fill(self, r):
        now, ram = r
        t = self.t
        self._buttons(True)
        for w in self.grid_.winfo_children():
            w.destroy()
        self.boxes = {}
        can = t.can_mods()
        self.note.configure(
            text="✔ já está na pasta. Os desmarcados mudam algo no jogo ou só servem para alguns PCs."
            if can else "Esta instância não aceita mods. O maior ganho está neles: crie uma com "
                        "Fabric.")
        self.b_mods.configure(state="normal" if can else "disabled")
        for i, p in enumerate(t.parts() if can else []):
            f = ctk.CTkFrame(self.grid_, fg_color="transparent")
            f.grid(row=i // 2, column=i % 2, sticky="nw", padx=6, pady=4)
            b = ctk.CTkCheckBox(f, text=("✔ " if p.key in now else "") + i18n.tr(p.title),
                                font=("Segoe UI", 13, "bold"),
                                command=lambda k=p.key: self.marks.update(
                                    {k: bool(self.boxes[k].get())}))
            if p.key in now or self.marks.get(p.key, p.on):
                b.select()
            if p.key in now:
                b.configure(state="disabled")
            b.pack(anchor="w")
            lab = ctk.CTkLabel(f, text=p.desc, text_color=T.MUTED, wraplength=360, justify="left",
                               font=("Segoe UI", 12))
            lab.pack(anchor="w", padx=(32, 0))
            self.boxes[p.key] = b
        did = t.record
        self.state.configure(
            text=(f"{len(now)} de {len(t.parts())} funções com mod." if can else "Sem mods.") + (
                "  " + i18n.tr("Já otimizado pelo launcher.") if did else ""))
        self.b_undo.configure(state="normal" if did else "disabled")
        client = t.kind == "client"
        for w in (self.b_video, self.b_ram, self.java):
            w.configure(state="normal" if client else "disabled")
        self.b_ram.configure(text=f"Usar {ram / 1024:g} GB" if client else "—")
        self.ram_note.configure(
            text=f"Agora: {int(t.cfg.get('ram_mb', 0) or 0) / 1024:g} GB. Mais do que o jogo precisa "
                 "não dá FPS." if client else "A memória do servidor fica na página dele.")
        (self.java.select if t.cfg.get("java_mojang") else self.java.deselect)()
        if t.horizon:
            self.java.configure(state="disabled")

    def _level_text(self):
        self.level_note.configure(text=B.LEVELS[self.names[self.level.get()]][1])

    # ------------------------------------------------------------ fazer
    def _free(self):
        """O jogo aberto segura os .jar e regrava o options.txt ao fechar."""
        t = self.t
        if t is None:
            return False
        p = self.app.running.get(t.name) if t.kind == "client" else self.app.servers.get(t.name)
        on = p is not None and getattr(p, "proc", p).poll() is None
        if on:
            messagebox.showinfo("Jogo aberto", "Feche o jogo primeiro.")
        return not on

    def _shared_ok(self):
        return not self.t.shared or messagebox.askyesno(
            "Pasta .minecraft", "Esta instância usa a sua pasta .minecraft: os mods e o vídeo mudam "
            "também para o launcher oficial. Continuar?\n\nDá para desfazer aqui depois.")

    def _run(self, fn, done=None):
        t = self.t

        def ok(r):
            if done:
                done(r)
            self.app.instances_changed()
            if self.winfo_exists() and self.t is t:
                self.on_show()
        self.app.task(lambda: fn(t), ok, "Otimizar")

    def _keys(self):
        return {k for k, b in self.boxes.items() if b.get()}

    def everything(self):
        if self._free() and self._shared_ok():
            keys, level = self._keys(), self.names[self.level.get()]
            self.say(["Otimizando…"])
            self._run(lambda t: B.optimize_all(t, keys, level, self.app.progress), self.say)

    def mods(self):
        if self._free() and self._shared_ok():
            keys = self._keys()
            self.say(["Instalando os mods…"])

            def done(r):
                self.say([f"✔ {n}" for n in r[0]] + [f"✖ {a}: {b}" for a, b in r[2]] +
                         ([] if r[0] or r[2] else ["Tudo o que está marcado já estava na pasta."]))
            self._run(lambda t: B.install_mods(t, keys, self.app.progress), done)

    def undo(self):
        if self._free() and messagebox.askyesno(
                "Desfazer", "Tirar os mods que a otimização instalou e voltar vídeo, memória e Java "
                            "como estavam?\n\nOs mods vão para a lixeira do launcher."):
            self._run(B.undo_all, self.say)

    def video(self):
        if self._free() and self._shared_ok():
            level = self.names[self.level.get()]
            self._run(lambda t: B.set_video(t, level), lambda n: self.say([
                "✔ Vídeo: pronto para a primeira vez que o jogo abrir" if n is None else
                f"✔ Vídeo: {n} opções mais leves" if n else "• Vídeo: já estava leve"]))

    def ram(self):
        if self._free():
            self._run(lambda t: B.set_ram(t, B.good_ram(t)))

    def _java(self):
        on = bool(self.java.get())
        self.t.change(java_mojang=on)
        self.t.note(java=on or None)

    # ------------------------------------------------------------ espaço
    def look(self):
        def done(items):
            if not self.winfo_exists():
                return
            items = [i for i in items if i["size"] >= 1024 ** 2]
            for w in self.space_box.winfo_children():
                w.destroy()
            self.space = {}
            for i in items:
                b = ctk.CTkCheckBox(self.space_box, text=f"{_size(i['size'])}  ·  " +
                                    i18n.tr(i["title"]), font=("Segoe UI", 13, "bold"))
                b.pack(anchor="w", pady=(4, 0))
                ctk.CTkLabel(self.space_box, text=i["desc"], text_color=T.MUTED).pack(
                    anchor="w", padx=(32, 0))
                self.space[i["key"]] = b
            if not items:
                ctk.CTkLabel(self.space_box, text="Nada para apagar.", text_color=T.MUTED).pack(
                    anchor="w")
            self.b_clean.configure(state="normal" if items else "disabled")
        self.app.bg(limpeza.scan, done)

    def clean(self):
        keys = {k for k, b in self.space.items() if b.get()}
        if not keys or not messagebox.askyesno(
                "Apagar de vez", "Apagar os itens marcados? Não dá para recuperar depois." + (
                    "\n\nA lixeira do launcher pode ter mundos e servidores que você excluiu."
                    if "trash" in keys else ""), icon="warning"):
            return

        def done(r):
            self.say([f"✔ Espaço liberado: {_size(r[0])}"] +
                     ([f"✖ {r[1]} itens estavam em uso e ficaram."] if r[1] else []))
            self.look()
        self.app.task(lambda: limpeza.clean(keys), done, "Liberar espaço")
