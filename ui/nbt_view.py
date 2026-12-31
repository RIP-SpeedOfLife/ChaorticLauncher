"""Editor NBT em árvore (no estilo do webNBT) e visão de jogador com cara de inventário vanilla."""
import os
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from core import nbt

from . import theme as T

TYPE_ICONS = {nbt.BYTE: "b", nbt.SHORT: "s", nbt.INT: "i", nbt.LONG: "L", nbt.FLOAT: "f",
              nbt.DOUBLE: "d", nbt.BYTE_ARRAY: "[b]", nbt.STRING: "\"\"", nbt.LIST: "[ ]",
              nbt.COMPOUND: "{ }", nbt.INT_ARRAY: "[i]", nbt.LONG_ARRAY: "[L]"}
ADDABLE = [nbt.BYTE, nbt.SHORT, nbt.INT, nbt.LONG, nbt.FLOAT, nbt.DOUBLE, nbt.STRING,
           nbt.COMPOUND, nbt.LIST, nbt.BYTE_ARRAY, nbt.INT_ARRAY, nbt.LONG_ARRAY]


def _default(t):
    return {nbt.STRING: "", nbt.COMPOUND: {}, nbt.LIST: [], nbt.BYTE_ARRAY: [],
            nbt.INT_ARRAY: [], nbt.LONG_ARRAY: [], nbt.FLOAT: 0.0, nbt.DOUBLE: 0.0}.get(t, 0)


class NbtEditor(ctk.CTkToplevel):
    """readonly_reason: texto explicando por que não dá para salvar agora (ex.: servidor aberto),
    ou uma função que devolve esse texto (ou None): ela é consultada de novo ao salvar."""

    def __init__(self, master, path, readonly_reason=None, on_saved=None, io=None, title=None):
        super().__init__(master, fg_color=T.BG)
        self.path, self.on_saved = path, on_saved
        self.io = io                  # (ler, gravar) quando não é um arquivo inteiro (um chunk)
        self.readonly_reason = readonly_reason
        readonly_reason = self._locked()
        title = title or os.path.basename(path)
        self.title(f"NBT — {title}")
        self.geometry("900x640")
        self.modified = False
        self.items = {}               # id da árvore -> caminho [chave/índice, ...]
        try:
            self._load()
        except Exception as e:
            messagebox.showerror("NBT", f"Não consegui ler o arquivo:\n{e}", parent=master)
            self.after(10, self.destroy)
            return
        top = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkLabel(top, text=title, font=("Segoe UI", 16, "bold"),
                     text_color=T.GOLD).pack(side="left", padx=14, pady=10)
        ctk.CTkLabel(top, text=f"compressão: {self.info['compression']}",
                     text_color=T.MUTED).pack(side="left")
        self.save_btn = ctk.CTkButton(top, text="💾 Salvar", width=110, fg_color=T.GOLD,
                                      hover_color=T.GREEN_H, text_color=T.GOLD_TXT,
                                      command=self.save)
        self.save_btn.pack(side="right", padx=10)
        if readonly_reason:
            self.save_btn.configure(state="disabled")
            ctk.CTkLabel(self, text="🔒 " + readonly_reason, text_color="#ffb14a",
                         fg_color="#3a1a06", corner_radius=8).pack(fill="x", padx=12, pady=(8, 0))
        tools = ctk.CTkFrame(self, fg_color="transparent")
        tools.pack(fill="x", padx=12, pady=8)
        for txt, cmd in (("✏ Editar valor", self.edit), ("＋ Adicionar", self.add),
                         ("🗑 Excluir", self.delete), ("⟳ Recarregar", self.reload),
                         ("⊞ Expandir tudo", lambda: self._expand_all(""))):
            ctk.CTkButton(tools, text=txt, width=120, fg_color=T.CARD, hover_color=T.CARD_H,
                          command=cmd).pack(side="left", padx=(0, 6))
        self.search = ctk.CTkEntry(tools, placeholder_text="Buscar chave ou valor…", width=200)
        self.search.pack(side="right")
        self.search.bind("<Return>", lambda e: self.find())
        box = tk.Frame(self, bg=T.BG)
        box.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        style = T.tree_style(self)
        self.tree = ttk.Treeview(box, style=style, columns=("tipo", "valor"), show="tree headings")
        self.tree.heading("#0", text="Nome")
        self.tree.heading("tipo", text="Tipo")
        self.tree.heading("valor", text="Valor")
        self.tree.column("#0", width=300)
        self.tree.column("tipo", width=150, stretch=False)
        self.tree.column("valor", width=420)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.status = ctk.CTkLabel(self, text="Clique duas vezes num valor para editar. Um backup "
                                              "(.bak) é criado a cada vez que você salva.",
                                   text_color=T.MUTED)
        self.status.pack(anchor="w", padx=14, pady=(0, 8))
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._fill()

    def _locked(self):
        r = self.readonly_reason
        return r() if callable(r) else r

    def _load(self):
        self.mtime = T.file_mtime(self.path)
        self.root_tag, self.info = self.io[0]() if self.io else nbt.load(self.path)

    # ------------------------------------------------------------ árvore
    def _tag_at(self, path):
        t = self.root_tag
        for k in path:
            t = t.value[k]
        return t

    def _insert(self, parent, label, tag, path):
        iid = self.tree.insert(parent, "end", text=f"{TYPE_ICONS[tag.type]}  {label}",
                               values=(nbt.NAMES[tag.type], nbt.short(tag)))
        self.items[iid] = path
        if tag.type in (nbt.COMPOUND, nbt.LIST) and tag.value:
            self.tree.insert(iid, "end", text="…")          # filho falso: carrega ao abrir
        return iid

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        rid = self._insert("", self.info.get("name") or "(raiz)", self.root_tag, [])
        self._load_children(rid)
        self.tree.item(rid, open=True)

    def _load_children(self, iid):
        kids = self.tree.get_children(iid)
        if len(kids) == 1 and kids[0] not in self.items:
            self.tree.delete(kids[0])
        elif kids:
            return
        path = self.items[iid]
        tag = self._tag_at(path)
        if tag.type == nbt.COMPOUND:
            for k, v in tag.value.items():
                self._insert(iid, k, v, path + [k])
        elif tag.type == nbt.LIST:
            for i, v in enumerate(tag.value):
                self._insert(iid, f"[{i}]", v, path + [i])

    def _on_open(self, _e):
        iid = self.tree.focus()
        if iid in self.items:
            self._load_children(iid)

    def _expand_all(self, iid, depth=0):
        if depth > 6:
            return
        for c in self.tree.get_children(iid):
            if c in self.items:
                self._load_children(c)
                self.tree.item(c, open=True)
                self._expand_all(c, depth + 1)

    def _refresh_item(self, iid):
        tag = self._tag_at(self.items[iid])
        self.tree.item(iid, values=(nbt.NAMES[tag.type], nbt.short(tag)))

    def _rebuild_children(self, iid):
        for c in self.tree.get_children(iid):
            self._forget(c)
            self.tree.delete(c)
        self._load_children(iid)
        self._refresh_item(iid)
        self.tree.item(iid, open=True)

    def _forget(self, iid):
        for c in self.tree.get_children(iid):
            self._forget(c)
        self.items.pop(iid, None)

    def _changed(self, msg):
        self.modified = True
        self.status.configure(text="● " + msg + " — não salvo ainda", text_color=T.GOLD)

    # ------------------------------------------------------------ ações
    def _selected(self):
        iid = self.tree.focus()
        if iid not in self.items:
            return None, None
        return iid, self._tag_at(self.items[iid])

    def edit(self):
        iid, tag = self._selected()
        if tag is None:
            return
        if tag.type in (nbt.COMPOUND, nbt.LIST):
            self.tree.item(iid, open=not self.tree.item(iid, "open"))
            self._load_children(iid)
            return
        cur = ", ".join(map(str, tag.value)) if isinstance(tag.value, list) else str(tag.value)
        val = _ask(self, "Editar valor", f"{self.tree.item(iid, 'text').split('  ', 1)[-1]} "
                                         f"({nbt.NAMES[tag.type]})", cur)
        if val is None:
            return
        try:
            tag.value = nbt.parse_value(tag.type, val)
        except ValueError as e:
            messagebox.showwarning("Valor inválido", str(e), parent=self)
            return
        self._refresh_item(iid)
        self._changed("Valor alterado")

    def add(self):
        iid, tag = self._selected()
        if tag is None or tag.type not in (nbt.COMPOUND, nbt.LIST):
            messagebox.showinfo("Adicionar", "Selecione uma pasta de valores ({ } ou [ ]) para "
                                             "adicionar algo dentro.", parent=self)
            return
        d = _AddDialog(self, tag)
        self.wait_window(d)
        if not d.result:
            return
        key, t, raw = d.result
        try:
            value = _default(t) if t in (nbt.COMPOUND, nbt.LIST) else nbt.parse_value(t, raw)
        except ValueError as e:
            messagebox.showwarning("Valor inválido", str(e), parent=self)
            return
        new = nbt.Tag(t, value)
        if tag.type == nbt.COMPOUND:
            if not key or key in tag.value:
                messagebox.showwarning("Adicionar", "Use um nome novo (que ainda não exista).",
                                       parent=self)
                return
            tag.value[key] = new
        else:
            if tag.value and tag.value[0].type != t:
                messagebox.showwarning("Adicionar", "Uma lista só aceita itens do mesmo tipo "
                                       f"({nbt.NAMES[tag.value[0].type]}).", parent=self)
                return
            tag.value.append(new)
            tag.elem = t
        self._rebuild_children(iid)
        self._changed("Item adicionado")

    def delete(self):
        iid, tag = self._selected()
        if tag is None or not self.items[iid]:
            return
        path = self.items[iid]
        if not messagebox.askyesno("Excluir", f"Excluir '{path[-1]}' e tudo dentro dele?",
                                   parent=self):
            return
        parent = self._tag_at(path[:-1])
        if parent.type == nbt.COMPOUND:
            del parent.value[path[-1]]
        else:
            parent.value.pop(path[-1])
        pid = self.tree.parent(iid)
        self._rebuild_children(pid)
        self._changed("Item excluído")

    def find(self):
        text = self.search.get().strip().lower()
        if not text:
            return
        hits = []

        def walk(tag, path, label):
            if text in str(label).lower() or (tag.type not in (nbt.COMPOUND, nbt.LIST) and
                                              text in str(tag.value).lower()):
                hits.append(path)
            if tag.type == nbt.COMPOUND:
                for k, v in tag.value.items():
                    walk(v, path + [k], k)
            elif tag.type == nbt.LIST:
                for i, v in enumerate(tag.value):
                    walk(v, path + [i], i)
        walk(self.root_tag, [], "")
        if not hits:
            self.status.configure(text=f"Nada encontrado para '{text}'.", text_color=T.MUTED)
            return
        self._reveal(hits[0])
        self.status.configure(text=f"{len(hits)} resultado(s); mostrando o primeiro.",
                              text_color=T.MUTED)

    def _reveal(self, path):
        iid = next(i for i, p in self.items.items() if p == [])
        for k in path:
            self._load_children(iid)
            self.tree.item(iid, open=True)
            iid = next(c for c in self.tree.get_children(iid) if self.items.get(c) ==
                       self.items[iid] + [k])
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)

    def reload(self):
        if self.modified and not messagebox.askyesno("Recarregar", "Descartar as mudanças?",
                                                     parent=self):
            return
        try:
            self._load()
        except Exception as e:
            messagebox.showerror("NBT", f"Não consegui ler o arquivo:\n{e}", parent=self)
            return
        self.modified = False
        self._fill()
        self.status.configure(text="Recarregado do disco.", text_color=T.MUTED)

    def save(self):
        reason = self._locked()
        if reason:
            messagebox.showinfo("Salvar", reason, parent=self)
            return
        if not T.confirm_overwrite(self, self.path, self.mtime):
            return
        try:
            bak = (self.io[1] if self.io else nbt.save)(self.root_tag, self.info)
        except Exception as e:
            messagebox.showerror("Salvar", f"Não foi possível salvar:\n{e}", parent=self)
            return
        self.modified, self.mtime = False, T.file_mtime(self.path)
        self.status.configure(text=f"✔ Salvo. Backup: {os.path.basename(bak) if bak else '-'}",
                              text_color=T.GOLD)
        if self.on_saved:
            self.on_saved()

    def _close(self):
        if self.modified and not messagebox.askyesno(
                "Sair sem salvar?", "Há mudanças não salvas. Fechar mesmo assim?", parent=self):
            return
        self.destroy()


def _ask(parent, title, label, value=""):
    d = ctk.CTkToplevel(parent, fg_color=T.BG)
    d.title(title)
    d.geometry("460x170")
    d.transient(parent)
    d.grab_set()
    ctk.CTkLabel(d, text=label, text_color=T.CREAM).pack(anchor="w", padx=16, pady=(16, 4))
    e = ctk.CTkEntry(d, width=420)
    e.insert(0, value)
    e.pack(padx=16)
    e.focus_set()
    res = {}

    def ok(_e=None):
        res["v"] = e.get()
        d.destroy()
    row = ctk.CTkFrame(d, fg_color="transparent")
    row.pack(pady=14)
    ctk.CTkButton(row, text="OK", width=100, command=ok).pack(side="left", padx=6)
    ctk.CTkButton(row, text="Cancelar", width=100, fg_color=T.CARD,
                  command=d.destroy).pack(side="left", padx=6)
    e.bind("<Return>", ok)
    parent.wait_window(d)
    return res.get("v")


class _AddDialog(ctk.CTkToplevel):
    def __init__(self, parent, container):
        super().__init__(parent, fg_color=T.BG)
        self.title("Adicionar")
        self.geometry("420x290")
        self.transient(parent)
        self.grab_set()
        self.result = None
        is_list = container.type == nbt.LIST
        names = [nbt.NAMES[t] for t in ADDABLE]
        if is_list and container.value:
            names = [nbt.NAMES[container.value[0].type]]
        ctk.CTkLabel(self, text="Nome" if not is_list else "Item novo da lista",
                     text_color=T.CREAM).pack(anchor="w", padx=16, pady=(14, 2))
        self.key = ctk.CTkEntry(self, width=380)
        if is_list:
            self.key.insert(0, "(posição automática)")
            self.key.configure(state="disabled")
        self.key.pack(padx=16)
        ctk.CTkLabel(self, text="Tipo", text_color=T.CREAM).pack(anchor="w", padx=16, pady=(8, 2))
        self.kind = ctk.CTkOptionMenu(self, values=names, width=380)
        self.kind.pack(padx=16)
        ctk.CTkLabel(self, text="Valor", text_color=T.CREAM).pack(anchor="w", padx=16,
                                                                  pady=(8, 2))
        self.val = ctk.CTkEntry(self, width=380)
        self.val.pack(padx=16)
        ctk.CTkButton(self, text="Adicionar", command=self._ok).pack(pady=14)

    def _ok(self):
        t = next(k for k, v in nbt.NAMES.items() if v == self.kind.get())
        key = "" if self.key.cget("state") == "disabled" else self.key.get().strip()
        self.result = (key, t, self.val.get())
        self.destroy()


# ====================================================================== jogador (vanilla)
MC_BG, MC_SLOT, MC_DARK, MC_LIGHT, MC_TEXT = "#c6c6c6", "#8b8b8b", "#373737", "#ffffff", "#3f3f3f"
GAMEMODES = {0: "Sobrevivência", 1: "Criativo", 2: "Aventura", 3: "Espectador"}
DIMS = {"minecraft:overworld": "Mundo normal", "minecraft:the_nether": "Nether",
        "minecraft:the_end": "The End", 0: "Mundo normal", -1: "Nether", 1: "The End"}


def item_name(iid):
    s = str(iid).split(":")[-1].replace("_", " ")
    return s.title()


def _val(tag, *keys, default=None):
    for k in keys:
        if tag is not None and tag.type == nbt.COMPOUND and tag.get(k) is not None:
            return _same_kind(tag.get(k).value, default)
    return default


def _same_kind(v, default):
    """Arquivo editado à mão: onde se espera um número pode haver um texto."""
    return default if isinstance(default, (int, float)) and not isinstance(v, (int, float)) else v


def read_player(path):
    root, _ = nbt.load(path)
    inv = {}
    for it in (root.get("Inventory").value if root.get("Inventory") else []):
        slot = _val(it, "Slot", default=None)
        if slot is None:
            continue
        inv[slot] = (_val(it, "id", default="?"), _val(it, "count", "Count", default=1))
    eq = root.get("equipment")                      # 1.21.5+: armadura em "equipment"
    if eq is not None and eq.type == nbt.COMPOUND:
        for key, slot in (("feet", 100), ("legs", 101), ("chest", 102), ("head", 103),
                          ("offhand", -106)):
            it = eq.get(key)
            if it is not None:
                inv[slot] = (_val(it, "id", default="?"), _val(it, "count", "Count", default=1))
    ender = {}
    for it in (root.get("EnderItems").value if root.get("EnderItems") else []):
        ender[_val(it, "Slot", default=0)] = (_val(it, "id", default="?"),
                                             _val(it, "count", "Count", default=1))
    pos = root.get("Pos")
    pos = [_same_kind(t.value, 0) for t in pos.value] if pos and pos.type == nbt.LIST else []
    return {"health": _val(root, "Health", default=20), "food": _val(root, "foodLevel",
                                                                        default=20),
            "level": _val(root, "XpLevel", default=0), "xp": _val(root, "XpP", default=0.0),
            "mode": _val(root, "playerGameType", default=0),
            "dim": _val(root, "Dimension", default="minecraft:overworld"),
            "pos": pos, "inv": inv, "ender": ender,
            "selected": _val(root, "SelectedItemSlot", default=0),
            "score": _val(root, "Score", default=0)}


class PlayerWindow(ctk.CTkToplevel):
    def __init__(self, master, path, name, online=False, readonly_reason=None):
        super().__init__(master, fg_color=T.BG)
        self.title(f"Jogador — {name}")
        self.geometry("760x700")
        self.path, self.readonly_reason = path, readonly_reason
        try:
            p = read_player(path)
        except Exception as e:
            messagebox.showerror("Jogador", f"Não consegui ler os dados:\n{e}", parent=master)
            self.after(10, self.destroy)
            return
        head = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=14)
        head.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(head, text=name, font=("Segoe UI", 22, "bold"),
                     text_color=T.GOLD).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(head, text=("🟢 online agora" if online else "⚫ offline") + "   •   " +
                     GAMEMODES.get(p["mode"], str(p["mode"])) + "   •   " +
                     DIMS.get(p["dim"], str(p["dim"])), text_color=T.MUTED).grid(
            row=1, column=0, sticky="w", padx=16)
        x, y, z = (round(v, 1) for v in (p["pos"] + [0, 0, 0])[:3])
        ctk.CTkLabel(head, text=f"📍 X {x}   Y {y}   Z {z}", text_color=T.CREAM).grid(
            row=2, column=0, sticky="w", padx=16, pady=(2, 12))
        ctk.CTkButton(head, text="🧬 Editar dados (NBT)", fg_color=T.ACCENT,
                      command=lambda: NbtEditor(self, path, readonly_reason)).grid(
            row=0, column=1, rowspan=3, padx=16)
        head.grid_columnconfigure(0, weight=1)

        panel = tk.Frame(self, bg=MC_BG, highlightthickness=3, highlightbackground=MC_DARK)
        panel.pack(padx=14, pady=6)
        stats = tk.Frame(panel, bg=MC_BG)
        stats.pack(fill="x", padx=10, pady=(10, 4))
        hearts = max(0, min(20, round(float(p["health"]))))
        tk.Label(stats, text="❤" * (hearts // 2) + ("💔" if hearts % 2 else "") +
                 "♡" * (10 - (hearts + 1) // 2), fg="#d11b1b", bg=MC_BG,
                 font=("Segoe UI Symbol", 13)).pack(side="left")
        food = max(0, min(20, int(p["food"])))
        tk.Label(stats, text="🍗" * (food // 2), bg=MC_BG,
                 font=("Segoe UI Emoji", 11)).pack(side="right")
        xp = tk.Frame(panel, bg=MC_BG)
        xp.pack(fill="x", padx=10)
        bar = tk.Canvas(xp, height=10, bg="#1d1d1d", highlightthickness=0)
        bar.pack(fill="x", side="left", expand=True)
        bar.bind("<Configure>", lambda e, f=float(p["xp"]): (
            bar.delete("all"), bar.create_rectangle(0, 0, e.width * f, 10, fill="#80ff20",
                                                    width=0)))
        tk.Label(xp, text=f" nível {p['level']}", fg="#3d8a10", bg=MC_BG,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Label(panel, text="Inventário", bg=MC_BG, fg=MC_TEXT, anchor="w",
                 font=("Segoe UI", 10, "bold")).pack(fill="x", padx=10, pady=(8, 0))
        top = tk.Frame(panel, bg=MC_BG)
        top.pack(padx=10, anchor="w")
        armor = tk.Frame(top, bg=MC_BG)
        armor.pack(side="left", padx=(0, 14))
        for s, lab in ((103, "cabeça"), (102, "peito"), (101, "pernas"), (100, "pés")):
            self._slot(armor, p["inv"].get(s), lab).pack(pady=1)
        self._slot(top, p["inv"].get(-106), "mão 2").pack(side="left", anchor="s")
        grid = tk.Frame(panel, bg=MC_BG)
        grid.pack(padx=10, pady=(8, 2))
        for r in range(3):
            for c in range(9):
                self._slot(grid, p["inv"].get(9 + r * 9 + c)).grid(row=r, column=c, padx=1,
                                                                    pady=1)
        hot = tk.Frame(panel, bg=MC_BG)
        hot.pack(padx=10, pady=(6, 10))
        for c in range(9):
            self._slot(hot, p["inv"].get(c), sel=(c == p["selected"])).grid(row=0, column=c,
                                                                            padx=1)
        tk.Label(panel, text="Baú do End", bg=MC_BG, fg=MC_TEXT, anchor="w",
                 font=("Segoe UI", 10, "bold")).pack(fill="x", padx=10)
        eg = tk.Frame(panel, bg=MC_BG)
        eg.pack(padx=10, pady=(2, 10))
        for r in range(3):
            for c in range(9):
                self._slot(eg, p["ender"].get(r * 9 + c)).grid(row=r, column=c, padx=1, pady=1)
        reason = readonly_reason() if callable(readonly_reason) else readonly_reason
        if reason:
            ctk.CTkLabel(self, text="🔒 " + reason, text_color="#ffb14a").pack(pady=4)

    def _slot(self, parent, item, hint=None, sel=False):
        f = tk.Frame(parent, bg=MC_SLOT, width=70, height=48, highlightthickness=2,
                     highlightbackground="#ffffff" if sel else MC_DARK)
        f.pack_propagate(False)
        if item:
            iid, count = item
            label = item_name(iid)
            if len(label) > 16:
                label = label[:15].rstrip() + "…"
            tk.Label(f, text=label, bg=MC_SLOT, fg="#ffffff", wraplength=64,
                     font=("Segoe UI", 7, "bold"), justify="center").pack(expand=True)
            if count and int(count) > 1:
                tk.Label(f, text=str(count), bg=MC_SLOT, fg="#ffffff",
                         font=("Segoe UI", 8, "bold")).place(relx=1, rely=1, anchor="se")
            _tooltip(f, f"{iid}  ×{count}")
        elif hint:
            tk.Label(f, text=hint, bg=MC_SLOT, fg="#5a5a5a", font=("Segoe UI", 7)).pack(
                expand=True)
        return f


def _tooltip(widget, text):
    tip = {}

    def show(e):
        t = tk.Toplevel(widget)
        t.wm_overrideredirect(True)
        t.geometry(f"+{e.x_root + 12}+{e.y_root + 12}")
        tk.Label(t, text=text, bg="#100010", fg="#ffffff", padx=6, pady=3,
                 highlightthickness=1, highlightbackground="#2a0a5a").pack()
        tip["w"] = t

    def hide(_e):
        if tip.get("w"):
            tip.pop("w").destroy()
    for w in [widget] + list(widget.winfo_children()):
        w.bind("<Enter>", show, add="+")
        w.bind("<Leave>", hide, add="+")
