"""Página Laboratório: o que o jogo fez e gastou em cada tick, para redstoners e caçadores de bug."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import i18n, instances, lab as L, modmanager as mm, util

from . import theme as T
from .worlds import btn

HOW = ("1.  Instale o mod Chaortic Lab numa instância Fabric 26.3 (botão acima) e abra o mundo.\n\n"
       "2.  Perto da sua máquina, use  /lab start  (200 ticks) ou  /lab start 400 48  (400 ticks, "
       "só os eventos até 48 blocos de você).\n\n"
       "3.  Volte aqui e clique em ⟳: a gravação aparece na lista, já com as suspeitas.\n\n"
       "Em outras versões, sem mod: aperte F3+L no jogo (ou use /perf start num servidor). O "
       "relatório também aparece aqui, só com os tempos.")


class LabPage(ctk.CTkFrame):
    TABS = ("🚨 Suspeitas", "⏱ O que gastou", "🧾 Passo a passo", "📍 Lugares", "🧱 Chunks")

    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app, self.rec, self.list, self.sel, self._n = app, None, [], None, 0
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(top, text="Laboratório", font=("Segoe UI", 22, "bold")).pack(side="left")
        btn(top, "❔ Como usar", self._how, 100).pack(side="right")
        btn(top, "🧪 Instalar o mod…", self._install, 130, fg_color=T.ACCENT).pack(
            side="right", padx=6)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=14)
        self.menu = ctk.CTkOptionMenu(row, values=["—"], width=380, fg_color=T.CARD,
                                      button_color=T.CARD_H, command=self._chosen)
        self.menu.pack(side="left")
        btn(row, "⟳", self.on_show, 36).pack(side="left", padx=4)
        btn(row, "📂", self._open, 36).pack(side="left")
        btn(row, "📋 Copiar relatório", self._copy, 130).pack(side="left", padx=4)
        self.stats = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        self.stats.pack(side="right")
        self.graph = tk.Canvas(self, height=round(96 * ctk.ScalingTracker.get_widget_scaling(self)),
                               bg="#0c0402", highlightthickness=0, cursor="hand2", takefocus=True)
        self.graph.pack(fill="x", padx=14, pady=8)
        self.graph.bind("<Configure>", lambda e: self._plot())
        self.graph.bind("<Button-1>", self._click)
        self.graph.bind("<B1-Motion>", self._click)
        self.graph.bind("<Left>", lambda e: self._step(-1))
        self.graph.bind("<Right>", lambda e: self._step(1))
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14)
        self.seg = ctk.CTkSegmentedButton(bar, values=list(self.TABS), command=lambda _v:
                                          self._show())
        self.seg.set(self.TABS[0])
        self.seg.pack(side="left")
        self.all_btn = btn(bar, "Todos os ticks", lambda: self._select(None), 110)
        self.all_btn.pack(side="left", padx=8)
        self.filter = ctk.CTkEntry(bar, width=170, placeholder_text="🔎 filtrar…")
        self.filter.pack(side="right")
        self.filter.bind("<KeyRelease>", lambda e: self._later())
        self.body = tk.Frame(self, bg=T.BG)
        self.body.pack(fill="both", expand=True, padx=14, pady=8)
        self._job = None
        self._how_text()

    # ------------------------------------------------------------ gravações
    def on_show(self):
        def done(rs):
            self.list = rs
            names = [f"{r['owner']}  ·  {r['name']}" for r in rs]
            self.menu.configure(values=names or ["Nenhuma gravação ainda"])
            if not names:
                self.menu.set("Nenhuma gravação ainda")
            elif self.rec is None or rs[0]["path"] != getattr(self, "newest", None):
                self.menu.set(names[0])
                self.load(rs[0]["path"])
            self.newest = rs[0]["path"] if rs else None
        self.app.bg(L.records, done)

    def _chosen(self, name):
        for r in self.list:
            if name == f"{r['owner']}  ·  {r['name']}":
                self.load(r["path"])

    def _open(self):
        p = filedialog.askopenfilename(filetypes=[("Gravações", "*.gz *.zip *.txt")])
        if p:
            self.menu.set(os.path.basename(p))
            self.load(p)

    def load(self, path):
        self._n += 1
        n = self._n
        self.stats.configure(text="Lendo a gravação…")

        def work():
            r = L.Record(path)
            return r, L.findings(r)

        def done(got):
            if n != self._n or not self.winfo_exists():
                return
            self.rec, self.found = got
            self.sel = None
            ts = sorted(t["ns"] for t in self.rec.ticks)
            if ts:
                self.stats.configure(text=f"{len(ts)} ticks  ·  média {L.ms(sum(ts) / len(ts))}  ·  "
                                          f"pior {L.ms(ts[-1])}")
            else:
                self.stats.configure(text="")
            self._plot()
            self._show()

        def failed(e):
            if n == self._n:
                self.stats.configure(text="")
                messagebox.showerror("Laboratório", f"Não consegui ler a gravação:\n{e}")
        self.app.bg(work, done, failed)

    def _copy(self):
        if self.rec:
            self.clipboard_clear()
            self.clipboard_append(L.report(self.rec, i18n.tr))
            self.app.status.configure(text="Relatório copiado. Cole com Ctrl+V.")

    # ------------------------------------------------------------ gráfico
    def _plot(self):
        c = self.graph
        c.delete("all")
        if not self.rec or not self.rec.ticks:
            return
        w, h, ts = c.winfo_width(), c.winfo_height(), self.rec.ticks
        top = max(60e6, min(max(t["ns"] for t in ts), 400e6)) if any(
            t["ns"] > 25e6 for t in ts) else max(t["ns"] for t in ts) * 1.2
        y50 = h - 50e6 / top * h
        for i, t in enumerate(ts):
            x0, x1 = i * w / len(ts), (i + 1) * w / len(ts)
            v = min(1, t["ns"] / top) * (h - 4)
            col = "#ffffff" if i == self.sel else "#ff3b30" if t["ns"] > 50e6 else \
                T.GOLD if t["ns"] > 25e6 else "#4cc36a"
            c.create_rectangle(x0, h - v, max(x0 + 1, x1 - (1 if x1 - x0 > 3 else 0)), h,
                               fill=col, outline="")
        if y50 > 0:
            c.create_line(0, y50, w, y50, fill="#ff3b30", dash=(4, 4))
            c.create_text(4, y50 - 2, text="50 ms", fill="#ff8b80", anchor="sw",
                          font=("Segoe UI", 8))
        if self.sel is not None:
            t = ts[self.sel]
            c.create_text(w - 6, 4, anchor="ne", fill="#ffffff", font=("Consolas", 11, "bold"),
                          text=f"tick {t['t']}: {L.ms(t['ns'])}")

    def _click(self, e):
        self.graph.focus_set()
        if self.rec and self.rec.ticks:
            i = int(e.x * len(self.rec.ticks) / max(1, self.graph.winfo_width()))
            self._select(max(0, min(len(self.rec.ticks) - 1, i)))

    def _step(self, d):
        if self.rec and self.rec.ticks:
            i = (self.sel if self.sel is not None else -1) + d
            self._select(max(0, min(len(self.rec.ticks) - 1, i)))

    def _select(self, i):
        self.sel = i
        self._plot()
        self._later()

    def _later(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(120, self._show)

    # ------------------------------------------------------------ abas
    def _show(self):
        self._job = None
        for w in self.body.winfo_children():
            w.destroy()
        if not self.rec:
            self._how_text()
            return
        [self._found, self._costs, self._events, self._places, self._chunks][
            self.TABS.index(self.seg.get())]()

    def _how_text(self):
        ctk.CTkLabel(self.body, text=HOW, justify="left", wraplength=760, anchor="nw",
                     font=("Segoe UI", 14), text_color=T.CREAM).pack(fill="both", expand=True,
                                                                     padx=10, pady=10)

    def _how(self):
        for w in self.body.winfo_children():
            w.destroy()
        self._how_text()

    def _note(self, text):
        ctk.CTkLabel(self.body, text=text, text_color=T.MUTED, wraplength=700).pack(pady=30)

    def _table(self, cols, tree_width=300, tree=True):
        f = tk.Frame(self.body, bg=T.BG)
        f.pack(fill="both", expand=True)
        k = ctk.ScalingTracker.get_widget_scaling(self)      # ttk não acompanha o zoom do Windows
        t = ttk.Treeview(f, style=T.tree_style(self), columns=[c[0] for c in cols[1:]],
                         show="tree headings" if tree else "headings")
        t.heading("#0", text=cols[0][1])
        t.column("#0", width=round(tree_width * k))
        for key, title, wd in cols[1:]:
            t.heading(key, text=title)
            t.column(key, width=round(wd * k), stretch=key in ("extra", "what"),
                     anchor="w" if key in ("extra", "what", "pos", "kind") else "e")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        return t

    def _found(self):
        area = ctk.CTkScrollableFrame(self.body, fg_color="transparent")
        area.pack(fill="both", expand=True)
        if not self.found:
            ctk.CTkLabel(area, text="✔ Nada estranho nesta gravação.", text_color=T.MUTED).pack(
                pady=30)
        for f in self.found:
            r = ctk.CTkFrame(area, fg_color=T.CARD, corner_radius=10)
            r.pack(fill="x", padx=4, pady=3)
            r.grid_columnconfigure(1, weight=1)
            ctk.CTkFrame(r, width=6, height=52, corner_radius=3, fg_color={
                3: T.RED, 2: T.GOLD, 1: "#5a86c8"}[f["level"]]).grid(row=0, column=0, rowspan=2,
                                                                     padx=8, pady=8)
            ctk.CTkLabel(r, text=f["title"], font=("Segoe UI", 14, "bold"), anchor="w").grid(
                row=0, column=1, sticky="ew", pady=(6, 0))
            ctk.CTkLabel(r, text=f["text"], text_color=T.MUTED, anchor="w", justify="left",
                         wraplength=620).grid(row=1, column=1, sticky="ew", pady=(0, 8))
            if f["tick"] is not None:
                def see(f=f):
                    self.filter.delete(0, "end")
                    if f["pos"]:
                        self.filter.insert(0, " ".join(map(str, f["pos"])))
                    self.seg.set(self.TABS[2 if f["pos"] else 1])
                    self._select(f["tick"])
                btn(r, "Ver no tick", see, 90, fg_color=T.PANEL).grid(row=0, column=2, rowspan=2,
                                                                      padx=8)

    def _costs(self):
        t = self._table((("", "Parte do jogo"), ("own", "Só ela", 100), ("all", "Com as de dentro",
                                                                         120),
                         ("n", "Vezes por tick", 110), ("p", "%", 60)), 300)
        tree, q = self.rec.tree(self.sel), self.filter.get().strip().lower()
        total = sum(v[0] for v in tree.values()) or 1
        if q:
            for p, own, ns, n in self.rec.costs(self.sel):
                if q in " ".join(p).lower():
                    t.insert("", "end", text=L.section_name(p), values=(
                        L.ms(own), L.ms(ns), f"{n:.1f}", f"{ns / total * 100:.1f}"))
            return

        def add(parent, d, depth):
            for name, (ns, n, kids) in sorted(d.items(), key=lambda k: -k[1][0]):
                own = max(0, ns - sum(k[0] for k in kids.values()))
                i = t.insert(parent, "end", text=name.replace("minecraft:", ""),
                             open=depth < 3 and ns > total * .1,
                             values=(L.ms(own), L.ms(ns), f"{n:.1f}", f"{ns / total * 100:.1f}"))
                add(i, kids, depth + 1)
        add("", tree, 0)

    def _events(self):
        if self.rec.average:
            self._note("Os relatórios do próprio Minecraft não têm o passo a passo. Grave com o mod "
                       "Chaortic Lab para ver.")
            return
        if self.sel is None:
            self.sel = max(range(len(self.rec.ticks)), key=lambda i: len(self.rec.ticks[i]["ev"]))
            self._plot()
        t = self._table((("", "Quando"), ("kind", "O que houve", 160), ("what", "Bloco", 120),
                         ("pos", "X Y Z", 130), ("ns", "Custo", 80), ("extra", "Detalhe", 200)),
                        100)
        q, n = self.filter.get().strip().lower(), 0
        kinds = {k: i18n.tr(v) for k, v in L.KINDS.items()}
        for i, e in enumerate(self.rec.ticks[self.sel]["ev"]):
            pos, what = " ".join(map(str, e[3:6])), e[6].replace("minecraft:", "")
            if q and q not in f"{kinds.get(e[0], e[0])} {e[0]} {what} {pos} {e[8]}".lower():
                continue
            n += 1
            if n > 3000:
                t.insert("", "end", text="…")
                break
            t.insert("", "end", text=f"{i + 1}   {e[1] / 1000:.3f}", values=(
                kinds.get(e[0], e[0]), what, pos, L.ms(e[7]) if e[7] else "",
                e[8].replace("minecraft:", "")))

    def _places(self):
        if self.rec.average:
            self._note("Os relatórios do próprio Minecraft não têm os lugares. Grave com o mod "
                       "Chaortic Lab para ver.")
            return
        t = self._table((("", "Bloco"), ("pos", "X Y Z", 140), ("n", "Eventos", 80),
                         ("ns", "Custo", 90), ("extra", "Quais", 260)), 150)
        q = self.filter.get().strip().lower()
        kinds = {k: i18n.tr(v) for k, v in L.KINDS.items()}
        for _dim, pos, name, c, ns in self.rec.places(self.sel)[:2000]:
            p = " ".join(map(str, pos))
            if q and q not in f"{name} {p}".lower():
                continue
            t.insert("", "end", text=name.replace("minecraft:", ""), values=(
                p, sum(c.values()), L.ms(ns) if ns else "",
                ", ".join(f"{kinds.get(k, k)}: {n}" for k, n in c.most_common())))

    def _chunks(self):
        """Mapa dos chunks: quem processa entidades, quem é lazy e quem só está carregado."""
        dims = {d: cs for d, cs in self.rec.head.get("chunks", {}).items() if cs}
        if not dims:
            self._note("Esta gravação não tem o estado dos chunks.")
            return
        dim = self.rec.head.get("dim")
        cs = dims.get(dim) or next(iter(dims.values()))
        leg = tk.Frame(self.body, bg=T.BG)
        leg.pack(anchor="w")
        for col, text in (("#2f7d46", "processa tudo"), ("#c79a1c", "lazy: só blocos, entidades "
                          "paradas"), ("#7a2020", "borda: carregado, nada anda"),
                          ("#ffffff", "onde você estava")):
            ctk.CTkFrame(leg, width=12, height=12, corner_radius=2, fg_color=col).pack(side="left")
            ctk.CTkLabel(leg, text=text, text_color=T.CREAM).pack(side="left", padx=(5, 14))
        c = tk.Canvas(self.body, bg="#0c0402", highlightthickness=0)
        c.pack(fill="both", expand=True, pady=(4, 0))
        x0, z0 = min(k[0] for k in cs), min(k[1] for k in cs)
        x1, z1 = max(k[0] for k in cs), max(k[1] for k in cs)
        busy = {}
        for t in self.rec.pick(self.sel):
            for e in t["ev"]:
                if e[2] in ("", dim):
                    k = (e[3] >> 4, e[5] >> 4)
                    busy[k] = busy.get(k, 0) + 1
        tip = ctk.CTkLabel(self.body, text="", text_color=T.MUTED)
        tip.pack(anchor="w")
        state = {}

        def draw(_e=None):
            c.delete("all")
            s = max(2, min(26, min(c.winfo_width() / (x1 - x0 + 1), c.winfo_height() /
                                   (z1 - z0 + 1))))
            ox = (c.winfo_width() - s * (x1 - x0 + 1)) / 2
            oz = (c.winfo_height() - s * (z1 - z0 + 1)) / 2
            state.update(s=s, ox=ox, oz=oz)
            top = max(busy.values(), default=1)
            for x, z, st in cs:
                a, b = ox + (x - x0) * s, oz + (z - z0) * s
                c.create_rectangle(a, b, a + s, b + s, outline="#0c0402" if s > 5 else "",
                                   fill={3: "#2f7d46", 2: "#c79a1c", 1: "#7a2020"}[st])
                n = busy.get((x, z), 0)
                if n:                                    # bolinha: quanto aconteceu ali
                    r = max(1.5, s / 2 * (n / top) ** .5 * .9)
                    c.create_oval(a + s / 2 - r, b + s / 2 - r, a + s / 2 + r, b + s / 2 + r,
                                  fill="#ffffff", outline="", stipple="gray50")
            m = self.rec.head.get("center")
            if m:
                a, b = ox + (m[0] / 16 - x0) * s, oz + (m[2] / 16 - z0) * s
                c.create_rectangle(a - 4, b - 4, a + 4, b + 4, fill="#ffffff", outline="#000000")

        def hover(e):
            x = int((e.x - state["ox"]) // state["s"]) + x0
            z = int((e.y - state["oz"]) // state["s"]) + z0
            tip.configure(text=f"chunk {x}, {z}   (X {x * 16} a {x * 16 + 15}, Z {z * 16} a "
                               f"{z * 16 + 15})   ·   {busy.get((x, z), 0)} eventos")
        c.bind("<Configure>", draw)
        c.bind("<Motion>", hover)

    # ------------------------------------------------------------ instalar o mod
    def _install(self):
        jar = L.mod_file()
        cfgs = [c for c in instances.list_instances() if c.get("loader") == "fabric" and
                c.get("mc_version") == L.MOD_MC]
        if not jar:
            messagebox.showinfo("Laboratório", "O arquivo do mod não veio nesta cópia do launcher.")
            return
        if not cfgs:
            messagebox.showinfo("Laboratório", f"Crie uma instância Fabric {L.MOD_MC} primeiro "
                                               "(Minecraft: Java → Instâncias). Em outras versões, "
                                               "use F3+L no jogo.")
            return
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        for c in cfgs:
            m.add_command(label=c["name"], command=lambda c=c: self._put(c, jar))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _put(self, cfg, jar):
        folder = instances.mods_dir(cfg["name"])

        def work():
            os.makedirs(folder, exist_ok=True)
            with open(jar, "rb") as f:
                data = f.read()
            tmp = os.path.join(folder, L.MOD_JAR + ".tmp")
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, os.path.join(folder, L.MOD_JAR))
            if not any(m.get("id") == "fabric-api" and m["enabled"] for m in mm.list_mods(folder)):
                mm.install_missing("fabric-api", cfg["mc_version"], "fabric", folder,
                                   self.app.progress)
        self.app.task(work, lambda _r: messagebox.showinfo(
            "Laboratório", f"Mod instalado em '{cfg['name']}'. No jogo, use /lab start."),
            "Não foi possível instalar o mod")
