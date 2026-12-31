"""Editor de jogador com cara de inventário do Minecraft: clique num espaço para trocar o item."""
import io
import os
import re
import tkinter as tk
import zipfile
from tkinter import messagebox

import customtkinter as ctk

from core import i18n, nbt, util, world as W, worldmap as M

from . import theme as T
from .nbt_view import MC_BG, MC_DARK, MC_SLOT, MC_TEXT, NbtEditor, _tooltip, item_name


class Items:
    """Nomes e figuras dos itens, tirados do .jar do jogo que já está no computador."""
    _made = {}

    @classmethod
    def of(cls, mc):
        jar = M.game_jar(mc)
        if jar not in cls._made:
            cls._made[jar] = cls(jar)
        return cls._made[jar]

    def __init__(self, jar):
        self.ids, self.tex, self.zip, self.cache = [], {}, None, {}
        if not jar:
            return
        try:
            self.zip = zipfile.ZipFile(jar)
            ids = set()
            for n in self.zip.namelist():
                m = re.match(r"assets/minecraft/textures/(item|block)/([a-z0-9_]+)\.png$", n)
                if m:
                    self.tex[m[1], m[2]] = n
                m = re.match(r"assets/minecraft/(?:items|models/item)/([a-z0-9_]+)\.json$", n)
                if m:
                    ids.add(m[1])
            self.ids = sorted(ids)
        except (OSError, zipfile.BadZipFile):
            util.log_error()

    def image(self, iid, size):
        """PIL da figura do item, ou None."""
        k = (iid, size)
        if k not in self.cache:
            from PIL import Image
            n, im = iid.partition(":")[2], None
            for kind, name in [("item", n), ("block", n)] + [
                    ("item", n + s) for s in ("_00", "_standby")] + [
                    ("block", n + s) for s in ("_front", "_side", "_top", "_0")] + [
                    ("block", re.sub(r"_(stairs|slab|wall|fence|fence_gate|button|"
                                     r"pressure_plate)$", s, n)) for s in ("", "_planks", "s")]:
                if (kind, name) in self.tex:
                    try:
                        im = Image.open(io.BytesIO(self.zip.read(self.tex[kind, name]))).convert(
                            "RGBA")
                        im = im.crop((0, 0, im.width, min(im.width, im.height))).resize(
                            (size, size), Image.NEAREST)
                    except Exception:
                        im = None
                    break
            self.cache[k] = im
        return self.cache[k]


class PlayerEditor(ctk.CTkToplevel):
    """p = {name, path, sub}; page precisa de world, locked() e can_edit()."""

    def __init__(self, master, p, page):
        super().__init__(master, fg_color=T.BG)
        self.p, self.page, self.dirty = p, page, False
        self.world = dict(page.world)
        self.title(f"Jogador — {p['name']}")
        try:
            self.mtime = T.file_mtime(p["path"])
            self.pl = W.Player(p["path"], p["sub"])
        except Exception as e:
            messagebox.showerror("Jogador", f"Não consegui ler os dados:\n{e}", parent=master)
            self.after(10, self.destroy)
            return
        self.items = Items.of(self.world.get("mc"))
        self.k = ctk.ScalingTracker.get_window_scaling(self)
        self.photos = {}
        head = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=0)
        head.pack(fill="x")
        ctk.CTkLabel(head, text=p["name"], font=("Segoe UI", 18, "bold"),
                     text_color=T.GOLD).pack(side="left", padx=14, pady=8)
        ctk.CTkButton(head, text="💾 Salvar", width=100, fg_color=T.GOLD, hover_color=T.GREEN_H,
                      text_color=T.GOLD_TXT, command=self.save).pack(side="right", padx=10)
        ctk.CTkButton(head, text="🧬 NBT", width=70, fg_color=T.PANEL, hover_color=T.CARD_H,
                      command=self._nbt).pack(side="right")
        self.msg = ctk.CTkLabel(self, text="", text_color="#ffb14a")
        self.msg.pack(anchor="w", padx=14)
        r = page.locked()
        if r:
            self.msg.configure(text="🔒 " + i18n.tr(r))
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(padx=12, pady=(0, 12))
        self._stats(body)
        self._inventory(body)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(120, self.lift)

    # ------------------------------------------------------------ vida, xp, lugar
    def _stats(self, body):
        f = ctk.CTkFrame(body, fg_color=T.CARD, corner_radius=12)
        f.pack(side="left", fill="y", padx=(0, 12))
        pl, self.v = self.pl, {}

        def entry(key, label, value):
            ctk.CTkLabel(f, text=label).pack(anchor="w", padx=12, pady=(6, 0))
            e = ctk.CTkEntry(f, width=180)
            e.insert(0, value)
            e.bind("<KeyRelease>", lambda _e: self.touch())
            e.pack(padx=12)
            self.v[key] = e
        entry("hp", "Vida (20 = cheia)", f"{pl.num('Health', 20):g}")
        entry("food", "Fome (20 = cheia)", str(pl.num("foodLevel", 20)))
        entry("xp", "Nível de XP", str(pl.num("XpLevel")))
        entry("pos", "Posição (X Y Z)", " ".join(f"{v:.1f}" for v in pl.pos()))
        ctk.CTkLabel(f, text="Dimensão").pack(anchor="w", padx=12, pady=(6, 0))
        dims = [d["id"] for d in W.dimensions(self.world["path"])]
        self.v["dim"] = ctk.CTkComboBox(f, width=180, values=dims or [pl.dim()],
                                        command=lambda _v: self.touch())
        self.v["dim"].set(pl.dim())
        self.v["dim"].pack(padx=12)
        ctk.CTkLabel(f, text="Modo de jogo").pack(anchor="w", padx=12, pady=(6, 0))
        self.modes = {i18n.tr(v): k for k, v in W.GAMEMODES.items()}
        self.v["mode"] = ctk.CTkOptionMenu(f, width=180, values=list(self.modes),
                                           command=lambda _v: self.touch())
        self.v["mode"].set(next((n for n, k in self.modes.items() if
                                 k == pl.num("playerGameType")), next(iter(self.modes))))
        self.v["mode"].pack(padx=12)
        ctk.CTkButton(f, text="💖 Curar tudo", fg_color=T.PANEL, hover_color=T.CARD_H,
                      command=self._heal).pack(padx=12, pady=12, fill="x")

    def _heal(self):
        for k in ("hp", "food"):
            self.v[k].delete(0, "end")
            self.v[k].insert(0, "20")
        self.pl.tag.value.pop("active_effects", None)
        self.pl.set_num("Fire", 0, nbt.SHORT)
        self.touch()

    # ------------------------------------------------------------ inventário
    def _inventory(self, body):
        k = self.k
        panel = tk.Frame(body, bg=MC_BG, highlightthickness=3, highlightbackground=MC_DARK)
        panel.pack(side="left")
        self.slots = {}

        def grid(title, slots, ender=False, cols=9):
            tk.Label(panel, text=title, bg=MC_BG, fg=MC_TEXT, anchor="w",
                     font=("Segoe UI", -round(13 * k), "bold")).pack(fill="x", padx=10,
                                                                     pady=(6, 0))
            g = tk.Frame(panel, bg=MC_BG)
            g.pack(padx=10, pady=(0, 4), anchor="w")
            for i, s in enumerate(slots):
                f = tk.Label(g, bg=MC_SLOT, highlightthickness=1, highlightbackground=MC_DARK,
                             cursor="hand2", bd=0)
                f.grid(row=i // cols, column=i % cols, padx=1, pady=1)
                f.bind("<Button-1>", lambda e, s=s, n=ender: self._edit(s, n))
                f.bind("<Button-3>", lambda e, s=s, n=ender: self._clear(s, n))
                self.slots[s, ender] = f
        grid("Armadura e segunda mão", (103, 102, 101, 100, -106))
        grid("Inventário", range(9, 36))
        grid("Barra rápida", range(9))
        grid("Baú do End", range(27), True)
        tk.Label(panel, text="Clique: trocar o item  ·  Botão direito: tirar", bg=MC_BG,
                 fg="#5a5a5a", font=("Segoe UI", -round(11 * k))).pack(pady=(0, 6))
        self._paint()

    def _paint(self):
        from PIL import Image, ImageDraw, ImageFont, ImageTk
        size = round(40 * self.k)
        try:
            font = ImageFont.truetype("segoeuib.ttf", round(size * .36))
        except OSError:
            font = ImageFont.load_default()
        for ender in (False, True):
            have = self.pl.items(ender)
            for (s, en), lab in self.slots.items():
                if en != ender:
                    continue
                im = Image.new("RGBA", (size, size), (139, 139, 139, 255))
                it, tip = have.get(s), ""
                if it is not None:
                    iid, n = self.pl.item_info(it)
                    pic = self.items.image(iid, round(size * .8))
                    d = ImageDraw.Draw(im)
                    if pic:
                        o = (size - pic.width) // 2
                        im.alpha_composite(pic, (o, o))
                    else:
                        d.text((3, 3), item_name(iid)[:6], font=font, fill="#ffffff")
                    if n > 1:
                        d.text((size - 1, size + 1), str(n), font=font, fill="#ffffff",
                               anchor="rs", stroke_width=2, stroke_fill="#303030")
                    tip = f"{item_name(iid)}  ({iid})  ×{n}"
                ph = ImageTk.PhotoImage(im.convert("RGB"))
                self.photos[s, en] = ph
                lab.configure(image=ph)
                lab.tip = tip
                if not getattr(lab, "has_tip", False):
                    lab.has_tip = True
                    _live_tip(lab)

    def _edit(self, slot, ender):
        it = self.pl.items(ender).get(slot)
        iid, n = self.pl.item_info(it) if it is not None else ("", 1)
        d = _ItemDialog(self, self.items, iid.replace("minecraft:", ""), n)
        if d.result:
            self.pl.set_item(slot, d.result[0], d.result[1], ender)
            self.touch()
            self._paint()

    def _clear(self, slot, ender):
        self.pl.set_item(slot, "", 0, ender)
        self.touch()
        self._paint()

    # ------------------------------------------------------------ salvar
    def touch(self):
        self.dirty = True
        self.msg.configure(text="Mudanças não salvas")

    def save(self):
        r = self.page.locked() if self.page.world and self.page.world["path"] == \
            self.world["path"] else W.is_open(self.world)
        if r:
            messagebox.showinfo("Jogador", r, parent=self)
            return False
        try:
            hp, food = float(self.v["hp"].get()), int(float(self.v["food"].get()))
            xp = int(self.v["xp"].get())
            pos = [float(p) for p in self.v["pos"].get().replace(",", " ").split()]
            if len(pos) != 3 or not (0 < hp <= 1024 and 0 <= food <= 20 and xp >= 0) or \
                    any(abs(p) > 3e7 for p in pos):
                raise ValueError
        except ValueError:
            messagebox.showinfo("Jogador", "Confira os números: vida, fome (0 a 20), nível e "
                                           "posição (X Y Z).", parent=self)
            return False
        if not T.confirm_overwrite(self, self.p["path"], self.mtime):
            return False
        pl = self.pl
        try:
            pl.set_num("Health", hp, nbt.FLOAT)
            pl.set_num("foodLevel", food, nbt.INT)
            pl.set_num("XpLevel", xp, nbt.INT)
            pl.set_num("playerGameType", self.modes[self.v["mode"].get()], nbt.INT)
            if [round(v, 1) for v in pl.pos()] != [round(v, 1) for v in pos]:
                pl.set_pos(pos)
            if self.v["dim"].get().strip() != pl.dim():
                pl.set_dim(self.v["dim"].get().strip())
            pl.save(self.world["path"])
        except Exception as e:
            util.log_error()
            messagebox.showerror("Salvar", f"Não foi possível salvar:\n{e}", parent=self)
            return False
        self.dirty, self.mtime = False, T.file_mtime(self.p["path"])
        self.msg.configure(text="✔ Salvo. Se não gostar, use Desfazer na página Mundos.")
        return True

    def _nbt(self):
        if self.dirty and not messagebox.askyesno(
                "Jogador", "Salvar as mudanças antes de abrir o NBT?", parent=self):
            return
        if self.dirty and not self.save():
            return
        NbtEditor(self.master, self.p["path"], self.page.locked)
        self.destroy()

    def _close(self):
        if not self.dirty or messagebox.askyesno(
                "Sair sem salvar?", "Há mudanças não salvas. Fechar mesmo assim?", parent=self):
            self.destroy()


def _live_tip(widget):
    """Dica que acompanha o texto atual (widget.tip)."""
    tip = {}

    def show(e):
        if widget.tip:
            t = tip["w"] = tk.Toplevel(widget)
            t.wm_overrideredirect(True)
            t.geometry(f"+{e.x_root + 12}+{e.y_root + 12}")
            tk.Label(t, text=widget.tip, bg="#100010", fg="#ffffff", padx=6, pady=3,
                     highlightthickness=1, highlightbackground="#2a0a5a").pack()

    def hide(_e):
        if tip.get("w"):
            tip.pop("w").destroy()
    widget.bind("<Enter>", show)
    widget.bind("<Leave>", hide)
    widget.bind("<Destroy>", hide)


class _ItemDialog(ctk.CTkToplevel):
    """Escolhe um item por nome. result = (id, quantidade) ou None."""

    def __init__(self, master, items, iid, count):
        super().__init__(master, fg_color=T.BG)
        self.title("Escolher item")
        self.items, self.result, self.photo = items, None, None
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(12, 6))
        self.pic = tk.Label(top, bg=T.BG)
        self.pic.pack(side="left", padx=(0, 8))
        self.q = ctk.CTkEntry(top, width=230, placeholder_text="ex.: diamond_sword")
        self.q.insert(0, iid)
        self.q.pack(side="left")
        ctk.CTkLabel(top, text="  Quantidade ").pack(side="left")
        self.n = ctk.CTkEntry(top, width=60)
        self.n.insert(0, str(count))
        self.n.pack(side="left")
        self.box = tk.Listbox(self, bg=T.CARD, fg=T.CREAM, selectbackground=T.ACCENT, height=12,
                              highlightthickness=0, bd=0, font=("Segoe UI", 11),
                              activestyle="none")
        self.box.pack(fill="both", expand=True, padx=12)
        ctk.CTkButton(self, text="OK", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, command=self._ok).pack(pady=10)
        self.q.bind("<KeyRelease>", lambda e: self._fill())
        self.box.bind("<<ListboxSelect>>", self._pick)
        self.box.bind("<Double-1>", lambda e: self._ok())
        self.bind("<Return>", lambda e: self._ok())
        self._fill()
        self.transient(master)
        self.after(60, lambda: self.winfo_exists() and self.q.focus_set())
        self.grab_set()
        self.wait_window()

    def _fill(self):
        q = self.q.get().strip().lower().replace(" ", "_").replace("minecraft:", "")
        got = [i for i in self.items.ids if q in i]
        got.sort(key=lambda i: (not i.startswith(q), len(i)))
        self.box.delete(0, "end")
        for i in got[:200]:
            self.box.insert("end", i)
        self._show(q)

    def _show(self, iid):
        from PIL import ImageTk
        im = self.items.image("minecraft:" + iid, 32)
        self.photo = ImageTk.PhotoImage(im) if im else ""
        self.pic.configure(image=self.photo)

    def _pick(self, _e):
        s = self.box.curselection()
        if s:
            v = self.box.get(s[0])
            self.q.delete(0, "end")
            self.q.insert(0, v)
            self._show(v)

    def _ok(self):
        v = self.q.get().strip().lower().replace(" ", "_")
        try:
            n = int(self.n.get())
            if v:
                W.parse_state(v)
            if not 1 <= n <= 99:
                raise ValueError
        except (ValueError, W.WorldError):
            messagebox.showinfo("Escolher item", "Confira o nome do item e a quantidade "
                                                 "(1 a 99).", parent=self)
            return
        self.result = (v, n)
        self.destroy()
