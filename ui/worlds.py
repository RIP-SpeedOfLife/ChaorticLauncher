"""Página Mundos: mapa (estilo Xaero), vista 3D, configurações do mundo, jogadores, busca e NBT.
Vale para os mundos singleplayer das instâncias e para os dos servidores."""
import os
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import i18n, util, world as W, worldmap as M

from . import theme as T
from .nbt_view import NbtEditor, _ask
from .playeredit import PlayerEditor

STORE = os.path.join(util.DATA, "mundos.json")        # waypoints e última posição de cada mundo
SCALES = [1 / 32, 1 / 16, 1 / 8, 1 / 4, 1 / 2, 1, 2, 4, 8]
MARKS = ["#ff5555", "#ffaa00", "#ffff55", "#55ff55", "#55ffff", "#5588ff", "#ff55ff", "#ffffff"]


def btn(parent, text, cmd, width=60, **kw):
    kw = {"fg_color": T.CARD, "hover_color": T.CARD_H, "height": 30, **kw}
    return ctk.CTkButton(parent, text=text, width=width, command=cmd, **kw)


def short(name):
    """Jogador sem nome conhecido aparece pelo começo do código."""
    return name[:8] + "…" if len(name) == 36 and name.count("-") == 4 else name[:20]


class ServerWorld:
    """O mundo de um servidor, para abrir o editor de jogador fora da página Mundos."""

    def __init__(self, cfg, locked):
        from core import server
        self.world = {"path": server.world_dir(cfg), "kind": "server", "owner": cfg["name"],
                      "mc": cfg.get("mc_version")}
        self.locked = locked


class WorldsPage(ctk.CTkFrame):
    TABS = ("🗺 Mapa", "🧊 Vista 3D", "🌍 Mundo", "👤 Jogadores", "🔎 Procurar", "🧬 NBT")

    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app, self.world, self.worlds, self.clip = app, None, [], None
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        left = ctk.CTkFrame(self, width=214, fg_color=T.PANEL, corner_radius=0)
        left.grid(row=0, column=0, rowspan=2, sticky="nsw")
        left.grid_propagate(False)
        left.pack_propagate(False)
        ctk.CTkLabel(left, text="Mundos", font=("Segoe UI", 20, "bold")).pack(
            anchor="w", padx=12, pady=(12, 4))
        self.q = ctk.CTkEntry(left, placeholder_text="🔎 Procurar mundo…")
        self.q.pack(fill="x", padx=10, pady=(0, 6))
        self.q.bind("<KeyRelease>", lambda e: self._fill())
        box = tk.Frame(left, bg=T.PANEL)
        box.pack(fill="both", expand=True, padx=(6, 0), pady=(0, 6))
        self.tree = ttk.Treeview(box, style=T.tree_style(self), show="tree", selectmode="browse")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._picked)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=1, sticky="ew", padx=12, pady=(10, 4))
        self.title_lbl = ctk.CTkLabel(top, text="Escolha um mundo", text_color=T.GOLD,
                                      font=("Segoe UI", 18, "bold"), anchor="w")
        self.title_lbl.pack(side="top", fill="x")
        row = ctk.CTkFrame(top, fg_color="transparent")
        row.pack(fill="x", pady=(2, 0))
        self.seg = ctk.CTkSegmentedButton(row, values=list(self.TABS), command=self.select)
        self.seg.set(self.TABS[0])
        self.seg.pack(side="left")
        btn(row, "📁", lambda: self.world and T.open_path(self.world["path"]), 36).pack(
            side="right", padx=(4, 0))
        btn(row, "💾 Cópia", self.zip, 80).pack(side="right", padx=(4, 0))
        btn(row, "↩ Desfazer", self.undo, 90).pack(side="right", padx=(4, 0))
        self.body = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.body.grid(row=1, column=1, sticky="nsew", padx=(8, 8), pady=(2, 8))
        self.body.grid_rowconfigure(0, weight=1)
        self.body.grid_columnconfigure(0, weight=1)
        self.views = {}
        self.kinds = dict(zip(self.TABS, (MapView, View3D, WorldForm, PlayersView, FindView,
                                          FilesView)))
        self.current = self.TABS[0]

    # ------------------------------------------------------------ lista
    def on_show(self):
        self.app.bg(W.list_worlds, self._listed)

    def _listed(self, worlds):
        self.worlds = worlds
        self._fill()
        if not worlds:
            self.title_lbl.configure(text="Nenhum mundo ainda: jogue uma vez e ele aparece aqui.")
        elif self.world is None or not any(w["path"] == self.world["path"] for w in worlds):
            self.open(worlds[0])
        else:
            self.view().on_show()

    def _fill(self):
        q = self.q.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        groups = {}
        for i, w in enumerate(self.worlds):
            if q and q not in f"{w['name']} {w['owner']}".lower():
                continue
            k = (w["kind"], w["owner"])
            if k not in groups:
                groups[k] = self.tree.insert(
                    "", "end", text=("🖧 " if w["kind"] == "server" else "🎮 ") +
                    f"{w['owner']} ({w['mc']})", open=True)
            self.tree.insert(groups[k], "end", iid=f"w{i}", text=T.plain(w["name"]))
            if self.world and w["path"] == self.world["path"]:
                self.tree.selection_set(f"w{i}")

    def _picked(self, _e):
        s = self.tree.selection()
        if s and s[0].startswith("w"):
            w = self.worlds[int(s[0][1:])]
            if not self.world or w["path"] != self.world["path"]:
                self.open(w)

    def open(self, w):
        old = self.views.get(self.TABS[2])
        if old and old.dirty and not messagebox.askyesno(
                "Mundos", "Há mudanças não salvas neste mundo. Descartar?"):
            self._fill()
            return
        self.world = w
        self.title_lbl.configure(text=f"{T.plain(w['name'])}   ·   {w['owner']}   ·   {w['mc']}")
        for v in self.views.values():
            v.world_changed()
        self._fill()
        self.select(self.current)

    def view(self):
        if self.current not in self.views:
            self.views[self.current] = self.kinds[self.current](self.body, self)
        return self.views[self.current]

    def select(self, tab):
        self.current = tab
        self.seg.set(tab)
        v = self.view()
        T.only(self.views, tab)
        if self.world:
            v.on_show()

    # ------------------------------------------------------------ ações
    def locked(self):
        """Motivo para não gravar agora (jogo ou servidor com o mundo aberto), ou None."""
        on = [n for n, r in self.app.servers.items() if r.alive()] + list(self.app.starting)
        return W.is_open(self.world, on)

    def can_edit(self):
        r = self.locked() if self.world else "Escolha um mundo."
        if r:
            messagebox.showinfo("Mundos", r)
        return not r

    def edit(self, fn, done, title="Não foi possível editar o mundo"):
        """fn() em segundo plano, só se o mundo estiver fechado."""
        if not self.can_edit():
            return

        def work():
            r = self.locked()
            if r:
                raise W.WorldError(r)
            return fn()
        self.app.task(work, done, title)

    def undo(self):
        if not self.world:
            return
        m = W.last_backup(self.world["path"])
        if not m:
            messagebox.showinfo("Desfazer", "Não há edição para desfazer neste mundo.")
            return
        when = time.strftime("%d/%m %H:%M", time.localtime(m["time"]))
        if not messagebox.askyesno(
                "Desfazer", f"Desfazer '{m['what']}' ({when})?\n\nOs arquivos mexidos voltam a como "
                            "estavam antes. O que foi jogado nessa área depois disso se perde."):
            return
        path = self.world["path"]
        self.edit(lambda: W.undo(path), lambda _r: self.refresh())

    def zip(self):
        if not self.world:
            return
        w, d = dict(self.world), os.path.join(util.DATA, "copias de mundos")
        r = self.locked()
        if r and not messagebox.askyesno("Cópia do mundo", f"{r}\n\nA cópia pode sair "
                                                           "incompleta. Copiar mesmo assim?"):
            return
        self.app.task(lambda: W.zip_world(w, d, self.app.progress), lambda p: messagebox.showinfo(
            "Cópia do mundo", f"Cópia pronta:\n{p}"), "Não foi possível copiar o mundo")

    def refresh(self):
        for v in self.views.values():
            v.world_changed()
        self.view().on_show()

    def go(self, dim, x, z):
        """Mostra um lugar no mapa."""
        self.select(self.TABS[0])
        self.views[self.TABS[0]].go(dim, x, z)

    def destroy(self):
        for v in self.views.values():
            if hasattr(v, "stop"):
                v.stop()
        super().destroy()


# ====================================================================== mapa
class MapView(tk.Frame):
    def __init__(self, master, page):
        super().__init__(master, bg="#05080c")
        self.page, self.app = page, page.app
        self.dims, self.dim, self.layer = [], None, None
        self.cx = self.cz = 0.0
        self.z = 5                       # índice em SCALES
        self.tiles, self.regs, self.jobs = {}, {}, []
        self.sel = None                  # (cx0, cz0, cx1, cz1) em chunks
        self.people, self.spawn, self.drag, self._job = [], None, None, None
        self.ready_for = None
        self.picking = False
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0)
        bar.pack(fill="x")
        self.dim_menu = ctk.CTkOptionMenu(bar, values=["—"], width=150, fg_color=T.CARD,
                                          button_color=T.CARD_H, command=self._dim_picked)
        self.dim_menu.pack(side="left", padx=6, pady=5)
        self.layer_menu = ctk.CTkComboBox(bar, values=["Superfície", "120", "100", "60", "30", "0",
                                                       "-30", "-50"], width=112,
                                          command=self._layer_picked)
        self.layer_menu.pack(side="left", padx=(0, 6))
        self.layer_menu.bind("<Return>", lambda e: self._layer_picked(self.layer_menu.get()))
        self.pick_btn = btn(bar, "▦ Selecionar área", self._toggle_pick, 130)
        self.pick_btn.pack(side="left")
        btn(bar, "🎯 Ir para…", self._goto, 90).pack(side="left", padx=6)
        btn(bar, "🖼", self._export, 36).pack(side="left")
        self.info = ctk.CTkLabel(bar, text="", text_color=T.MUTED)
        self.info.pack(side="right", padx=10)
        self.selbar = ctk.CTkFrame(self, fg_color=T.CARD_H, corner_radius=0)
        self.sel_lbl = ctk.CTkLabel(self.selbar, text="", text_color=T.GOLD,
                                    font=("Segoe UI", 12, "bold"))
        self.sel_lbl.pack(side="left", padx=8, pady=4)
        for text, cmd in (("🔄 Trocar blocos", self._replace), ("🌿 Bioma", self._biome),
                          ("📋 Copiar", self._copy), ("🧊 3D", self._view3d),
                          ("♻ Regenerar", self._regen), ("✖", self._clear_sel)):
            btn(self.selbar, text, cmd, 40, fg_color=T.PANEL).pack(side="left", padx=2)
        self.cv = tk.Canvas(self, bg="#05080c", highlightthickness=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.img = self.cv.create_image(0, 0, anchor="nw")
        self.photo = None
        c = self.cv
        c.bind("<Configure>", lambda e: self.redraw())
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._move)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Shift-ButtonPress-1>", lambda e: self._press(e, True))
        c.bind("<MouseWheel>", lambda e: self._zoom(1 if e.delta > 0 else -1, e.x, e.y))
        c.bind("<Button-4>", lambda e: self._zoom(1, e.x, e.y))
        c.bind("<Button-5>", lambda e: self._zoom(-1, e.x, e.y))
        c.bind("<Motion>", self._hover)
        c.bind("<Button-3>", self._menu)
        c.bind("<Double-Button-1>", self._double)

    # ------------------------------------------------------------ mundo
    def world_changed(self):
        self.stop()
        self.ready_for, self.sel = None, None
        self.tiles.clear()
        self.regs = {}
        self.selbar.pack_forget()

    def stop(self):
        for j in self.jobs:
            j.cancel()
        self.jobs = []

    def on_show(self):
        w = self.page.world
        if self.ready_for == w["path"]:
            self._load_regions()                    # o jogo pode ter salvado mais coisas
            return
        self.ready_for = w["path"]
        self.cv.delete("mark")
        self.info.configure(text="Lendo o mundo…")

        def work():
            dims, people = W.dimensions(w["path"]), []
            for p in W.players(w):
                try:
                    pl = W.Player(p["path"], p["sub"])
                    people.append(dict(p, pos=pl.pos(), dim=pl.dim()))
                except Exception:
                    pass
            try:
                spawn = W.Settings(w["path"]).spawn()
            except Exception:
                spawn = None
            return dims, people, spawn

        def done(r):
            if self.ready_for != w["path"] or not self.winfo_exists():
                return
            self.dims, self.people, self.spawn = r
            self.dim_menu.configure(values=[d["label"] for d in self.dims] or ["—"])
            saved = self._saved()
            if not self.dims:
                self.dim_menu.set("—")
                self.dim = None
                self.info.configure(text="Este mundo não tem mapa (formato antigo ou vazio).")
                self.redraw()
                return
            dim = next((d for d in self.dims if d["id"] == saved.get("dim")), self.dims[0])
            pos = saved.get("pos") or (self.people[0]["pos"] if self.people and
                                       self.people[0]["dim"] == dim["id"] else self.spawn) or \
                [0, 0, 0]
            self.cx, self.cz = float(pos[0]), float(pos[2])
            self.z = saved.get("zoom", self.z) if isinstance(saved.get("zoom"), int) else self.z
            self.z = max(0, min(len(SCALES) - 1, self.z))
            self._set_dim(dim)
        self.app.bg(work, done)

    def _saved(self):
        s = util.read_dict(STORE).get(self.page.world["path"])
        return s if isinstance(s, dict) else {}

    def _store(self, **k):
        all_ = util.read_dict(STORE)
        all_[self.page.world["path"]] = {**self._saved(), **k}
        util.write_json(STORE, all_)

    def _dim_picked(self, label):
        d = next((d for d in self.dims if d["label"] == label), None)
        if d and d is not self.dim:
            f = {("minecraft:overworld", "minecraft:the_nether"): 1 / 8,
                 ("minecraft:the_nether", "minecraft:overworld"): 8}.get(
                (self.dim["id"], d["id"]), 1)      # mesmo lugar do outro lado do portal
            self.cx, self.cz = self.cx * f, self.cz * f
            self._set_dim(d)

    def _set_dim(self, d):
        self.dim, self.sel = d, None
        self.selbar.pack_forget()
        self.dim_menu.set(d["label"])
        self.layer = 110 if "nether" in d["id"] else None
        self.layer_menu.set("Superfície" if self.layer is None else str(self.layer))
        self.stop()
        self.tiles.clear()
        self._load_regions()

    def _layer_picked(self, v):
        try:
            layer = max(-64, min(320, int(v)))
        except ValueError:
            layer = None
        self.layer_menu.set("Superfície" if layer is None else str(layer))
        if self.dim and layer != self.layer:
            self.layer = layer
            self.stop()
            self.tiles.clear()
            self._load_regions()

    def jars(self):
        """O .jar do jogo e os dos mods da instância: é de onde saem as texturas."""
        mods = []
        if self.page.world["kind"] == "single":
            from core import instances
            md = instances.mods_dir(self.page.world["owner"])
            mods = [os.path.join(md, f) for f in (os.listdir(md) if os.path.isdir(md) else [])
                    if f.endswith(".jar")]
        return [M.game_jar(self.page.world.get("mc"))] + mods

    def _load_regions(self):
        if not self.dim or self.jobs:
            return
        self.folder = M.tile_dir(self.dim["path"], self.layer)
        self.regs = W.regions(self.dim["path"])
        need = [k for k, p in self.regs.items() if not M.fresh(self.folder, *k, p)]
        for k in need:                    # mudou no disco: a imagem na memória também não vale
            self.tiles.pop(k, None)
        need.sort(key=lambda k: (k[0] * 512 + 256 - self.cx) ** 2 + (k[1] * 512 + 256 -
                                                                    self.cz) ** 2)
        self.total, self.left = len(self.regs), len(need)
        if need:
            n = max(1, min(4, (os.cpu_count() or 2) // 2, len(need)))
            for i in range(n):
                self.jobs.append(M.Job({
                    "kind": "map", "folder": self.folder, "layer": self.layer,
                    "jars": self.jars(),
                    "regions": [[*k, self.regs[k]] for k in need[i::n]]}))
            self.after(200, self._poll, self.jobs)
        self._status()
        self.redraw()

    def _poll(self, jobs):
        if jobs is not self.jobs or not self.winfo_exists():
            return
        new = False
        for j in jobs:
            for r in j.poll():
                k = r.get("tile") or r.get("bad")
                if k:
                    self.left -= 1
                    self.tiles.pop(tuple(k), None)
                    new = True
        if all(j.done for j in jobs):
            self.jobs = []
            self.left = 0
            new = True
        else:
            self.after(200, self._poll, jobs)
        if new:
            self._status()
            self.redraw()

    def _status(self):
        self.info.configure(text=f"Desenhando o mapa… faltam {self.left} de {self.total}"
                            if self.left else f"{self.total} regiões")

    # ------------------------------------------------------------ desenho
    def scale(self):
        return SCALES[self.z]

    def to_screen(self, x, z):
        s = self.scale()
        return (x - self.cx) * s + self.cv.winfo_width() / 2, \
            (z - self.cz) * s + self.cv.winfo_height() / 2

    def to_world(self, px, py):
        s = self.scale()
        return (px - self.cv.winfo_width() / 2) / s + self.cx, \
            (py - self.cv.winfo_height() / 2) / s + self.cz

    def redraw(self):
        if self._job is None:
            self._job = self.after(8, self._draw)

    def _tile(self, k):
        """Versões da imagem da região: 512, 128 e 32 px. None = ainda não existe."""
        from PIL import Image
        if k in self.tiles:
            t = self.tiles.pop(k)                    # vai para o fim: usado há pouco
            self.tiles[k] = t
            return t
        try:
            with Image.open(M.tile_file(self.folder, *k)) as im:
                im = im.convert("RGB")
            t = {512: im, 128: im.resize((128, 128), Image.BOX), 32: im.resize((32, 32),
                                                                              Image.BOX)}
        except OSError:
            t = None
        self.tiles[k] = t
        full = [q for q, v in self.tiles.items() if v and 512 in v]
        for q in full[:-60]:                         # memória: só as 60 últimas em tamanho cheio
            del self.tiles[q][512]
        return t

    def _draw(self):
        from PIL import Image, ImageTk
        self._job = None
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        if w < 10 or not self.winfo_exists():
            return
        im = Image.new("RGB", (w, h), (5, 8, 12))
        if self.dim:
            s = self.scale()
            x0, z0 = self.to_world(0, 0)
            x1, z1 = self.to_world(w, h)
            limit = time.perf_counter() + .06
            for (rx, rz) in self.regs:
                if rx * 512 > x1 or rx * 512 + 512 < x0 or rz * 512 > z1 or rz * 512 + 512 < z0:
                    continue
                if (rx, rz) not in self.tiles and time.perf_counter() > limit:
                    self.redraw()                    # muitas de uma vez: o resto na próxima
                    continue
                t = self._tile((rx, rz))
                if not t:
                    continue
                lvl = 512 if s > .25 else 128 if s > 1 / 16 else 32
                if lvl not in t:
                    if lvl == 512:
                        self.tiles.pop((rx, rz))
                        t = self._tile((rx, rz))
                        if not t:
                            continue
                f = lvl / 512
                # só o pedaço que aparece, alinhado a pixels da imagem
                a0, b0 = max(0, int((x0 - rx * 512) * f)), max(0, int((z0 - rz * 512) * f))
                a1 = min(lvl, int((x1 - rx * 512) * f) + 2)
                b1 = min(lvl, int((z1 - rz * 512) * f) + 2)
                if a1 <= a0 or b1 <= b0:
                    continue
                px, py = self.to_screen(rx * 512 + a0 / f, rz * 512 + b0 / f)
                qx, qy = self.to_screen(rx * 512 + a1 / f, rz * 512 + b1 / f)
                px, py, qx, qy = round(px), round(py), round(qx), round(qy)
                if qx > px and qy > py:
                    part = t[lvl].crop((a0, b0, a1, b1))
                    if part.size != (qx - px, qy - py):
                        part = part.resize((qx - px, qy - py), Image.NEAREST if s >= 1 else
                                           Image.BILINEAR)
                    im.paste(part, (px, py))
        self.photo = ImageTk.PhotoImage(im)
        self.cv.itemconfigure(self.img, image=self.photo)
        self._overlay()

    def _overlay(self):
        c = self.cv
        c.delete("mark")
        if not self.dim:
            return
        w, h, s = c.winfo_width(), c.winfo_height(), self.scale()
        if s >= 2 or self.picking and s >= .5:        # grade de chunks
            x0, z0 = self.to_world(0, 0)
            x1, z1 = self.to_world(w, h)
            for cx in range(int(x0 // 16), int(x1 // 16) + 1):
                px = self.to_screen(cx * 16, 0)[0]
                c.create_line(px, 0, px, h, fill="#2b3440", tags="mark")
            for cz in range(int(z0 // 16), int(z1 // 16) + 1):
                py = self.to_screen(0, cz * 16)[1]
                c.create_line(0, py, w, py, fill="#2b3440", tags="mark")
        if self.sel:
            a, b = self._sel_box()
            c.create_rectangle(*self.to_screen(*a), *self.to_screen(*b), outline=T.GOLD, width=2,
                               fill=T.GOLD, stipple="gray12", tags="mark")
        f = ("Segoe UI", 10, "bold")

        def label(x, y, text, color):
            i = c.create_text(x, y, text=text, fill=color, font=f, anchor="s", tags="mark")
            r = c.create_rectangle(*[v + d for v, d in zip(c.bbox(i), (-3, -1, 3, 1))],
                                   fill="#101010", outline="", tags="mark")
            c.tag_lower(r, i)
        if self.spawn and self.dim["id"] == "minecraft:overworld":
            x, y = self.to_screen(self.spawn[0], self.spawn[2])
            c.create_polygon(x, y - 8, x + 7, y, x, y + 8, x - 7, y, fill="#6fe06f",
                             outline="#000000", tags="mark")
            label(x, y - 10, i18n.tr("Nascimento"), "#6fe06f")
        for p in self.people:
            if p["dim"] == self.dim["id"]:
                x, y = self.to_screen(p["pos"][0], p["pos"][2])
                c.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#ffffff", outline=T.ACCENT,
                              width=3, tags="mark")
                if s >= (.25 if len(self.people) < 8 else 4):     # muita gente: só de perto
                    label(x, y - 9, short(p["name"]), "#ffffff")
        for m in self._saved().get("marks", []):
            if m.get("dim") == self.dim["id"]:
                x, y = self.to_screen(m["pos"][0], m["pos"][1])
                c.create_rectangle(x - 9, y - 9, x + 9, y + 9, fill=m["color"],
                                   outline="#000000", tags="mark")
                c.create_text(x, y, text=(m["name"] or "?")[0].upper(), fill="#101010", font=f,
                              tags="mark")
                if s >= .25:
                    label(x, y - 12, m["name"][:24], m["color"])
        self.coord = c.create_text(w // 2, h - 8, text="", fill="#ffffff", anchor="s", tags="mark",
                                   font=("Consolas", 11, "bold"))
        self.coord_bg = c.create_rectangle(0, 0, 0, 0, fill="#101010", outline="", tags="mark")
        c.tag_lower(self.coord_bg, self.coord)

    # ------------------------------------------------------------ mouse
    def _press(self, e, pick=False):
        self.cv.focus_set()
        if self.dim and (self.picking or pick):
            x, z = self.to_world(e.x, e.y)
            self.drag = ("sel", int(x // 16), int(z // 16))
            self._move(e)
        else:
            self.drag = ("pan", e.x, e.y, self.cx, self.cz)

    def _move(self, e):
        if not self.drag:
            return
        if self.drag[0] == "pan":
            _k, x, y, cx, cz = self.drag
            self.cx, self.cz = cx - (e.x - x) / self.scale(), cz - (e.y - y) / self.scale()
            self.redraw()
        else:
            x, z = self.to_world(e.x, e.y)
            self.sel = (self.drag[1], self.drag[2], int(x // 16), int(z // 16))
            self.redraw()

    def _release(self, _e):
        if self.drag and self.drag[0] == "sel":
            self._show_sel()
        elif self.drag and self.dim:
            self._store(pos=[round(self.cx), 0, round(self.cz)], dim=self.dim["id"], zoom=self.z)
        self.drag = None

    def _zoom(self, d, px, py):
        x, z = self.to_world(px, py)
        self.z = max(0, min(len(SCALES) - 1, self.z + d))
        nx, nz = self.to_world(px, py)               # o ponto sob o mouse fica no lugar
        self.cx += x - nx
        self.cz += z - nz
        self.redraw()

    def height(self, x, z):
        k = (int(x // 512), int(z // 512))
        t = self.tiles.get(k)
        if not t:
            return None
        if "h" not in t:
            t["h"] = M.heights(self.folder, *k)
        if t["h"] is None:
            return None
        y = t["h"][(int(z // 1) - k[1] * 512) * 512 + int(x // 1) - k[0] * 512]
        return None if y == M.NONE else y

    def _hover(self, e):
        if not self.dim or not hasattr(self, "coord"):
            return
        x, z = self.to_world(e.x, e.y)
        y = self.height(x, z)
        self.cv.itemconfigure(self.coord, text=f"X {int(x // 1)}   Y {'?' if y is None else y}   "
                              f"Z {int(z // 1)}     chunk {int(x // 16)}, {int(z // 16)}")
        b = self.cv.bbox(self.coord)
        if b:
            self.cv.coords(self.coord_bg, b[0] - 8, b[1] - 2, b[2] + 8, b[3] + 3)

    def _double(self, e):
        for p in self.people:
            if p["dim"] == self.dim["id"]:
                x, y = self.to_screen(p["pos"][0], p["pos"][2])
                if abs(x - e.x) < 10 and abs(y - e.y) < 10:
                    PlayerEditor(self.page, p, self.page)
                    return

    def _menu(self, e):
        if not self.dim:
            return
        x, z = (int(v // 1) for v in self.to_world(e.x, e.y))
        y = self.height(x, z)
        y = 64 if y is None else y
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        dim = self.dim["id"]

        def clip(text):
            self.clipboard_clear()
            self.clipboard_append(text)
        m.add_command(label=f"📋 {x} {y + 1} {z}", command=lambda: clip(f"{x} {y + 1} {z}"))
        m.add_command(label="📋 Copiar comando /tp", command=lambda: clip(
            f"/execute in {dim} run tp @s {x} {y + 1} {z}"))
        m.add_separator()
        near = next((k for k in self._saved().get("marks", []) if k.get("dim") == dim and
                     abs(k["pos"][0] - x) * self.scale() < 11 and
                     abs(k["pos"][1] - z) * self.scale() < 11), None)
        if near:
            m.add_command(label=f"🗑 Apagar o waypoint '{near['name']}'",
                          command=lambda: self._del_mark(near))
        m.add_command(label="🚩 Criar waypoint aqui…", command=lambda: self._add_mark(x, z))
        if dim == "minecraft:overworld":
            m.add_command(label="💠 Nascimento do mundo aqui",
                          command=lambda: self._set_spawn(x, y + 1, z))
        if self.people:
            sub = tk.Menu(m, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
            for p in self.people[:25]:
                sub.add_command(label=p["name"],
                                command=lambda p=p: self._send_player(p, x, y + 1, z))
            m.add_cascade(label="🧍 Trazer jogador para cá", menu=sub)
        m.add_separator()
        cx, cz = x >> 4, z >> 4
        if self.page.clip:
            m.add_command(label="📥 Colar os chunks copiados aqui",
                          command=lambda: self._paste(cx, cz))
        m.add_command(label="🧬 NBT deste chunk", command=lambda: self._chunk_nbt(cx, cz))
        m.add_command(label="🧬 NBT das entidades deste chunk",
                      command=lambda: self._chunk_nbt(cx, cz, "entities"))
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------ waypoints e lugares
    def go(self, dim, x, z):
        def run():
            if not self.dims:
                if self.winfo_exists() and self.ready_for:
                    self.after(150, run)
                return
            d = next((d for d in self.dims if d["id"] == dim), None)
            self.cx, self.cz, self.z = float(x), float(z), 7
            if d and d is not self.dim:
                self._set_dim(d)
            self.redraw()
        run()

    def _goto(self):
        v = _ask(self, "Ir para…", "Coordenadas (X Z ou X Y Z):") if self.dim else None
        try:
            n = [float(p) for p in (v or "").replace(",", " ").split()]
        except ValueError:
            n = []
        if len(n) in (2, 3):
            self.cx, self.cz = n[0], n[-1]
            self.redraw()

    def _add_mark(self, x, z):
        name = _ask(self, "Waypoint", "Nome do lugar:")
        if name and name.strip():
            marks = self._saved().get("marks", [])
            marks.append({"name": name.strip(), "pos": [x, z], "dim": self.dim["id"],
                          "color": MARKS[len(marks) % len(MARKS)]})
            self._store(marks=marks)
            self.redraw()

    def _del_mark(self, mark):
        self._store(marks=[m for m in self._saved().get("marks", []) if m != mark])
        self.redraw()

    def _set_spawn(self, x, y, z):
        path = self.page.world["path"]

        def work():
            s = W.Settings(path)
            s.set_spawn((x, y, z))
            s.save()

        def done(_r):
            self.spawn = [x, y, z]
            self.redraw()
        self.page.edit(work, done)

    def _send_player(self, p, x, y, z):
        path, dim = self.page.world["path"], self.dim["id"]

        def work():
            pl = W.Player(p["path"], p["sub"])
            pl.set_pos((x + .5, y, z + .5))
            pl.set_dim(dim)
            pl.save(path)

        def done(_r):
            p["pos"], p["dim"] = [x + .5, y, z + .5], dim
            self.redraw()
        self.page.edit(work, done)

    def _chunk_nbt(self, cx, cz, kind="region"):
        dim, path = self.dim["path"], self.page.world["path"]
        try:
            W.chunk_file(dim, cx, cz, kind)
        except Exception as e:
            messagebox.showinfo("NBT", str(e))
            return
        NbtEditor(self, W.region_path(dim, cx >> 5, cz >> 5, kind), self.page.locked,
                  on_saved=self._load_regions,
                  io=(lambda: W.chunk_file(dim, cx, cz, kind),
                      lambda root, info: W.save_chunk(path, root, info)),
                  title=f"chunk {cx}, {cz}")

    # ------------------------------------------------------------ seleção
    def _toggle_pick(self):
        self.picking = not self.picking
        self.pick_btn.configure(fg_color=T.ACCENT if self.picking else T.CARD)
        self.cv.configure(cursor="crosshair" if self.picking else "fleur")
        self.redraw()

    def _area(self):
        a = self.sel
        return min(a[0], a[2]), min(a[1], a[3]), max(a[0], a[2]), max(a[1], a[3])

    def _sel_box(self):
        x0, z0, x1, z1 = self._area()
        return (x0 * 16, z0 * 16), (x1 * 16 + 16, z1 * 16 + 16)

    def _show_sel(self):
        x0, z0, x1, z1 = self._area()
        self.sel_lbl.configure(text=f"{x1 - x0 + 1} × {z1 - z0 + 1} chunks")
        self.selbar.pack(fill="x", before=self.cv)

    def _clear_sel(self):
        self.sel = None
        self.selbar.pack_forget()
        self.redraw()

    def _changed(self, text):
        self.app.status.configure(text=text)
        self._load_regions()

    def _regen(self):
        x0, z0, x1, z1 = area = self._area()
        if not messagebox.askyesno(
                "Regenerar chunks", f"Apagar {(x1 - x0 + 1) * (z1 - z0 + 1)} chunks (construções, "
                                    "baús e bichos)? O jogo gera o terreno de novo quando alguém "
                                    "passar por lá.\n\nUma cópia fica guardada: dá para "
                                    "Desfazer.", icon="warning"):
            return
        path, dim = self.page.world["path"], self.dim["path"]
        self.page.edit(lambda: W.delete_chunks(path, dim, area, self.app.progress),
                       lambda n: self._changed(f"{n} chunks apagados"))

    def _replace(self):
        d = _Fields(self, "Trocar blocos", [
            ("old", "Bloco que sai (ex.: stone)", ""), ("new", "Bloco que entra (ex.: air)", ""),
            ("y0", "Da altura Y", "-64"), ("y1", "até a altura Y", "320")])
        v = d.result
        if not v:
            return
        try:
            y0, y1 = sorted((int(v["y0"]), int(v["y1"])))
            W.parse_state(v["old"]), W.parse_state(v["new"])
        except (ValueError, W.WorldError) as e:
            messagebox.showinfo("Trocar blocos", str(e) if isinstance(e, W.WorldError) else
                                "A altura precisa ser um número.")
            return
        path, dim, area = self.page.world["path"], self.dim["path"], self._area()
        self.page.edit(lambda: W.replace_blocks(path, dim, area, v["old"], v["new"], y0, y1,
                                                self.app.progress),
                       lambda n: self._changed(f"{n} blocos trocados"))

    def _biome(self):
        v = _ask(self, "Trocar o bioma", "Bioma novo (ex.: cherry_grove):")
        if v and v.strip():
            path, dim, area = self.page.world["path"], self.dim["path"], self._area()
            self.page.edit(lambda: W.set_biome(path, dim, area, v, self.app.progress),
                           lambda n: self._changed(f"Bioma trocado em {n} chunks"))

    def _copy(self):
        self.page.clip = {"dim": self.dim["path"], "area": self._area(),
                          "world": dict(self.page.world)}
        self.app.status.configure(text="Copiado. Clique com o botão direito no destino (pode ser "
                                       "outro mundo) e escolha Colar.")

    def _paste(self, cx, cz):
        c = self.page.clip
        x0, z0, x1, z1 = c["area"]
        if not messagebox.askyesno(
                "Colar chunks", f"Colar {x1 - x0 + 1} × {z1 - z0 + 1} chunks a partir do chunk "
                                f"{cx}, {cz}? O que está nesse lugar é substituído.\n\nUma cópia "
                                "fica guardada: dá para Desfazer."):
            return
        path, dim = self.page.world["path"], self.dim["path"]
        self.page.edit(lambda: W.copy_chunks(c["dim"], c["area"], path, dim, (cx, cz),
                                             self.app.progress),
                       lambda n: self._changed(f"{n} chunks colados"))

    def _view3d(self):
        self.page.select(self.page.TABS[1])

    def _export(self):
        """Salva o mapa como imagem: a seleção, ou tudo."""
        if not self.dim or not self.regs:
            return
        if self.sel:
            (x0, z0), (x1, z1) = self._sel_box()
        else:
            xs, zs = [k[0] for k in self.regs], [k[1] for k in self.regs]
            x0, z0, x1, z1 = min(xs) * 512, min(zs) * 512, max(xs) * 512 + 512, max(zs) * 512 + 512
        f = 1
        while (x1 - x0) // f * ((z1 - z0) // f) > 100_000_000:
            f *= 2
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")],
                                            initialfile=f"{util.safe_name(self.page.world['name'])}"
                                                        ".png")
        if not path:
            return
        folder, regs = self.folder, list(self.regs)

        def work():
            from PIL import Image
            im = Image.new("RGB", ((x1 - x0) // f, (z1 - z0) // f), (5, 8, 12))
            for rx, rz in regs:
                try:
                    with Image.open(M.tile_file(folder, rx, rz)) as t:
                        t = t.convert("RGB")
                except OSError:
                    continue
                if f > 1:
                    t = t.resize((512 // f, 512 // f), Image.BOX)
                im.paste(t, ((rx * 512 - x0) // f, (rz * 512 - z0) // f))
            im.save(path)
        self.app.task(work, lambda _r: messagebox.showinfo("Mapa", f"Imagem salva:\n{path}"),
                      "Não foi possível salvar a imagem")


class _Fields(ctk.CTkToplevel):
    """Pergunta vários textos de uma vez. result = {chave: texto} ou None."""

    def __init__(self, master, title, fields):
        super().__init__(master, fg_color=T.BG)
        self.title(title)
        self.result, self.e = None, {}
        for key, label, value in fields:
            ctk.CTkLabel(self, text=label).pack(anchor="w", padx=16, pady=(10, 0))
            self.e[key] = ctk.CTkEntry(self, width=340)
            self.e[key].insert(0, value)
            self.e[key].pack(padx=16)
        btn(self, "OK", self._ok, 120, fg_color=T.ACCENT).pack(pady=14)
        self.bind("<Return>", lambda e: self._ok())
        self.transient(master.winfo_toplevel())
        self.after(50, lambda: self.winfo_exists() and next(iter(self.e.values())).focus_set())
        self.grab_set()
        self.wait_window()

    def _ok(self):
        self.result = {k: e.get().strip() for k, e in self.e.items()}
        self.destroy()


# ====================================================================== vista 3D
class View3D(tk.Frame):
    """Maquete da área (a selecionada no mapa ou a do centro dele), com os blocos do jogo."""
    MAX = 256
    DEPTHS = {"Fundo raso": 12, "Fundo médio": 40, "Até o fim do mundo": 500}

    def __init__(self, master, page):
        super().__init__(master, bg="#0b1622")
        self.page, self.app = page, page.app
        self.turn, self.photo, self.base, self.zoom, self._n = 0, None, None, None, 0
        self.off, self.job, self.key, self.small = [0, 0], None, None, {}
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0)
        bar.pack(fill="x")
        btn(bar, "⟲ Girar", lambda: self._turn(1), 80).pack(side="left", padx=6, pady=5)
        btn(bar, "⟳ Girar", lambda: self._turn(3), 80).pack(side="left")
        self.depth = ctk.CTkOptionMenu(bar, values=list(self.DEPTHS), width=135, height=28,
                                       command=lambda _v: self.on_show())
        self.depth.pack(side="left", padx=6)
        self.cut = ctk.CTkEntry(bar, width=105, height=28, placeholder_text="Cortar no Y…")
        self.cut.pack(side="left")
        self.cut.bind("<Return>", lambda e: self.on_show())
        btn(bar, "💾 Imagem", self._save, 90).pack(side="left", padx=6)
        self.info = ctk.CTkLabel(bar, text="", text_color=T.MUTED)
        self.info.pack(side="right", padx=10)
        self.cv = tk.Canvas(self, bg="#0b1622", highlightthickness=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.d = (0, 0, 0, 0)
        self.cv.bind("<Configure>", lambda e: self._show())
        self.cv.bind("<ButtonPress-1>", lambda e: setattr(self, "d", (e.x, e.y, *self.off)))
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<MouseWheel>", lambda e: self._zoom(1.25 if e.delta > 0 else .8, e))
        self.cv.bind("<Button-4>", lambda e: self._zoom(1.25, e))
        self.cv.bind("<Button-5>", lambda e: self._zoom(.8, e))
        self.bind("<Destroy>", lambda e: self._stop())

    def _stop(self):
        self._n += 1
        if self.job:
            self.job.cancel()
            self.job = None

    def world_changed(self):
        self._stop()
        self.base = self.key = None
        self.cv.delete("all")

    def _drag(self, e):
        x, y, a, b = self.d
        self.off = [a + e.x - x, b + e.y - y]
        self._show()

    def _zoom(self, f, e):
        if self.base is None or not self.zoom:
            return
        new = max(.05, min(6, self.zoom * f))
        f = new / self.zoom                     # o ponto embaixo do mouse fica parado
        mx, my = e.x - self.cv.winfo_width() / 2, e.y - self.cv.winfo_height() / 2
        self.off = [mx - (mx - self.off[0]) * f, my - (my - self.off[1]) * f]
        self.zoom = new
        self._show()

    def _turn(self, n):
        self.turn = (self.turn + n) % 4
        self.on_show()

    def on_show(self):
        mp = self.page.views.get(self.page.TABS[0])
        if mp is None or not mp.dim or mp.ready_for != self.page.world["path"]:
            self.info.configure(text="Abra o mapa primeiro e escolha uma área.")
            return
        if mp.sel:
            (x0, z0), (x1, z1) = mp._sel_box()
        else:
            x0, z0 = int(mp.cx // 16) * 16 - 64, int(mp.cz // 16) * 16 - 64
            x1, z1 = x0 + 128, z0 + 128
        cut = x1 - x0 > self.MAX or z1 - z0 > self.MAX
        x1, z1 = min(x1, x0 + self.MAX), min(z1, z0 + self.MAX)
        try:
            ymax = int(self.cut.get())
        except ValueError:
            ymax = None
        # nada mudou (nem no disco): a imagem que já está na tela serve
        stamp = []
        for rz in range(z0 >> 9, (z1 - 1 >> 9) + 1):
            for rx in range(x0 >> 9, (x1 - 1 >> 9) + 1):
                try:
                    stamp.append(os.path.getmtime(mp.regs[rx, rz]))
                except (OSError, KeyError):
                    stamp.append(0)
        key = (mp.dim["path"], mp.layer, x0, z0, x1, z1, self.turn, ymax, self.depth.get(), *stamp)
        if key == self.key and (self.base is not None or self.job):
            return
        self._stop()
        self.key = key
        text = f"X {x0} a {x1 - 1}   Z {z0} a {z1 - 1}"
        if cut:
            text += "   ·   " + i18n.tr("mostrando só os primeiros 16 × 16 chunks")
        self.info.configure(text="Montando a vista 3D…")
        self.job = M.Job({"kind": "3d", "regions": os.path.join(mp.dim["path"], "region"),
                          "box": [x0, z0, x1, z1], "turn": self.turn, "layer": mp.layer,
                          "ymax": ymax, "depth": next((v for k, v in self.DEPTHS.items()
                                         if self.depth.get() in (k, i18n.tr(k))), 12),
                          "jars": mp.jars(),
                          "out": os.path.join(M.CACHE, f"vista-{os.getpid()}-{self._n}.png")})
        self.after(120, self._poll, self._n, text)

    def _poll(self, n, text):
        if n != self._n or not self.winfo_exists():
            return
        for r in self.job.poll():
            if "progress" in r:
                self.info.configure(text=i18n.tr("Montando a vista 3D…") +
                                    f" {int(r['progress'] * 100)}%")
            elif r.get("empty"):
                self.base = None
                text = i18n.tr("Nada foi gerado nessa área ainda.")
            elif r.get("error"):
                self.base = None
                text = r["error"]
            elif r.get("image"):
                from PIL import Image
                try:
                    with Image.open(r["image"]) as im:
                        self.base = im.convert("RGB")
                    os.remove(r["image"])
                except OSError as e:
                    self.base, text = None, str(e)
                self.zoom, self.off, self.small = None, [0, 0], {}
                self._show()
        if self.job.done:
            self.job = None
            self.info.configure(text=text)
            if self.base is None:
                self.cv.delete("all")
            return
        self.after(120, self._poll, n, text)

    def _show(self):
        """Só o pedaço visível é ampliado: arrastar e dar zoom continuam leves."""
        from PIL import Image, ImageTk
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        self.cv.delete("all")
        if self.base is None or w < 20:
            return
        bw, bh = self.base.size
        if self.zoom is None:
            self.zoom = min(w / bw, h / bh, 3)
        s = self.zoom
        left, top = w / 2 + self.off[0] - bw * s / 2, h / 2 + self.off[1] - bh * s / 2
        x0, y0 = max(0, -left / s), max(0, -top / s)
        x1, y1 = min(bw, (w - left) / s), min(bh, (h - top) / s)
        size = int((x1 - x0) * s), int((y1 - y0) * s)
        if x1 <= x0 or y1 <= y0 or min(size) < 1:
            return
        # longe: parte de uma cópia já reduzida, para não borrar nem pesar
        f = 1
        while s * f * 2 <= 1 and f < 8:
            f *= 2
        if f not in self.small:
            self.small[f] = self.base if f == 1 else self.base.reduce(f)
        im = self.small[f].resize(size, Image.BILINEAR if s < 1 else Image.NEAREST,
                                  (x0 / f, y0 / f, min(x1 / f, self.small[f].width),
                                   min(y1 / f, self.small[f].height)))
        self.photo = ImageTk.PhotoImage(im)
        self.cv.create_image(max(0, left), max(0, top), image=self.photo, anchor="nw")

    def _save(self):
        if self.base is None:
            return
        p = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")])
        if p:
            self.base.save(p)


# ====================================================================== configurações do mundo
class WorldForm(ctk.CTkFrame):
    DIFFS = {"peaceful": "Pacífico", "easy": "Fácil", "normal": "Normal", "hard": "Difícil"}

    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page, self.app, self.s, self.dirty = page, page.app, None, False
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0)
        bar.pack(fill="x")
        self.save_btn = btn(bar, "💾 Salvar mundo", self.save, 130, fg_color=T.GOLD,
                            hover_color=T.GREEN_H, text_color=T.GOLD_TXT)
        self.save_btn.pack(side="right", padx=8, pady=5)
        self.msg = ctk.CTkLabel(bar, text="", text_color=T.MUTED)
        self.msg.pack(side="left", padx=10)
        self.area = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.area.pack(fill="both", expand=True)

    def world_changed(self):
        self.s, self.dirty = None, False

    def on_show(self):
        if self.s is not None:
            return
        for w in self.area.winfo_children():
            w.destroy()
        try:
            self.s = W.Settings(self.page.world["path"])
        except Exception as e:
            util.log_error()
            self.msg.configure(text=f"Não consegui ler o mundo: {e}")
            return
        r = self.page.locked()
        self.msg.configure(text=("🔒 " + i18n.tr(r)) if r else "")
        self._build()

    def touch(self, *_a):
        self.dirty = True
        self.msg.configure(text="Mudanças não salvas")

    def _card(self, title):
        ctk.CTkLabel(self.area, text=title, font=("Segoe UI", 15, "bold"),
                     text_color=T.GOLD).pack(anchor="w", padx=8, pady=(10, 2))
        f = ctk.CTkFrame(self.area, fg_color=T.CARD, corner_radius=12)
        f.pack(fill="x", padx=6)
        f.grid_columnconfigure((1, 3), weight=1)
        return f

    def _put(self, f, i, label, widget):
        ctk.CTkLabel(f, text=label).grid(row=i // 2, column=i % 2 * 2, sticky="w", padx=(14, 8),
                                         pady=6)
        widget.grid(row=i // 2, column=i % 2 * 2 + 1, sticky="w", padx=(0, 14))

    def _entry(self, f, value, width=170):
        e = ctk.CTkEntry(f, width=width)
        e.insert(0, str(value))
        e.bind("<KeyRelease>", self.touch)
        return e

    def _build(self):
        s, self.v = self.s, {}
        f, i = self._card("Mundo"), 0
        self.v["name"] = self._entry(f, s.get("name", ""), 240)
        self._put(f, i, "Nome", self.v["name"])
        modes = {i18n.tr(v): k for k, v in W.GAMEMODES.items()}
        diffs = {i18n.tr(v): k for k, v in self.DIFFS.items()}
        self.maps = {"mode": modes, "difficulty": diffs}
        for key, label in (("mode", "Modo de jogo padrão"), ("difficulty", "Dificuldade")):
            if s.has(key):
                i += 1
                o = ctk.CTkOptionMenu(f, values=list(self.maps[key]), command=self.touch)
                o.set(next((n for n, k in self.maps[key].items() if k == s.get(key)), "?"))
                self.v[key] = o
                self._put(f, i, label, o)
        for key, label in (("commands", "Permitir comandos (cheats)"), ("hardcore", "Hardcore"),
                           ("locked", "Travar a dificuldade"), ("raining", "Chovendo"),
                           ("thundering", "Trovejando")):
            if s.has(key):
                i += 1
                sw = ctk.CTkSwitch(f, text="", command=self.touch)
                sw.select() if s.get(key) else sw.deselect()
                self.v[key] = sw
                self._put(f, i, label, sw)
        if s.has("day"):
            i += 1
            t = int(s.get("day", 0))
            row = ctk.CTkFrame(f, fg_color="transparent")
            self.v["day"] = self._entry(row, t // 24000, 80)
            self.v["day"].pack(side="left")
            ctk.CTkLabel(row, text="  hora ").pack(side="left")
            m = (t % 24000 * 60 // 1000 + 360) % 1440
            self.v["hour"] = self._entry(row, f"{m // 60:02}:{m % 60:02}", 70)
            self.v["hour"].pack(side="left")
            self._put(f, i, "Dia", row)
        if s.spawn():
            i += 1
            self.v["spawn"] = self._entry(f, " ".join(str(int(v)) for v in s.spawn()))
            self._put(f, i, "Nascimento (X Y Z)", self.v["spawn"])
        if s.has("seed"):
            i += 1
            e = self._entry(f, s.get("seed"), 210)
            e.configure(state="readonly")
            self._put(f, i, "Seed", e)
        rules = s.rules()
        if not rules:
            return
        f = self._card("Regras do jogo (gamerules)")
        self.rules = {}
        for i, (name, val) in enumerate(rules.items()):
            short = name.replace("minecraft:", "")
            if isinstance(val, bool):
                w = ctk.CTkSwitch(f, text="", width=46, command=self.touch)
                w.select() if val else w.deselect()
            else:
                w = self._entry(f, val, 90)
            self.rules[name] = (val, w)
            k = ctk.ScalingTracker.get_widget_scaling(self)
            tk.Label(f, text=short, bg=T.CARD, fg=T.CREAM, font=("Segoe UI", -round(13 * k))).grid(
                row=i // 2, column=i % 2 * 2, sticky="w", padx=(14, 8), pady=3)
            w.grid(row=i // 2, column=i % 2 * 2 + 1, sticky="w", padx=(0, 14))

    def save(self):
        if self.s is None or not self.page.can_edit():
            return
        try:                                     # confere tudo antes de mudar qualquer coisa
            spawn = [int(float(p)) for p in self.v["spawn"].get().replace(",", " ").split()] \
                if "spawn" in self.v else None
            day = hour = None
            if "day" in self.v:
                day = int(self.v["day"].get())
                hh, _, mm = self.v["hour"].get().partition(":")
                hour = int(hh) * 60 + int(mm or 0)
            rules = {n: bool(w.get()) if isinstance(v, bool) else
                     int(w.get()) if isinstance(v, int) else w.get()
                     for n, (v, w) in getattr(self, "rules", {}).items()} if self.s.rules() else {}
            if spawn is not None and len(spawn) != 3 or day is not None and (
                    day < 0 or not 0 <= hour < 1440):
                raise ValueError
        except ValueError:
            messagebox.showinfo("Mundos", "Confira os números: o dia, a hora (ex.: 12:00), o "
                                          "nascimento (X Y Z) e as regras.")
            return
        try:
            s = W.Settings(self.page.world["path"])    # do disco de novo: pode ter jogado depois
            s.set("name", self.v["name"].get())
            for k in ("mode", "difficulty"):
                if k in self.v and self.v[k].get() in self.maps[k]:
                    s.set(k, self.maps[k][self.v[k].get()])
            for k in ("commands", "hardcore", "locked", "raining", "thundering"):
                if k in self.v:
                    on = int(self.v[k].get())
                    if on != int(bool(s.get(k))):
                        s.set(k, on)
                        if k in ("raining", "thundering"):   # senão o jogo troca no tick seguinte
                            if s.has("clear_time"):
                                s.set("clear_time", 0 if on else 12000)
                            if s.has("rain_time" if k == "raining" else "thunder_time"):
                                s.set("rain_time" if k == "raining" else "thunder_time", 12000)
            if day is not None:
                s.set("day", day * 24000 + (hour - 360) % 1440 * 1000 // 60)
            if spawn and spawn != [int(v) for v in s.spawn() or []]:
                s.set_spawn(spawn)
            for n, v in rules.items():
                if v != self.rules[n][0]:
                    s.set_rule(n, v)
            s.save()
        except Exception as e:
            util.log_error()
            messagebox.showerror("Mundos", f"Não foi possível salvar:\n{e}")
            return
        self.s, self.dirty = None, False
        self.on_show()
        self.msg.configure(text="✔ Salvo. Se não gostar, use Desfazer.")


# ====================================================================== jogadores
class PlayersView(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        self.area = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.area.pack(fill="both", expand=True)

    def world_changed(self):
        pass

    def on_show(self):
        w = self.page.world

        def work():
            out = []
            for p in W.players(w):
                try:
                    pl = W.Player(p["path"], p["sub"])
                    out.append(dict(p, pos=pl.pos(), dim=pl.dim(), hp=pl.num("Health", 20),
                                    xp=pl.num("XpLevel"), mode=pl.num("playerGameType"),
                                    n=len(pl.items())))
                except Exception:
                    out.append(dict(p, pos=None))
            return out
        self.page.app.bg(work, lambda r: self.winfo_exists() and self.page.world is w and
                         self._show(r))

    def _show(self, people):
        for c in self.area.winfo_children():
            c.destroy()
        if not people:
            ctk.CTkLabel(self.area, text="Nenhum jogador entrou neste mundo ainda.",
                         text_color=T.MUTED).pack(pady=30)
        for p in people:
            r = ctk.CTkFrame(self.area, fg_color=T.CARD, corner_radius=10)
            r.pack(fill="x", padx=4, pady=3)
            ctk.CTkLabel(r, text=short(p["name"]), font=("Segoe UI", 14, "bold"),
                         text_color=T.CREAM).pack(side="left", padx=12, pady=9)
            btn(r, "✏ Editar", lambda p=p: PlayerEditor(self.page, p, self.page), 90,
                fg_color=T.ACCENT).pack(side="right", padx=8)
            if p["pos"] is None:
                ctk.CTkLabel(r, text="arquivo danificado", text_color=T.RED).pack(side="left")
                continue
            btn(r, "🗺", lambda p=p: self.page.go(p["dim"], p["pos"][0], p["pos"][2]), 36).pack(
                side="right")
            x, y, z = (int(v // 1) for v in p["pos"])
            ctk.CTkLabel(r, text_color=T.MUTED, text="   ".join((
                f"❤ {p['hp']:.0f}", f"⭐ {p['xp']}", i18n.tr(W.GAMEMODES.get(p["mode"], "?")),
                f"📍 {x} {y} {z}", i18n.tr(W.DIM_NAMES.get(p["dim"], p["dim"])),
                i18n.tr(f"{p['n']} itens")))).pack(side="left", padx=6)


# ====================================================================== procurar
class FindView(ctk.CTkFrame):
    MODES = {"Itens, baús e bichos": "thing", "Blocos": "block"}

    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page, self.job = page, None
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0)
        bar.pack(fill="x")
        self.q = ctk.CTkEntry(bar, width=250,
                              placeholder_text="ex.: elytra, villager, texto de placa…")
        self.q.pack(side="left", padx=8, pady=6)
        self.q.bind("<Return>", lambda e: self.start())
        self.modes = {i18n.tr(k): v for k, v in self.MODES.items()}
        self.mode = ctk.CTkSegmentedButton(bar, values=list(self.modes))
        self.mode.set(next(iter(self.modes)))
        self.mode.pack(side="left")
        self.go_btn = btn(bar, "🔎 Procurar", self.start, 100, fg_color=T.ACCENT)
        self.go_btn.pack(side="left", padx=8)
        self.info = ctk.CTkLabel(bar, text="Clique duas vezes num resultado para ver no mapa",
                                 text_color=T.MUTED)
        self.info.pack(side="right", padx=10)
        box = tk.Frame(self, bg=T.BG)
        box.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("n", "pos", "dim")
        self.tree = ttk.Treeview(box, style=T.tree_style(self), columns=cols,
                                 show="tree headings")
        for c, t, wd in (("#0", "Onde está", 260), ("n", "Quantos", 90),
                         ("pos", "X Y Z", 180), ("dim", "Dimensão", 160)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=wd)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self._open)
        self.hits = {}

    def world_changed(self):
        self.stop()
        self.tree.delete(*self.tree.get_children())
        self.hits.clear()

    def on_show(self):
        pass

    def stop(self):
        if self.job:
            self.job.cancel()
            self.job = None
            self.go_btn.configure(text="🔎 Procurar")

    def start(self):
        if self.job:
            self.stop()
            self.info.configure(text="Busca parada")
            return
        text = self.q.get().strip().lower().replace(" ", "_") if self.modes[
            self.mode.get()] == "block" else self.q.get().strip().lower()
        if len(text) < 2:
            self.info.configure(text="Escreva pelo menos 2 letras")
            return
        self.world_changed()
        dims = [[d["id"], d["path"]] for d in W.dimensions(self.page.world["path"])]
        self.job = M.Job({"kind": "find", "text": text, "mode": self.modes[self.mode.get()],
                          "dims": dims})
        self.go_btn.configure(text="■ Parar")
        self.info.configure(text="Procurando…")
        self._poll(self.job)

    def _poll(self, job):
        if job is not self.job or not self.winfo_exists():
            return
        frac = None
        for r in job.poll():
            if "hit" in r:
                h = r["hit"]
                iid = self.tree.insert("", "end", text=h["what"].replace("minecraft:", ""), values=(
                    h["n"] or "", " ".join(map(str, h["pos"])),
                    i18n.tr(W.DIM_NAMES.get(h["dim"], h["dim"]))))
                self.hits[iid] = h
            frac = r.get("progress", frac)
            if r.get("full"):
                messagebox.showinfo("Procurar", "Achei 5000 lugares e parei. Procure algo mais "
                                                "específico.")
        if job.done:
            self.job = None
            self.go_btn.configure(text="🔎 Procurar")
            self.info.configure(text=f"{len(self.hits)} lugares encontrados")
            return
        if frac is not None:
            self.info.configure(text=f"Procurando… {frac * 100:.0f}%")
        self.after(200, self._poll, job)

    def _open(self, _e):
        h = self.hits.get((self.tree.selection() or [""])[0])
        if h:
            self.page.go(h["dim"], h["pos"][0], h["pos"][2])


# ====================================================================== arquivos NBT
class FilesView(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=0)
        bar.pack(fill="x")
        btn(bar, "📂 Abrir outro arquivo…", self._other, 160).pack(side="left", padx=8, pady=5)
        ctk.CTkLabel(bar, text="Clique duas vezes para editar. Para um chunk, clique com o botão "
                               "direito no mapa.", text_color=T.MUTED).pack(side="left", padx=8)
        box = tk.Frame(self, bg=T.BG)
        box.pack(fill="both", expand=True, pady=(6, 0))
        self.tree = ttk.Treeview(box, style=T.tree_style(self), show="tree")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-1>", self._open)
        self.files = {}

    def world_changed(self):
        self.tree.delete(*self.tree.get_children())

    def on_show(self):
        w = self.page.world

        def done(files):
            if self.page.world is not w or not self.winfo_exists():
                return
            self.tree.delete(*self.tree.get_children())
            self.files, dirs = {}, {}
            for p in files:
                d, name = os.path.split(os.path.relpath(p, w["path"]))
                if d and d not in dirs:
                    dirs[d] = self.tree.insert("", "end", text="📁 " + d.replace(os.sep, "/"),
                                               open=d in ("data", "playerdata"))
                self.files[self.tree.insert(dirs.get(d, ""), "end", text="🧬 " + name)] = p
        self.page.app.bg(lambda: W.nbt_files(w["path"]), done)

    def _open(self, _e):
        p = self.files.get((self.tree.selection() or [""])[0])
        if p:
            NbtEditor(self, p, self.page.locked)

    def _other(self):
        p = filedialog.askopenfilename(filetypes=[
            ("NBT", "*.dat *.dat_old *.nbt *.schem *.schematic *.litematic"),
            ("Todos os arquivos", "*.*")])
        if p:
            NbtEditor(self, p)
