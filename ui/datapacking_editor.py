"""Datapacking Editor: escolha um mundo (ou o workspace de testes), crie e edite datapacks
num editor estilo VS Code, com verificador de erros, assistente e recarregar no jogo."""
import json
import os
import re
import shutil
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import customtkinter as ctk

from core import datapack as dp
from core import dphelp, dplint, i18n
from core import mcfunction as mf
from core import util

from . import theme as T

MONO = ("Consolas", 12)
ED_BG = "#120502"
ED_FG = "#f3e6d8"
GUTTER = "#1b0803"
SEL = "#5a261a"
C = {"cmd": "#ff6b5e", "sel": "#f5be14", "num": "#b5e07a", "str": "#ffcf8a",
     "comment": "#7f6a60", "id": "#7fd1ff", "key": "#ff9e7a", "kw": "#d89bff",
     "macro": "#ff8bd1", "coord": "#9fe0c9"}


def _sig(path):
    out = []
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))
            except OSError:
                continue
            out.append((root, f, st.st_mtime_ns))
        out.append((root, None, 0))
    return hash(tuple(sorted(out, key=str)))


def _kind(path):
    return "mcfunction" if path.endswith(".mcfunction") else (
        "json" if path.endswith((".json", ".mcmeta")) else "text")


# ====================================================================== editor de código
class CodeEditor(tk.Frame):
    def __init__(self, master, page, path):
        super().__init__(master, bg=ED_BG)
        self.page, self.path = page, path
        self.kind = _kind(path)
        self.problems = []
        self.dirty = False
        self.gutter = tk.Canvas(self, width=46, bg=GUTTER, highlightthickness=0)
        self.gutter.pack(side="left", fill="y")
        self.text = tk.Text(self, bg=ED_BG, fg=ED_FG, insertbackground=T.GOLD,
                            selectbackground=SEL, font=MONO, undo=True, maxundo=-1,
                            wrap="none", borderwidth=0, padx=8, pady=4, tabs=("2c",))
        ys = ctk.CTkScrollbar(self, command=self._yview)
        xs = ctk.CTkScrollbar(self, orientation="horizontal", command=self.text.xview)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=lambda a, b: (ys.set(a, b), self._lines()),
                            xscrollcommand=xs.set)
        for tag, col in C.items():
            self.text.tag_configure(tag, foreground=col)
        self.text.tag_configure("comment", foreground=C["comment"], font=("Consolas", 12,
                                                                          "italic"))
        self.text.tag_configure("curline", background="#1e0a05")
        self.text.tag_configure("error", underline=True, underlinefg="#ff3b3b") \
            if tk.TkVersion >= 8.7 else self.text.tag_configure("error", underline=True,
                                                                 foreground="#ff6b6b")
        self.text.tag_configure("warning", underline=True)
        self.text.tag_configure("found", background="#6a4a00")
        self.text.tag_raise("sel")
        try:
            with open(path, encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            content = i18n.tr("(arquivo binário — não dá para editar como texto)")
            binary = True
        else:
            binary = False
        i18n.raw(self.text)
        self.text.insert("1.0", content)
        if binary:
            self.text.configure(state="disabled")
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.mtime = self._disk_mtime()
        self._hl_job = self._lint_job = None
        t = self.text
        t.bind("<<Modified>>", self._modified)
        t.bind("<KeyRelease>", self._keyup)
        t.bind("<ButtonRelease-1>", lambda e: self._cursor_moved())
        t.bind("<Control-s>", lambda e: (self.save(), "break")[1])
        t.bind("<Control-f>", lambda e: (self.page.find_bar(), "break")[1])
        t.bind("<Control-h>", lambda e: (self.page.find_bar(replace=True), "break")[1])
        t.bind("<Control-g>", lambda e: (self._goto(), "break")[1])
        t.bind("<Control-d>", lambda e: (self._dup(), "break")[1])
        t.bind("<Control-slash>", lambda e: (self._comment(), "break")[1])
        t.bind("<Control-space>", lambda e: (self.complete(force=True), "break")[1])
        t.bind("<Control-Shift-F>", lambda e: (self.format_json(), "break")[1])
        t.bind("<Control-Shift-f>", lambda e: (self.format_json(), "break")[1])
        t.bind("<Tab>", self._tab)
        t.bind("<Return>", self._enter)
        t.bind("<Escape>", lambda e: self.page.popup.hide())
        t.bind("<Up>", lambda e: self.page.popup.move(-1) if self.page.popup.shown else None)
        t.bind("<Down>", lambda e: self.page.popup.move(1) if self.page.popup.shown else None)
        t.bind("<Motion>", self._hover)
        t.bind("<Leave>", lambda e: self.page.tip.hide())
        t.bind("<FocusOut>", lambda e: self.after(150, self.page.popup.hide_if_unfocused))
        t.bind("<Configure>", lambda e: self._lines())
        if self.kind == "json":
            for a, b in (("{", "}"), ("[", "]"), ('"', '"')):
                t.bind(a, lambda e, a=a, b=b: self._pair(a, b))
        self.highlight()
        self.schedule_lint(10)

    # ---------- arquivo
    def _disk_mtime(self):
        return T.file_mtime(self.path)

    def content(self):
        return self.text.get("1.0", "end-1c")

    def save(self):
        if str(self.text.cget("state")) == "disabled":
            return True
        if not T.confirm_overwrite(self, self.path, self.mtime):
            return False
        data = self.content()
        try:
            dp.backup(self.path, again=self._disk_mtime() != self.mtime)
            dp.write_text(self.path, data)
        except OSError as e:
            messagebox.showerror("Salvar", str(e))
            return False
        self.mtime = self._disk_mtime()
        self.dirty = False
        self.page.tab_state_changed(self)
        self.page.after_save(self)
        return True

    def reload_from_disk(self):
        pos = self.text.index("insert")
        top = self.text.yview()[0]
        try:
            with open(self.path, encoding="utf-8") as f:
                data = f.read()
        except (OSError, UnicodeDecodeError):
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", data)
        self.text.mark_set("insert", pos)
        self.text.yview_moveto(top)
        self.text.edit_modified(False)
        self.mtime = self._disk_mtime()
        self.dirty = False
        self.page.tab_state_changed(self)
        self.highlight()
        self.schedule_lint(10)

    # ---------- eventos
    def _yview(self, *a):
        self.text.yview(*a)
        self._lines()

    def _modified(self, _e=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if not self.dirty:
                self.dirty = True
                self.page.tab_state_changed(self)
            if self._hl_job:
                self.after_cancel(self._hl_job)
            self._hl_job = self.after(120, self.highlight)
            self.schedule_lint()

    def _keyup(self, e):
        self._cursor_moved()
        if e.keysym in ("Up", "Down", "Return", "Escape", "Tab", "Control_L", "Control_R",
                        "Shift_L", "Shift_R"):
            return
        if e.keysym in ("Left", "Right", "Home", "End"):
            self.page.popup.hide()
            return
        if e.char and (e.char.isprintable() or e.keysym == "BackSpace") or \
                e.keysym == "BackSpace":
            self.complete()

    def _cursor_moved(self):
        t = self.text
        t.tag_remove("curline", "1.0", "end")
        t.tag_add("curline", "insert linestart", "insert lineend+1c")
        self._lines()
        self.page.cursor_changed(self)

    def _tab(self, _e):
        if self.page.popup.shown:
            self.page.popup.accept()
            return "break"
        self.text.insert("insert", "  ")
        return "break"

    def _enter(self, _e):
        if self.page.popup.shown:
            self.page.popup.accept()
            return "break"
        line = self.text.get("insert linestart", "insert")
        indent = re.match(r"\s*", line).group(0)
        if self.kind == "json" and line.rstrip().endswith(("{", "[")):
            after = self.text.get("insert", "insert+1c")
            self.text.insert("insert", "\n" + indent + "  ")
            if after in "}]" and after:
                self.text.insert("insert", "\n" + indent)
                self.text.mark_set("insert", "insert-1l lineend")
            return "break"
        self.text.insert("insert", "\n" + indent)
        self.text.see("insert")
        return "break"

    def _pair(self, a, b):
        t = self.text
        if a == '"' and t.get("insert", "insert+1c") == '"':
            t.mark_set("insert", "insert+1c")
            return "break"
        if t.tag_ranges("sel"):
            return None
        nxt = t.get("insert", "insert+1c")
        if nxt.strip() and nxt not in "}],:":
            return None
        t.insert("insert", a + b)
        t.mark_set("insert", "insert-1c")
        return "break"

    def _goto(self):
        n = simpledialog.askinteger("Ir para a linha", "Linha:", parent=self, minvalue=1)
        if n:
            self.goto(n - 1, 0)

    def goto(self, line, col=0, end=None):
        t = self.text
        t.mark_set("insert", f"{line + 1}.{col}")
        t.see("insert")
        t.tag_remove("sel", "1.0", "end")
        if end and end > col:
            t.tag_add("sel", f"{line + 1}.{col}", f"{line + 1}.{end}")
        t.focus_set()
        self._cursor_moved()

    def _dup(self):
        line = self.text.get("insert linestart", "insert lineend")
        self.text.insert("insert lineend", "\n" + line)

    def _comment(self):
        t = self.text
        if self.kind != "mcfunction":
            return
        try:
            a, b = int(t.index("sel.first").split(".")[0]), int(t.index("sel.last").split(".")[0])
        except tk.TclError:
            a = b = int(t.index("insert").split(".")[0])
        lines = [t.get(f"{i}.0", f"{i}.end") for i in range(a, b + 1)]
        uncomment = all(l.lstrip().startswith("#") or not l.strip() for l in lines)
        t.edit_separator()
        for i, l in zip(range(a, b + 1), lines):
            if uncomment:
                new = re.sub(r"^(\s*)# ?", r"\1", l, count=1)
            else:
                new = "# " + l if l.strip() else l
            t.delete(f"{i}.0", f"{i}.end")
            t.insert(f"{i}.0", new)
        t.edit_separator()

    def format_json(self):
        if self.kind != "json":
            return
        try:
            data = json.loads(self.content())
        except json.JSONDecodeError as e:
            messagebox.showwarning("Formatar", f"Arrume o JSON primeiro (linha {e.lineno}).")
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    # ---------- números de linha
    def _lines(self):
        g = self.gutter
        g.delete("all")
        i = self.text.index("@0,0")
        bad = {p["line"]: p["sev"] for p in self.problems}
        cur = int(self.text.index("insert").split(".")[0])
        while True:
            d = self.text.dlineinfo(i)
            if d is None:
                break
            n = int(i.split(".")[0])
            sev = bad.get(n - 1)
            col = "#ff5a5a" if sev == "error" else "#f5be14" if sev == "warning" else (
                T.CREAM if n == cur else "#6e5048")
            g.create_text(40, d[1] + 2, anchor="ne", text=str(n), fill=col, font=("Consolas", 10))
            if sev:
                g.create_oval(4, d[1] + 6, 10, d[1] + 12, fill=col, outline="")
            nxt = self.text.index(f"{i}+1line")
            if nxt == i:
                break
            i = nxt

    # ---------- cores
    def highlight(self):
        self._hl_job = None
        t = self.text
        first = int(t.index("@0,0").split(".")[0])
        total = int(t.index("end-1c").split(".")[0])
        if total > 3000:        # arquivo enorme (worldgen): só o que aparece na tela
            a, b = max(1, first - 80), min(total, first + 200)
        else:
            a, b = 1, total
        for tag in C:
            t.tag_remove(tag, f"{a}.0", f"{b}.end")
        lines = t.get(f"{a}.0", f"{b}.end").split("\n")
        for n, line in enumerate(lines, a):
            if self.kind == "mcfunction":
                self._hl_mcf(n, line)
            elif self.kind == "json":
                self._hl_json(n, line)
        self._lines()

    def _tag(self, tag, n, s, e):
        self.text.tag_add(tag, f"{n}.{s}", f"{n}.{e}")

    def _hl_mcf(self, n, line):
        st = line.lstrip()
        off = len(line) - len(st)
        if st.startswith("#"):
            self._tag("comment", n, off, len(line))
            return
        if st.startswith("$"):
            self._tag("macro", n, off, off + 1)
            for m in re.finditer(r"\$\([a-zA-Z0-9_]+\)", line):
                self._tag("macro", n, m.start(), m.end())
        m = re.match(r"\$?([a-z\-]+)", st)
        if m:
            self._tag("cmd", n, off + m.start(1), off + m.end(1))
        for m in re.finditer(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'', line):
            self._tag("str", n, m.start(), m.end())
        for m in re.finditer(r"@[parsen](\[[^\]]*\])?", line):
            self._tag("sel", n, m.start(), m.end())
        for m in re.finditer(r"(?<![\w:])#?[a-z0-9_.\-]+:[a-z0-9_.\-/]+", line):
            self._tag("id", n, m.start(), m.end())
        for m in re.finditer(r"(?<![\w.])[~^]-?\d*\.?\d*|(?<![\w.:])-?\d+\.?\d*[bsLfdt]?(?![\w:])",
                             line):
            self._tag("coord" if m.group(0)[0] in "~^" else "num", n, m.start(), m.end())
        for m in re.finditer(r"\b(run|if|unless|as|at|positioned|store|result|matches)\b", line):
            if m.start() > off + 7:
                self._tag("kw", n, m.start(), m.end())

    def _hl_json(self, n, line):
        for m in re.finditer(r'"(?:[^"\\]|\\.)*"(\s*:)?', line):
            self._tag("key" if m.group(1) else "str", n, m.start(), m.end() - (
                len(m.group(1)) if m.group(1) else 0))
            if not m.group(1) and re.fullmatch(r'"#?[a-z0-9_.\-]+:[a-z0-9_.\-/]+"', m.group(0)):
                self._tag("id", n, m.start(), m.end())
        for m in re.finditer(r"(?<![\w\"])-?\d+\.?\d*(?![\w\"])", line):
            self._tag("num", n, m.start(), m.end())
        for m in re.finditer(r"\b(true|false|null)\b", line):
            self._tag("kw", n, m.start(), m.end())

    # ---------- verificação ao digitar
    def schedule_lint(self, ms=600):
        if self._lint_job:
            self.after_cancel(self._lint_job)
        self._lint_job = self.after(ms, self.lint)

    def lint(self):
        self._lint_job = None
        self.page.lint_buffer(self)

    def show_problems(self, probs):
        self.problems = probs
        t = self.text
        t.tag_remove("error", "1.0", "end")
        t.tag_remove("warning", "1.0", "end")
        for p in probs:
            a = f"{p['line'] + 1}.{p['col']}"
            b = f"{p['line'] + 1}.{max(p['end'], p['col'] + 1)}"
            if p["col"] == 0 and p["end"] <= 1 and not p["file"].endswith(".mcfunction"):
                b = f"{p['line'] + 1}.end"
            t.tag_add("error" if p["sev"] == "error" else "warning", a, b)
        self._lines()

    def _hover(self, e):
        idx = self.text.index(f"@{e.x},{e.y}")
        line, col = (int(x) for x in idx.split("."))
        for p in self.problems:
            if p["line"] == line - 1 and p["col"] <= col <= max(p["end"], p["col"] + 1):
                self.page.tip.show(self.text, e.x_root + 12, e.y_root + 16,
                                   ("⛔ " if p["sev"] == "error" else "⚠ ") + p["msg"])
                return
        self.page.tip.hide()

    # ---------- autocompletar
    def complete(self, force=False):
        t = self.text
        prefix = t.get("insert linestart", "insert")
        ctx = self.page.ctx()
        if not ctx or not ctx.vd:
            if force:
                self.page.app.status.configure(text="Baixe os dados da versão para autocompletar.")
            return
        if self.kind == "mcfunction":
            if not force and not prefix.strip():
                self.page.popup.hide()
                return
            start, items, usage = mf.suggest(prefix, ctx)
            self.page.set_usage(usage)
            word = prefix[start:]
            if not force and (prefix.endswith(" ") and not items):
                self.page.popup.hide()
                return
            if len(items) == 1 and items[0][0] == word:
                self.page.popup.hide()
                return
        elif self.kind == "json":
            m = re.search(r'"(#?[a-z0-9_.\-]*:?[a-z0-9_.\-/]*)$', prefix)
            if not m or (not force and len(m.group(1)) < 2):
                self.page.popup.hide()
                return
            word = m.group(1)
            start = m.start(1)
            pool = sorted(ctx.vd.ids("minecraft:item") | ctx.vd.ids("minecraft:block"))
            bare = word.lstrip("#")
            items = [(x, "") for x in pool if x.startswith(bare) or x.startswith(
                "minecraft:" + bare)][:60]
        else:
            return
        if not items:
            self.page.popup.hide()
            return
        bbox = t.bbox("insert")
        if not bbox:
            return
        x = t.winfo_rootx() + bbox[0]
        y = t.winfo_rooty() + bbox[1] + bbox[3] + 2
        line = t.index("insert").split(".")[0]
        self.page.popup.show(self, x, y, items, f"{line}.{start}")


class Popup(tk.Toplevel):
    """Lista do autocompletar."""

    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.lb = tk.Listbox(self, bg="#22100a", fg=ED_FG, selectbackground=T.ACCENT,
                             selectforeground="#fff", font=("Consolas", 11), height=10,
                             width=46, borderwidth=1, relief="solid", activestyle="none",
                             highlightthickness=0)
        self.lb.pack(fill="both", expand=True)
        self.lb.bind("<Double-Button-1>", lambda e: self.accept())
        self.shown = False
        self.ed = None
        self.items = []

    def show(self, ed, x, y, items, start):
        self.ed, self.items, self.start = ed, items, start
        self.lb.delete(0, "end")
        for t, h in items:
            self.lb.insert("end", f"{t}   {h}" if h else t)
        self.lb.selection_set(0)
        self.lb.configure(height=min(10, len(items)))
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.lift()
        self.shown = True

    def hide(self):
        if self.shown:
            self.withdraw()
            self.shown = False

    def hide_if_unfocused(self):
        try:
            f = self.focus_get()
        except (KeyError, tk.TclError):
            f = None
        if f is not self.lb:
            self.hide()

    def move(self, d):
        cur = self.lb.curselection()
        i = (cur[0] if cur else 0) + d
        i = max(0, min(len(self.items) - 1, i))
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(i)
        self.lb.see(i)
        return "break"

    def accept(self):
        cur = self.lb.curselection()
        if not cur or not self.ed:
            self.hide()
            return
        text = self.items[cur[0]][0]
        t = self.ed.text
        t.delete(self.start, "insert")
        t.insert(self.start, text)
        self.hide()
        if self.ed.kind == "mcfunction" and not text.endswith(" "):
            nxt = t.get("insert", "insert+1c")
            if nxt in ("", "\n"):
                t.insert("insert", " ")
                self.ed.after(30, self.ed.complete)


class Tip(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.lbl = tk.Label(self, bg="#2a120a", fg=T.CREAM, font=("Segoe UI", 10),
                            justify="left", wraplength=420, padx=8, pady=5, borderwidth=1,
                            relief="solid")
        self.lbl.pack()
        self.cur = None

    def show(self, _w, x, y, text):
        if self.cur != text:
            self.lbl.configure(text=text)
            self.cur = text
        self.geometry(f"+{x}+{y}")
        self.deiconify()

    def hide(self):
        self.withdraw()
        self.cur = None


# ====================================================================== página
class DatapackPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.targets, self.target = [], None
        self.pack = None
        self.editors = {}           # caminho -> CodeEditor
        self.current = None
        self.all_problems = []
        self._sig = None
        self._watcher = None
        self._index_cache = None
        try:
            self.k = ctk.ScalingTracker.get_window_scaling(app)
        except Exception:
            self.k = 1.0
        self.popup = Popup(self)
        self.tip = Tip(self)
        self._style_tree()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        # ---- cabeçalho
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        ctk.CTkLabel(head, text="Datapacking Editor", font=("Segoe UI", 26, "bold")).pack(
            side="left")
        self.vstate = ctk.CTkLabel(head, text="", text_color=T.MUTED, font=("Segoe UI", 11))
        self.vstate.pack(side="left", padx=14)
        self.dl_btn = ctk.CTkButton(head, text="⬇ Baixar dados da versão", width=180,
                                    fg_color=T.GOLD, text_color=T.GOLD_TXT,
                                    hover_color=T.GREEN_H, command=self._download_data)
        # ---- destino / pack
        sel = ctk.CTkFrame(self, fg_color="transparent")
        sel.grid(row=1, column=0, sticky="ew", padx=18, pady=2)
        ctk.CTkLabel(sel, text="Onde:", text_color=T.MUTED).pack(side="left")
        self.tsel = ctk.CTkOptionMenu(sel, values=["…"], width=360, command=self._pick_target,
                                      dynamic_resizing=False)
        self.tsel.pack(side="left", padx=(6, 14))
        ctk.CTkLabel(sel, text="Pack:", text_color=T.MUTED).pack(side="left")
        self.psel = ctk.CTkOptionMenu(sel, values=["(nenhum)"], width=220,
                                      command=self._pick_pack, dynamic_resizing=False)
        self.psel.pack(side="left", padx=6)
        ctk.CTkButton(sel, text="＋ Novo pack", width=110, command=self._new_pack).pack(
            side="left", padx=4)
        self.wver = ctk.CTkOptionMenu(sel, values=["26.3"], width=110,
                                      command=self._workspace_version)
        self.link_btn = ctk.CTkButton(sel, text="🔗 Testar num mundo…", width=160,
                                      fg_color=T.CARD, hover_color=T.CARD_H,
                                      command=self._link)
        # ---- barra de ferramentas
        bar = ctk.CTkFrame(self, fg_color=T.PANEL, corner_radius=10)
        bar.grid(row=2, column=0, sticky="ew", padx=18, pady=(6, 6))

        def b(text, cmd, main=False, w=None):
            btn = ctk.CTkButton(bar, text=text, command=cmd, height=30, width=w or 0,
                                fg_color=T.GOLD if main else T.CARD,
                                text_color=T.GOLD_TXT if main else T.CREAM,
                                hover_color=T.GREEN_H if main else T.CARD_H)
            btn.pack(side="left", padx=3, pady=6)
            return btn
        b("💾 Salvar", self.save_all)
        b("✨ Templates", self._templates)
        b("📦 Importar do Minecraft", self._import)
        b("✔ Verificar", self.check_all)
        self.reload_btn = b("🔄 Recarregar no jogo", self._reload, main=True)
        b("📁 Pasta", self._open_folder)
        b("💻 VS Code", self._vscode)
        b("⋯", self._more, w=36)
        # ---- área principal
        body = tk.PanedWindow(self, orient="horizontal", bg=T.BG, sashwidth=5, bd=0,
                              sashrelief="flat")
        body.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 10))
        left = tk.Frame(body, bg=T.PANEL)
        tk.Label(left, text="  ARQUIVOS", bg=T.PANEL, fg=T.MUTED, anchor="w",
                 font=("Segoe UI", 9, "bold")).pack(fill="x", pady=(6, 2))
        self.tree = ttk.Treeview(left, show="tree", style="DP.Treeview", selectmode="browse")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self._tree_open)
        self.tree.bind("<Return>", self._tree_open)
        self.tree.bind("<Button-3>", self._tree_menu)
        k = self.k
        body.add(left, width=int(190 * k), minsize=int(130 * k), stretch="never")
        mid = tk.PanedWindow(body, orient="vertical", bg=T.BG, sashwidth=5, bd=0)
        edwrap = tk.Frame(mid, bg=ED_BG)
        self.tabs = tk.Frame(edwrap, bg=T.PANEL)
        self.tabs.pack(fill="x")
        self.findbar = tk.Frame(edwrap, bg=T.CARD)
        self.edhost = tk.Frame(edwrap, bg=ED_BG)
        self.edhost.pack(fill="both", expand=True)
        self.welcome = ctk.CTkLabel(self.edhost, text="", text_color=T.MUTED, justify="center",
                                    font=("Segoe UI", 13))
        self.welcome.place(relx=0.5, rely=0.45, anchor="center")
        mid.add(edwrap, minsize=200, stretch="always")
        pr = tk.Frame(mid, bg=T.PANEL)
        ph = tk.Frame(pr, bg=T.PANEL)
        ph.pack(fill="x")
        self.prob_lbl = tk.Label(ph, text="  PROBLEMAS", bg=T.PANEL, fg=T.MUTED, anchor="w",
                                 font=("Segoe UI", 9, "bold"))
        self.prob_lbl.pack(side="left", pady=4)
        self.fix_btn = ctk.CTkButton(ph, text="🔧 Corrigir", width=90, height=24,
                                     fg_color=T.CARD, hover_color=T.CARD_H,
                                     command=self._fix_selected)
        self.fix_btn.pack(side="right", padx=6, pady=3)
        self.plist = ttk.Treeview(pr, columns=("where", "msg"), show="tree", height=6,
                                  style="DP.Treeview")
        self.plist.column("#0", width=int(34 * k), stretch=False)
        self.plist.column("where", width=int(250 * k), stretch=False)
        self.plist.column("msg", width=int(600 * k))
        self.plist.tag_configure("error", foreground="#ff6b6b")
        self.plist.tag_configure("warning", foreground=T.GOLD)
        self.plist.pack(fill="both", expand=True)
        self.plist.bind("<Double-Button-1>", self._prob_open)
        self.plist.bind("<<TreeviewSelect>>", lambda e: self._prob_sel())
        mid.add(pr, height=int(150 * k), minsize=int(60 * k), stretch="never")
        body.add(mid, minsize=int(300 * k), stretch="always")
        # assistente
        self.asst = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=0)
        self._build_assistant(self.asst)
        body.add(self.asst, width=int(270 * k), minsize=int(220 * k), stretch="never")
        self.body = body
        if dp.links():
            self._start_watcher()
        self._watch_tick()

    # ------------------------------------------------------------ estilo
    def _style_tree(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("DP.Treeview", background=T.PANEL, fieldbackground=T.PANEL,
                     foreground=T.CREAM, borderwidth=0, rowheight=int(22 * self.k), font=("Segoe UI", 10))
        st.map("DP.Treeview", background=[("selected", SEL)],
               foreground=[("selected", "#ffffff")])
        st.layout("DP.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    # ------------------------------------------------------------ assistente
    def _build_assistant(self, f):
        ctk.CTkLabel(f, text="🤖 Assistente", font=("Segoe UI", 15, "bold")).pack(
            anchor="w", padx=12, pady=(10, 2))
        self.a_usage = ctk.CTkLabel(f, text="", text_color=T.GOLD, wraplength=235,
                                    justify="left", anchor="w", font=("Consolas", 11))
        self.a_usage.pack(fill="x", padx=12)
        self.a_line = ctk.CTkLabel(f, text="Abra um arquivo e eu explico cada linha.",
                                   text_color=T.CREAM, wraplength=235, justify="left",
                                   anchor="w", font=("Segoe UI", 11))
        self.a_line.pack(fill="x", padx=12, pady=(4, 2))
        self.a_prob = ctk.CTkFrame(f, fg_color="transparent")
        self.a_prob.pack(fill="x", padx=8)
        ctk.CTkFrame(f, height=1, fg_color=T.CARD_H).pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(f, text="Pergunte ou procure um trecho:", text_color=T.MUTED,
                     font=("Segoe UI", 11)).pack(anchor="w", padx=12)
        self.ask = ctk.CTkEntry(f, placeholder_text="ex.: como contar mortes?")
        self.ask.pack(fill="x", padx=10, pady=4)
        self.ask.bind("<Return>", lambda e: self._ask())
        self.answers = ctk.CTkScrollableFrame(f, fg_color="transparent")
        self.answers.pack(fill="both", expand=True, padx=2, pady=(0, 6))
        self._show_snippets(dphelp.SNIPPETS[:10], [])

    def _show_snippets(self, snippets, answers):
        for w in self.answers.winfo_children():
            w.destroy()
        for a in answers:
            ctk.CTkLabel(self.answers, text="💡 " + a, wraplength=225, justify="left",
                         anchor="w", font=("Segoe UI", 11), text_color=T.CREAM).pack(
                fill="x", pady=3, padx=4)
        if snippets:
            ctk.CTkLabel(self.answers, text="Trechos prontos (clique p/ inserir):",
                         text_color=T.MUTED, font=("Segoe UI", 10)).pack(anchor="w", padx=4)
        for item in snippets:
            title, code = item[0], item[-1]
            c = ctk.CTkFrame(self.answers, fg_color=T.CARD, corner_radius=8, cursor="hand2")
            c.pack(fill="x", pady=2, padx=2)
            l1 = ctk.CTkLabel(c, text=title, anchor="w", font=("Segoe UI", 11, "bold"))
            l1.pack(fill="x", padx=8, pady=(4, 0))
            l2 = ctk.CTkLabel(c, text=code if len(code) < 70 else code[:68] + "…", anchor="w",
                              justify="left", wraplength=245, font=("Consolas", 10),
                              text_color=T.MUTED)
            l2.pack(fill="x", padx=8, pady=(0, 4))
            for w in (c, l1, l2):
                w.bind("<Button-1>", lambda e, code=code: self.insert_snippet(code))

    def _ask(self):
        q = self.ask.get().strip()
        if not q:
            self._show_snippets(dphelp.SNIPPETS[:10], [])
            return
        ans, snips = dphelp.ask(q)
        if not ans and not snips:
            ans = ["Não achei nada sobre isso. Tente palavras como: placar, item, mensagem, "
                   "teleportar, receita, drop, repetir, reload."]
        self._show_snippets(snips, ans)

    def insert_snippet(self, code):
        ed = self.current
        if not ed or ed.kind != "mcfunction":
            messagebox.showinfo("Trecho", "Abra um arquivo .mcfunction para inserir o trecho.")
            return
        t = ed.text
        if t.get("insert linestart", "insert lineend").strip():
            t.mark_set("insert", "insert lineend")
            t.insert("insert", "\n")
        t.insert("insert", code)
        t.focus_set()

    def set_usage(self, usage):
        self.a_usage.configure(text=("Próximo: " + usage) if usage else "")

    def cursor_changed(self, ed):
        if ed is not self.current:
            return
        line_no = int(ed.text.index("insert").split(".")[0]) - 1
        line = ed.text.get("insert linestart", "insert lineend")
        if ed.kind == "mcfunction":
            txt = dphelp.explain_line(line) or "Linha vazia. Comece digitando um comando " \
                                               "(Ctrl+Espaço mostra as opções)."
        else:
            r = dp.id_of(self.pack, ed.path) if self.pack else None
            folder = r[0] if r else ""
            key = "tags" if folder.startswith("tags") else "worldgen" if folder.startswith(
                "worldgen") else dp.PLURAL.get(folder, folder)
            txt = dphelp.FILES.get(key, "pack.mcmeta: nome, descrição e formato do pack."
                                   if ed.path.endswith("pack.mcmeta") else "")
        self.a_line.configure(text=txt)
        if ed.kind != "mcfunction":
            self.set_usage("")
        if ed.kind == "mcfunction":
            ctx = self.ctx()
            if ctx and ctx.vd:
                prefix = ed.text.get("insert linestart", "insert")
                try:
                    self.set_usage(mf.suggest(prefix, ctx)[2])
                except Exception:
                    self.set_usage("")
        for w in self.a_prob.winfo_children():
            w.destroy()
        for p in [p for p in ed.problems if p["line"] == line_no][:3]:
            box = ctk.CTkFrame(self.a_prob, fg_color="#3a0d0a" if p["sev"] == "error" else
                               "#3a2a08", corner_radius=8)
            box.pack(fill="x", pady=2)
            ctk.CTkLabel(box, text=("⛔ " if p["sev"] == "error" else "⚠ ") + p["msg"],
                         wraplength=225, justify="left", anchor="w",
                         font=("Segoe UI", 11)).pack(fill="x", padx=8, pady=4)
            m = re.search(r"quis dizer ([^?]+)\?", p["msg"])
            if m:
                ctk.CTkButton(box, text=f"Trocar por {m.group(1)}", height=24,
                              fg_color=T.GOLD, text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                              command=lambda p=p, s=m.group(1): self._replace_range(
                                  ed, p, s)).pack(anchor="w", padx=8, pady=(0, 6))
            elif p.get("fix"):
                ctk.CTkButton(box, text="🔧 Corrigir", height=24, fg_color=T.GOLD,
                              text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                              command=lambda p=p: self.fix(p)).pack(anchor="w", padx=8,
                                                                    pady=(0, 6))

    def _replace_range(self, ed, p, new):
        t = ed.text
        a, b = f"{p['line'] + 1}.{p['col']}", f"{p['line'] + 1}.{p['end']}"
        old = t.get(a, b)
        m = re.match(r"^(#?)([a-z0-9_.\-:/]+)(.*)$", old, re.S)
        if m:
            t.delete(a, f"{a}+{len(m.group(1)) + len(m.group(2))}c")
            t.insert(a, m.group(1) + new)
        ed.schedule_lint(50)

    # ------------------------------------------------------------ destinos e packs
    def on_show(self):
        self.app.bg(dp.targets, self._got_targets)

    def _got_targets(self, targets):
        self.targets = targets
        labels = [t["label"] for t in targets]
        self.tsel.configure(values=labels)
        keep = self.target and next((t for t in targets if t["path"] == self.target["path"]),
                                    None)
        if keep:
            self.target = keep
            self.tsel.set(keep["label"])
            self._refresh_packs()
        else:
            self._pick_target(labels[0])
        vs = sorted({t["mc"] for t in targets if t.get("mc")} | {dp.newest_version()},
                    key=dp._vtuple, reverse=True)
        self.wver.configure(values=vs)

    def _pick_target(self, label):
        if not self._confirm_leave():
            self.tsel.set(self.target["label"] if self.target else label)
            return
        t = next((x for x in self.targets if x["label"] == label), None)
        if not t:
            return
        if t.get("official") and not getattr(self, "_ok_official", False):
            if not messagebox.askyesno(
                    "Mundo da .minecraft",
                    "Esse mundo fica na pasta .minecraft do launcher oficial. Editar os "
                    "datapacks dele muda o mundo lá também.\n\nContinuar?"):
                self.tsel.set(self.target["label"] if self.target else self.targets[0]["label"])
                return
            self._ok_official = True
        self.target = t
        self.tsel.set(label)
        self._close_all()
        self.pack = None            # o pack do lugar anterior não vale mais
        self.all_problems = []
        self._fill_tree()
        self._fill_problems()
        ws = t["kind"] == "workspace"
        if ws:
            self.wver.set(t["mc"])
            self.wver.pack(side="left", padx=4)
            self.link_btn.pack(side="left", padx=4)
        else:
            self.wver.pack_forget()
            self.link_btn.pack_forget()
        self._version_state()
        self._refresh_packs()

    def _workspace_version(self, v):
        dp.set_workspace_version(v)
        self.target["mc"] = v
        self._version_state()
        self.check_all()

    def _version_state(self):
        mc = self.target["mc"]
        vi = dp.info(mc)
        if vi["has_reports"]:
            self.vstate.configure(text=f"Minecraft {mc} · formato {vi['format']} · "
                                       "verificador e autocompletar ligados ✔")
            self.dl_btn.pack_forget()
        else:
            self.vstate.configure(text=f"Minecraft {mc} · sem os dados da versão (verificação "
                                       "só de JSON/pastas)")
            self.dl_btn.pack(side="left", padx=6)

    def _download_data(self, prepare=dp.prepare):
        mc = self.target["mc"]
        self.app.task(lambda: prepare(mc, self.app.progress),
                      lambda _r: (dp.VersionData._cache.pop(mc, None), self._version_state(),
                                  self.check_all()), "Dados da versão")

    def _refresh_packs(self, select=None):
        packs = dp.list_packs(self.target)
        self.packs = packs
        names = [self._pack_label(p) for p in packs]
        self.psel.configure(values=names or ["(nenhum)"])
        cur = select or (os.path.basename(self.pack) if self.pack else None)
        # os .zip só abrem quando escolhidos: abrir pergunta se é para descompactar
        folders = [p for p in packs if not p["zip"]]
        pick = next((p for p in folders if p["name"] == cur), None) or next(iter(folders), None)
        if pick:
            self._pick_pack(self._pack_label(pick))
        else:
            self.psel.set(names[0] if names else "(nenhum)")
            self.pack = None
            self._link_state()
            self._fill_tree()
            self._welcome()

    @staticmethod
    def _pack_label(p):
        return ("🗜 " if p["zip"] else "📦 ") + p["name"]

    def _pick_pack(self, label):
        p = next((p for p in self.packs if label == self._pack_label(p)), None)
        if not p:
            return
        if p["zip"]:
            if messagebox.askyesno("Pack compactado", f"'{p['name']}' está em .zip. "
                                   "Descompactar para editar? (o .zip vai para a lixeira)"):
                try:
                    path = dp.unzip_pack(p["path"])
                except Exception as e:
                    messagebox.showerror("Pack compactado", str(e))
                    path = self.pack
                self._refresh_packs(os.path.basename(path) if path else None)
            else:
                self.psel.set(("📦 " + os.path.basename(self.pack)) if self.pack else "(nenhum)")
            return
        if self.pack != p["path"] and not self._confirm_leave():
            self.psel.set("📦 " + os.path.basename(self.pack))
            return
        if self.pack != p["path"]:
            self._close_all()
        self.pack = p["path"]
        self.psel.set(label)
        self._link_state()
        self._fill_tree()
        self._welcome()
        self.check_all()

    def _link_state(self):
        dest = dp.links().get(os.path.basename(self.pack or ""))
        self.link_btn.configure(text="🔗 " + os.path.basename(os.path.dirname(
            dest.rstrip("\\/"))) if dest else "🔗 Testar num mundo…")

    def _welcome(self):
        if self.current:
            self.welcome.place_forget()
            return
        if not self.pack and any(p["zip"] for p in getattr(self, "packs", [])):
            txt = ("Os packs daqui estão em .zip.\nEscolha um em Pack para descompactar e editar.")
        elif not self.pack:
            txt = ("Nenhum datapack aqui ainda.\nClique em ＋ Novo pack para começar\n"
                   "(depois use ✨ Templates para ganhar tempo).")
        else:
            txt = ("Abra um arquivo na árvore à esquerda.\n\n"
                   "Ctrl+S salvar · Ctrl+Espaço sugestões · Ctrl+F procurar\n"
                   "Ctrl+/ comentar · Ctrl+D duplicar linha · Ctrl+Shift+F formatar JSON")
        self.welcome.configure(text=txt)
        self.welcome.place(relx=0.5, rely=0.45, anchor="center")
        self.welcome.lift()

    def _new_pack(self):
        d = NewPackDialog(self)
        self.wait_window(d)
        if not d.result:
            return
        name, ns, desc, tpl = d.result
        try:
            p = dp.create_pack(self.target, name, ns, desc)
            first = None
            if tpl:
                first = dp.apply_template(p, ns, "basico", self.target["mc"])[0]
        except Exception as e:
            messagebox.showerror("Novo pack", str(e))
            return
        self._refresh_packs(name)
        if first and self.pack and os.path.normcase(self.pack) == os.path.normcase(p):
            self.open_file(first)
        self.app.status.configure(text=f"Pack {name} criado")

    # ------------------------------------------------------------ árvore
    def _fill_tree(self):
        tr = self.tree
        open_ = {tr.item(i, "values")[0] for i in self._all_items() if tr.item(i, "open")}
        tr.delete(*tr.get_children())
        self._index_cache = None
        if not self.pack:
            return
        probs = {}
        for p in self.all_problems:
            probs[os.path.normcase(p["file"])] = min(probs.get(os.path.normcase(p["file"]), 2),
                                                     0 if p["sev"] == "error" else 1)

        def add(parent, path):
            try:
                items = sorted(os.listdir(path), key=lambda n: (not os.path.isdir(
                    os.path.join(path, n)), n.lower()))
            except OSError:
                return
            for n in items:
                full = os.path.join(path, n)
                if n.startswith(".") or (path == self.pack and n.lower() == "pack.png" and False):
                    continue
                isdir = os.path.isdir(full)
                mark = probs.get(os.path.normcase(full))
                icon = "📁" if isdir else "⚙" if n.endswith(".mcfunction") else "{}" if \
                    n.endswith((".json", ".mcmeta")) else "🧱" if n.endswith(".nbt") else "📄"
                badge = "   ✖" if mark == 0 else "   ▲" if mark == 1 else ""
                node = tr.insert(parent, "end", text=f" {icon}  {n}{badge}", values=(full,),
                                 open=full in open_ or (isdir and n in ("data",)))
                if isdir:
                    add(node, full)
        add("", self.pack)

    def _all_items(self, parent=""):
        for i in self.tree.get_children(parent):
            yield i
            yield from self._all_items(i)

    def _tree_path(self):
        s = self.tree.selection()
        return self.tree.item(s[0], "values")[0] if s else None

    def _tree_open(self, _e=None):
        p = self._tree_path()
        if p and os.path.isfile(p):
            self.open_file(p)

    def _tree_menu(self, e):
        row = self.tree.identify_row(e.y)
        if row:
            self.tree.selection_set(row)
        p = self._tree_path() or self.pack
        if not p:
            return
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        m.add_command(label="Nova função (.mcfunction)", command=lambda: self._new_file(
            folder, ".mcfunction"))
        m.add_command(label="Novo JSON", command=lambda: self._new_file(folder, ".json"))
        m.add_command(label="Nova pasta", command=lambda: self._new_folder(folder))
        if p != self.pack:
            m.add_separator()
            m.add_command(label="Renomear…", command=lambda: self._rename(p))
            m.add_command(label="Excluir (vai para a lixeira)", command=lambda: self._delete(p))
        m.add_separator()
        m.add_command(label="Mostrar na pasta", command=lambda: T.open_path(folder))
        m.tk_popup(e.x_root, e.y_root)

    def _ask_name(self, title, default=""):
        n = simpledialog.askstring(title, "Nome (minúsculas, sem espaço):", initialvalue=default,
                                   parent=self)
        if not n:
            return None
        n = n.strip().lower().replace(" ", "_")
        if not re.fullmatch(r"[a-z0-9_.\-/]+", n) or any(
                x in ("", ".", "..") for x in n.split("/")):
            messagebox.showwarning(title, "Use só a-z, 0-9, _ - . /")
            return None
        return n

    def _new_file(self, folder, ext):
        n = self._ask_name("Novo arquivo")
        if not n:
            return
        p = os.path.join(folder, *(n if n.endswith(ext) else n + ext).split("/"))
        if os.path.exists(p):
            messagebox.showwarning("Novo arquivo", "Já existe.")
            return
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            dp.write_text(p, "" if ext == ".mcfunction" else "{\n  \n}\n")
        except OSError as e:
            messagebox.showerror("Novo arquivo", str(e))
            return
        self._fill_tree()
        self.open_file(p)

    def _new_folder(self, folder):
        n = self._ask_name("Nova pasta")
        if n:
            try:
                os.makedirs(os.path.join(folder, *n.split("/")), exist_ok=True)
            except OSError as e:
                messagebox.showerror("Nova pasta", str(e))
            self._fill_tree()

    def _rename(self, p):
        n = self._ask_name("Renomear", os.path.basename(p))
        if not n or n == os.path.basename(p):
            return
        dst = os.path.join(os.path.dirname(p), n)
        if dplint.other_file(p, dst):
            messagebox.showwarning("Renomear", "Já existe um arquivo com esse nome.")
            return
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.rename(p, dst)
        except OSError as e:
            messagebox.showerror("Renomear", str(e))
            return
        self._moved(p, dst)
        self._fill_tree()
        self.check_all()

    @staticmethod
    def _inside(path, folder):
        """path é o próprio folder ou está dentro dele."""
        a, b = os.path.normcase(os.path.normpath(path)), os.path.normcase(os.path.normpath(folder))
        return a == b or a.startswith(b + os.sep)

    def _moved(self, old, new):
        """Um arquivo ou pasta mudou de nome: as abas abertas seguem o novo caminho."""
        old, new = os.path.normpath(old), os.path.normpath(new)
        eds = {}
        for path, ed in self.editors.items():
            if self._inside(path, old):
                ed.path = path = new + path[len(old):]
                ed.kind = _kind(path)
                ed.highlight()
            eds[path] = ed
        self.editors = eds
        self._render_tabs()

    def _delete(self, p):
        if not messagebox.askyesno("Excluir", f"Mandar '{os.path.basename(p)}' para a lixeira "
                                   "do launcher? (dá para recuperar em dados/lixeira)"):
            return
        try:
            dp.to_trash(p)
        except OSError as e:
            messagebox.showerror("Excluir", str(e))
            return
        for path, ed in list(self.editors.items()):
            if self._inside(path, p):
                self._close(ed, ask=False)
        self._fill_tree()
        self.check_all()

    # ------------------------------------------------------------ abas
    def open_file(self, path, line=None, col=0, end=None):
        path = os.path.normpath(path)
        if path.endswith((".nbt", ".png")):
            messagebox.showinfo("Arquivo", "Esse arquivo não é texto (estrutura/imagem). "
                                "Use 📁 Pasta para abrir com outro programa.")
            return
        ed = self.editors.get(path)
        if not ed:
            ed = CodeEditor(self.edhost, self, path)
            self.editors[path] = ed
        self._activate(ed)
        if line is not None:
            ed.goto(line, col, end)

    def _activate(self, ed):
        if self.current and self.current is not ed:
            self.current.pack_forget()
        self.current = ed
        self.welcome.place_forget()
        ed.pack(fill="both", expand=True)
        self._render_tabs()
        ed.text.focus_set()
        ed._cursor_moved()

    def _render_tabs(self):
        for w in self.tabs.winfo_children():
            w.destroy()
        for path, ed in self.editors.items():
            on = ed is self.current
            f = tk.Frame(self.tabs, bg=ED_BG if on else T.PANEL)
            f.pack(side="left", padx=(0, 1))
            name = os.path.basename(path) + (" •" if ed.dirty else "")
            bad = any(p["sev"] == "error" for p in ed.problems)
            l = tk.Label(f, text=name, bg=f["bg"], fg="#ff8080" if bad else (
                T.CREAM if on else T.MUTED), font=("Segoe UI", 10), padx=10, pady=5,
                         cursor="hand2")
            l.pack(side="left")
            x = tk.Label(f, text="✕", bg=f["bg"], fg=T.MUTED, font=("Segoe UI", 9), padx=6,
                         cursor="hand2")
            x.pack(side="left")
            l.bind("<Button-1>", lambda e, ed=ed: self._activate(ed))
            l.bind("<Button-2>", lambda e, ed=ed: self._close(ed))
            x.bind("<Button-1>", lambda e, ed=ed: self._close(ed))

    def tab_state_changed(self, _ed):
        self._render_tabs()

    def _close(self, ed, ask=True):
        if ask and ed.dirty:
            r = messagebox.askyesnocancel("Salvar?", f"Salvar '{os.path.basename(ed.path)}' "
                                          "antes de fechar?")
            if r is None:
                return False
            if r and not ed.save():
                return False
        self.editors.pop(ed.path, None)
        ed.destroy()
        if self.current is ed:
            self.current = None
            if self.editors:
                self._activate(list(self.editors.values())[-1])
        self._render_tabs()
        self._welcome()
        return True

    def _close_all(self):
        for ed in list(self.editors.values()):
            self._close(ed, ask=False)

    def _confirm_leave(self):
        dirty = [e for e in self.editors.values() if e.dirty]
        if not dirty:
            return True
        r = messagebox.askyesnocancel("Salvar?", f"{len(dirty)} arquivo(s) com mudanças não "
                                      "salvas. Salvar agora?")
        if r is None:
            return False
        # com "Não" as abas seguem marcadas: quem chamou ainda pode desistir de sair
        return not r or all([e.save() for e in dirty])

    def save_all(self):
        """False se algum arquivo não pôde ser salvo (o erro já foi mostrado)."""
        done = [ed.save() for ed in list(self.editors.values()) if ed.dirty]
        n = sum(done)
        self.app.status.configure(text=f"{n} arquivo(s) salvos" if n else
                                  "Não consegui salvar" if done else "Nada para salvar")
        return all(done)

    def after_save(self, ed):
        self._sync_linked()
        self.check_all()

    # ------------------------------------------------------------ procurar
    def find_bar(self, replace=False):
        fb = self.findbar
        for w in fb.winfo_children():
            w.destroy()
        self.f_q = ctk.CTkEntry(fb, placeholder_text="procurar", width=200, height=26)
        self.f_q.pack(side="left", padx=6, pady=4)
        self.f_r = ctk.CTkEntry(fb, placeholder_text="trocar por", width=180, height=26)
        if replace:
            self.f_r.pack(side="left", padx=2)
        ctk.CTkButton(fb, text="Próximo", width=70, height=26, fg_color=T.CARD_H,
                      command=self._find_next).pack(side="left", padx=2)
        if replace:
            ctk.CTkButton(fb, text="Trocar todos", width=90, height=26, fg_color=T.CARD_H,
                          command=self._replace_all).pack(side="left", padx=2)
        self.f_info = tk.Label(fb, text="", bg=T.CARD, fg=T.MUTED)
        self.f_info.pack(side="left", padx=6)
        x = tk.Label(fb, text="✕", bg=T.CARD, fg=T.MUTED, cursor="hand2")
        x.pack(side="right", padx=8)
        x.bind("<Button-1>", lambda e: self._close_find())
        fb.pack(fill="x", before=self.edhost)
        self.f_q.bind("<Return>", lambda e: self._find_next())
        self.f_q.bind("<KeyRelease>", lambda e: self._find_mark())
        self.f_q.bind("<Escape>", lambda e: self._close_find())
        if self.current:
            try:
                sel = self.current.text.get("sel.first", "sel.last")
                if sel and "\n" not in sel:
                    self.f_q.insert(0, sel)
            except tk.TclError:
                pass
        self.f_q.focus_set()
        self._find_mark()

    def _close_find(self):
        self.findbar.pack_forget()
        if self.current:
            self.current.text.tag_remove("found", "1.0", "end")
            self.current.text.focus_set()

    def _find_mark(self):
        ed = self.current
        if not ed:
            return 0
        t = ed.text
        t.tag_remove("found", "1.0", "end")
        q = self.f_q.get()
        n = 0
        if q:
            i = "1.0"
            while True:
                i = t.search(q, i, "end", nocase=True)
                if not i:
                    break
                j = f"{i}+{len(q)}c"
                t.tag_add("found", i, j)
                i = j
                n += 1
        self.f_info.configure(text=f"{n} encontrado(s)" if q else "")
        return n

    def _find_next(self):
        ed = self.current
        q = self.f_q.get()
        if not ed or not q:
            return
        t = ed.text
        i = t.search(q, "insert+1c", "end", nocase=True) or t.search(q, "1.0", "end",
                                                                     nocase=True)
        if i:
            t.mark_set("insert", i)
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", i, f"{i}+{len(q)}c")
            t.see(i)

    def _replace_all(self):
        ed = self.current
        q, r = self.f_q.get(), self.f_r.get()
        if not ed or not q:
            return
        t = ed.text
        n = 0
        i = "1.0"
        t.edit_separator()
        while True:
            i = t.search(q, i, "end", nocase=True)
            if not i:
                break
            t.delete(i, f"{i}+{len(q)}c")
            t.insert(i, r)
            i = f"{i}+{len(r)}c"
            n += 1
        t.edit_separator()
        self.f_info.configure(text=f"{n} trocado(s)")

    # ------------------------------------------------------------ verificação
    def ctx(self):
        if not self.target:
            return None
        vd = dp.VersionData.get(self.target["mc"])
        vd = vd if vd and vd.ok() else None
        return mf.Ctx(vd, self._index() if self.pack else None)

    def _index(self):
        """Índice dos packs do mundo, guardado até algo mudar (refazer a cada tecla trava em
        packs grandes)."""
        if not self._index_cache:
            self._index_cache = dplint.Index([self.pack, *self._siblings()])
        return self._index_cache

    def _siblings(self):
        if not self.pack:
            return []
        d = os.path.dirname(self.pack)
        return [os.path.join(d, n) for n in os.listdir(d) if os.path.isdir(
            os.path.join(d, n)) and os.path.join(d, n) != self.pack]

    def lint_buffer(self, ed):
        """Verifica o texto do editor (mesmo sem salvar)."""
        if not self.pack or not self.target:
            return
        text = ed.content()
        probs = []
        if ed.kind == "json":
            try:
                json.loads(text)
            except json.JSONDecodeError as e:
                probs = [dplint._p(ed.path, e.lineno - 1, e.colno - 1, e.colno,
                                   "JSON inválido: " + dplint._pt(e.msg))]
            if not probs:
                probs = [p for p in self._file_problems(ed.path, text)]
        elif ed.kind == "mcfunction":
            probs = self._file_problems(ed.path, text)
        ed.show_problems(probs)
        others = [p for p in self.all_problems if os.path.normcase(p["file"]) !=
                  os.path.normcase(ed.path)]
        self.all_problems = probs + others
        self._fill_problems()
        self._render_tabs()
        if ed is self.current:
            self.cursor_changed(ed)

    def _file_problems(self, path, text):
        """Problemas de um arquivo usando o texto atual (grava num temporário em memória)."""
        mc = self.target["mc"]
        vd = dp.VersionData.get(mc)
        vd = vd if vd and vd.ok() else None
        idx = self._index()
        ctx = mf.Ctx(vd, idx)
        r = dp.id_of(self.pack, path)
        folder = dp.PLURAL.get(r[0], r[0]) if r else ""
        if path.endswith(".mcfunction"):
            return dplint._check_function(path, text, ctx, idx, vd)
        if os.path.basename(path) == "pack.mcmeta":
            tmp = path + ".chaortic_tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                probs = dplint._check_meta(tmp, dp.info(mc)["format"], dp.info(mc)["minor"], mc)
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            for p in probs:
                p["file"] = path
            return probs
        return dplint._check_json(path, text, folder, ctx, idx, vd, dp.info(mc)["format"])

    def check_all(self):
        if not self.pack or not self.target:
            self.all_problems = []
            self._fill_problems()
            return
        pack, mc, sib = self.pack, self.target["mc"], self._siblings()

        def done(probs):
            if pack != self.pack:
                return
            open_paths = {os.path.normcase(p): ed for p, ed in self.editors.items()}
            # arquivos abertos e alterados: vale o que está no editor
            dirty = {k for k, ed in open_paths.items() if ed.dirty}
            self.all_problems = [p for p in probs if os.path.normcase(p["file"]) not in dirty]
            for k in dirty:
                self.lint_buffer(open_paths[k])
            for k, ed in open_paths.items():
                if k not in dirty:
                    ed.show_problems([p for p in probs if os.path.normcase(p["file"]) == k])
            self._fill_problems()
            self._fill_tree()
            self._render_tabs()
            if self.current:
                self.cursor_changed(self.current)
        self.app.bg(lambda: dplint.check_pack(pack, mc, sib), done)

    def _fill_problems(self):
        pl = self.plist
        pl.delete(*pl.get_children())
        errs = sum(p["sev"] == "error" for p in self.all_problems)
        warns = len(self.all_problems) - errs
        self.prob_lbl.configure(text=f"  PROBLEMAS   ⛔ {errs}   ⚠ {warns}" if self.all_problems
                                else "  PROBLEMAS   ✔ nenhum problema encontrado")
        self._probs_by_iid = {}
        for p in self.all_problems:
            try:
                rel = os.path.relpath(p["file"], self.pack).replace("\\", "/")
            except ValueError:
                rel = p["file"]
            iid = pl.insert("", "end", text=" ✖" if p["sev"] == "error" else " ▲",
                            values=(f"{rel}:{p['line'] + 1}", p["msg"]), tags=(p["sev"],))
            self._probs_by_iid[iid] = p
        self._prob_sel()

    def _prob_sel(self):
        s = self.plist.selection()
        p = self._probs_by_iid.get(s[0]) if s else None
        self.fix_btn.configure(state="normal" if p and p.get("fix") else "disabled")

    def _prob_open(self, _e=None):
        s = self.plist.selection()
        p = self._probs_by_iid.get(s[0]) if s else None
        if not p:
            return
        if os.path.isfile(p["file"]):
            self.open_file(p["file"], p["line"], p["col"], p["end"])
        else:
            self._select_in_tree(p["file"])

    def _select_in_tree(self, path):
        for i in self._all_items():
            if os.path.normcase(self.tree.item(i, "values")[0]) == os.path.normcase(path):
                self.tree.see(i)
                self.tree.selection_set(i)
                return

    def _fix_selected(self):
        s = self.plist.selection()
        p = self._probs_by_iid.get(s[0]) if s else None
        if p:
            self.fix(p)

    def fix(self, p):
        ed = self.editors.get(os.path.normpath(p["file"]))
        if ed and ed.dirty and not ed.save():
            return
        try:
            res = dplint.apply_fix(self.pack, p, self.target["mc"])
        except Exception as e:
            messagebox.showerror("Corrigir", str(e))
            return
        for old, new in p.pop("moved", []):
            self._moved(old, new)
        if ed and os.path.isfile(ed.path):
            ed.reload_from_disk()
        elif ed:
            self._close(ed, ask=False)
        self._fill_tree()
        self.check_all()
        if res and res.endswith(".mcfunction") and (p.get("fix") or "").startswith("create_fn"):
            self.open_file(res)
        self.app.status.configure(text="Corrigido ✔" if res else "Nada para corrigir")

    # ------------------------------------------------------------ templates / importar
    def _need_pack(self):
        if not self.pack:
            messagebox.showinfo("Datapack", "Crie ou escolha um pack primeiro (＋ Novo pack).")
            return False
        return True

    def _templates(self):
        if not self._need_pack():
            return
        d = TemplateDialog(self)
        self.wait_window(d)
        if not d.result:
            return
        key, ns, opts = d.result
        try:
            made = dp.apply_template(self.pack, ns, key, self.target["mc"], opts)
        except Exception as e:
            messagebox.showerror("Template", str(e))
            return
        self._fill_tree()
        for ed in list(self.editors.values()):
            if os.path.normcase(ed.path) in {os.path.normcase(m) for m in made} and not ed.dirty:
                ed.reload_from_disk()
        if made:
            self.open_file(made[0])
        self.check_all()
        self.app.status.configure(text=f"Template criado: {len(made)} arquivo(s)")

    def _import(self):
        if not self._need_pack():
            return
        vd = dp.VersionData.get(self.target["mc"])
        if not vd or not os.path.isfile(vd.jar):
            if messagebox.askyesno("Importar", "Preciso baixar os dados oficiais desta versão "
                                   "primeiro (só uma vez). Baixar agora?"):
                self._download_data()
            return
        d = ImportDialog(self, vd)
        self.wait_window(d)
        if d.result:
            self._fill_tree()
            self.open_file(d.result)
            self.check_all()

    # ------------------------------------------------------------ jogo / workspace
    def _reload(self):
        if not self.target:
            return
        if not self.save_all():
            return
        t = self.target
        if t["kind"] == "workspace":
            dest = dp.links().get(os.path.basename(self.pack or ""))
            tt = next((x for x in self.targets if dest and os.path.normcase(x["path"]) ==
                       os.path.normcase(dest)), None)
            if not tt:
                messagebox.showinfo("Recarregar", "O workspace é só um rascunho. Use "
                                    "🔗 Testar num mundo… para ligar este pack a um mundo; "
                                    "aí o recarregar funciona.")
                return
            self._sync_linked()
            t = tt
        errs = sum(p["sev"] == "error" for p in self.all_problems)
        if errs and not messagebox.askyesno("Recarregar", f"Tem {errs} erro(s) no pack. "
                                            "Recarregar mesmo assim?"):
            return
        self.reload_btn.configure(state="disabled")

        def done(r):
            self.reload_btn.configure(state="normal")
            ok, msg = r
            self.app.status.configure(text=msg)
            if not ok:
                messagebox.showinfo("Recarregar", msg)
        self.app.bg(lambda: dp.reload_in_game(t, self.app.servers), done)

    def _link(self):
        if not self._need_pack():
            return
        worlds = [t for t in self.targets if t["kind"] != "workspace"]
        if not worlds:
            messagebox.showinfo("Testar", "Nenhum mundo encontrado. Crie um mundo no jogo "
                                "primeiro.")
            return
        d = PickDialog(self, "Testar num mundo", "O pack do workspace vai ser copiado para o "
                       "mundo escolhido, e toda vez que você salvar (aqui ou em outro "
                       "programa) ele é atualizado lá.",
                       [w["label"] for w in worlds], extra="Parar de sincronizar")
        self.wait_window(d)
        name = os.path.basename(self.pack)
        if d.result == "Parar de sincronizar":
            dp.unlink(name)
            self._link_state()
            return
        w = next((x for x in worlds if x["label"] == d.result), None)
        if not w:
            return
        if os.path.isdir(os.path.join(w["path"], name)) and not messagebox.askyesno(
                "Testar", f"O mundo já tem um pack '{name}'. Substituir pelo do workspace? "
                          "(o antigo vai para a lixeira)"):
            return
        if not self.save_all():
            return
        try:
            dp.sync(self.pack, w["path"])
        except Exception as e:
            messagebox.showerror("Testar", str(e))
            return
        dp.link(name, w["path"])
        self._link_state()
        self.app.status.configure(text=f"Pack sincronizado com {os.path.basename(w['world'])}")
        self._start_watcher()

    def _start_watcher(self):
        if not self._watcher:
            self._watcher = dp.Watcher(lambda n, d_, e: self.app.ui(self._synced, n, e))

    def _synced(self, name, err):
        self.app.status.configure(text=f"Erro ao sincronizar {name}: {err}" if err else
                                  f"{name} sincronizado com o mundo ✔")

    def _sync_linked(self):
        if not self.pack or self.target["kind"] != "workspace":
            return
        dest = dp.links().get(os.path.basename(self.pack))
        if dest:
            try:
                dp.sync(self.pack, dest, auto=True)
            except Exception as e:
                self.app.status.configure(text=f"Não consegui sincronizar: {e}")

    def _open_folder(self):
        p = self.pack or self.target and self.target["path"]
        if p:
            os.makedirs(p, exist_ok=True)
            T.open_path(p)

    def _vscode(self):
        p = self.pack or (self.target and self.target["path"])
        if not p:
            return
        code = shutil.which("code") or shutil.which("code.cmd")
        if not code and util.os_name() == "osx":
            cand = "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
            code = cand if os.path.isfile(cand) else None
        if not code and util.os_name() == "windows":
            cand = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                                "Microsoft VS Code", "Code.exe")
            code = cand if os.path.isfile(cand) else None
        if not code:
            if messagebox.askyesno("VS Code", "Não achei o VS Code. Abrir a pasta no "
                                   "Explorador? (você pode usar qualquer editor — o launcher "
                                   "percebe as mudanças sozinho)"):
                self._open_folder()
            return
        if self.pack:
            dp.write_vscode(self.pack)
        subprocess.Popen([code, p], creationflags=dp.NO_WINDOW)
        self.app.status.configure(text="Abrindo no VS Code (instale a extensão sugerida: "
                                       "Datapack Helper/Spyglass)")

    def _more(self):
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        m.add_command(label="Exportar pack em .zip…", command=self._export)
        m.add_command(label="Copiar pack para outro mundo…", command=self._copy_to)
        if self.target and self.target["kind"] != "workspace":
            m.add_command(label="Trazer pack para o workspace", command=self._to_workspace)
        m.add_separator()
        m.add_command(label="Atualizar formato do pack.mcmeta para esta versão",
                      command=self._fix_meta)
        m.add_command(label="Baixar de novo os dados da versão", command=self._redownload)
        m.add_separator()
        m.add_command(label="Excluir este pack (lixeira)", command=self._delete_pack)
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _export(self):
        if not self._need_pack() or not self.save_all():
            return
        f = filedialog.asksaveasfilename(defaultextension=".zip", initialfile=os.path.basename(
            self.pack) + ".zip", filetypes=[("Datapack", "*.zip")])
        if f:
            try:
                dp.export_zip(self.pack, f)
            except OSError as e:
                messagebox.showerror("Exportar", str(e))
                return
            self.app.status.configure(text=f"Exportado: {f}")

    def _copy_to(self):
        if not self._need_pack():
            return
        worlds = [t for t in self.targets if t["kind"] != "workspace" and t is not self.target]
        d = PickDialog(self, "Copiar para", "Copiar este pack para qual mundo?",
                       [w["label"] for w in worlds])
        self.wait_window(d)
        w = next((x for x in worlds if x["label"] == d.result), None)
        if w:
            dst = os.path.join(w["path"], os.path.basename(self.pack))
            if os.path.exists(dst) and not messagebox.askyesno(
                    "Copiar", "Esse mundo já tem um pack com esse nome. Substituir? (o antigo "
                              "vai para a lixeira)"):
                return
            if not self.save_all():
                return
            try:
                dp.sync(self.pack, w["path"])
            except Exception as e:
                messagebox.showerror("Copiar", str(e))
                return
            self.app.status.configure(text="Pack copiado ✔")

    def _to_workspace(self):
        if not self._need_pack() or not self.save_all():
            return
        dst = os.path.join(dp.WORKSPACE, os.path.basename(self.pack))
        if os.path.exists(dst):
            messagebox.showwarning("Workspace", "Já existe um pack com esse nome no workspace.")
            return
        try:
            dp.sync(self.pack, dp.WORKSPACE)
        except Exception as e:
            messagebox.showerror("Workspace", str(e))
            return
        self.app.status.configure(text="Copiado para o workspace de testes")

    def _fix_meta(self):
        if self._need_pack():
            self.fix({"fix": "mcmeta", "file": os.path.join(self.pack, "pack.mcmeta")})

    def _redownload(self):
        self._download_data(dp.prepare_again)

    def _delete_pack(self):
        if not self._need_pack():
            return
        if messagebox.askyesno("Excluir pack", f"Mandar o pack '{os.path.basename(self.pack)}' "
                               "inteiro para a lixeira do launcher?"):
            try:
                dp.to_trash(self.pack)
            except OSError as e:
                messagebox.showerror("Excluir pack", str(e))
                return
            self._close_all()
            self.pack = None
            self._refresh_packs()

    # ------------------------------------------------------------ mudanças por fora
    def _watch_tick(self):
        try:
            if self.winfo_ismapped() and self.winfo_x() >= 0 and self.pack and os.path.isdir(self.pack):
                s = _sig(self.pack)
                if s != self._sig:
                    self._fill_tree()
                    for path, ed in list(self.editors.items()):
                        if not os.path.exists(path):
                            continue
                        m = ed._disk_mtime()
                        if m and m != ed.mtime:
                            if not ed.dirty:
                                ed.reload_from_disk()
                            elif messagebox.askyesno(
                                    "Arquivo mudou", f"'{os.path.basename(path)}' foi mudado "
                                    "por outro programa. Carregar a versão do disco? (você "
                                    "perde o que não salvou aqui)"):
                                ed.reload_from_disk()
                            else:           # vai salvar por cima: guarda a versão de fora
                                dp.backup(path, again=True)
                                ed.mtime = m
                    self._sig = s
                    self.check_all()
        except Exception:
            pass
        self.after(1500, self._watch_tick)

    def stop(self):
        if self._watcher:
            self._watcher.stop.set()


# ====================================================================== janelas
class _Dlg(ctk.CTkToplevel):
    def __init__(self, page, title, size):
        super().__init__(page.app)
        self.page = page
        self.result = None
        self.title(title)
        self.geometry(size)
        self.configure(fg_color=T.BG)
        self.transient(page.app)
        self.after(120, lambda: (self.lift(), self.grab_set()))


class NewPackDialog(_Dlg):
    def __init__(self, page):
        super().__init__(page, "Novo datapack", "460x400")
        ctk.CTkLabel(self, text="Novo datapack", font=("Segoe UI", 20, "bold")).pack(
            pady=(16, 8))
        self.name = self._field("Nome do pack (pasta)", "Meu Pack")
        self.ns = self._field("Namespace (o 'meupack' de meupack:funcao)", "meupack")
        self.desc = self._field("Descrição", "")
        self.tpl = ctk.CTkCheckBox(self, text="Já criar load + tick (recomendado)")
        self.tpl.select()
        self.tpl.pack(anchor="w", padx=24, pady=8)
        ctk.CTkButton(self, text="Criar", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, command=self._ok).pack(pady=8)
        self.name.bind("<KeyRelease>", self._auto_ns)
        self._ns_touched = False
        self.ns.bind("<Key>", lambda e: setattr(self, "_ns_touched", True))

    def _field(self, label, default):
        ctk.CTkLabel(self, text=label, text_color=T.MUTED).pack(anchor="w", padx=24)
        e = ctk.CTkEntry(self, width=410)
        e.insert(0, default)
        e.pack(padx=24, pady=(0, 8))
        return e

    def _auto_ns(self, _e):
        if self._ns_touched:
            return
        import unicodedata
        n = unicodedata.normalize("NFKD", self.name.get().lower())
        n = re.sub(r"[^a-z0-9_]", "", "".join(c for c in n if not unicodedata.combining(c))
                   .replace(" ", "_")) or "meupack"
        self.ns.delete(0, "end")
        self.ns.insert(0, n)

    def _ok(self):
        self.result = (self.name.get(), self.ns.get(), self.desc.get(), bool(self.tpl.get()))
        self.destroy()


class TemplateDialog(_Dlg):
    def __init__(self, page):
        super().__init__(page, "Templates", "640x540")
        ctk.CTkLabel(self, text="✨ Templates", font=("Segoe UI", 20, "bold")).pack(pady=(14, 2))
        ctk.CTkLabel(self, text=f"Prontos para o Minecraft {page.target['mc']} (o formato muda "
                                "conforme a versão).", text_color=T.MUTED).pack()
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=6)
        ctk.CTkLabel(row, text="Namespace:").pack(side="left")
        nss = [n for n in dp.namespaces(page.pack) if n != "minecraft"] or ["meupack"]
        self.ns = ctk.CTkComboBox(row, values=nss, width=180)
        self.ns.set(nss[0])
        self.ns.pack(side="left", padx=8)
        self.opt = ctk.CTkEntry(row, width=230, placeholder_text="")
        ctk.CTkButton(self, text="Criar", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, command=self._ok).pack(side="bottom", pady=10)
        lst = ctk.CTkScrollableFrame(self, fg_color="transparent")
        lst.pack(fill="both", expand=True, padx=12, pady=4)
        self.sel = tk.StringVar(value="basico")
        for key, title, desc in dp.TEMPLATES:
            c = ctk.CTkFrame(lst, fg_color=T.CARD, corner_radius=10)
            c.pack(fill="x", pady=3, padx=4)
            ctk.CTkRadioButton(c, text=title, variable=self.sel, value=key,
                               font=("Segoe UI", 13, "bold"),
                               command=self._opt).pack(anchor="w", padx=10, pady=(8, 0))
            ctk.CTkLabel(c, text=desc, text_color=T.MUTED, wraplength=540, justify="left",
                         anchor="w").pack(fill="x", padx=36, pady=(0, 8))

    OPTS = {"receita": ("item", "Item que a receita faz", "minecraft:diamond"),
            "loot_bloco": ("block", "Qual bloco?", "stone"),
            "receita_vanilla": ("recipe", "Qual receita oficial?", "torch")}

    def _opt(self):
        o = self.OPTS.get(self.sel.get())
        if o:
            self.opt.delete(0, "end")
            self.opt.insert(0, o[2])
            self.opt.configure(placeholder_text=o[1])
            self.opt.pack(side="left", padx=8)
        else:
            self.opt.pack_forget()

    def _ok(self):
        key = self.sel.get()
        ns = self.ns.get().strip().lower()
        if not re.fullmatch(r"[a-z0-9_.\-]+", ns) or ns == "minecraft":
            messagebox.showwarning("Template", "Namespace inválido.", parent=self)
            return
        opts = {}
        o = self.OPTS.get(key)
        if o:
            opts[o[0]] = self.opt.get().strip().lower() or o[2]
            vd = dp.VersionData.get(self.page.target["mc"])
            if key in ("loot_bloco", "receita_vanilla") and vd and os.path.isfile(vd.jar):
                folder = ("loot_table/blocks" if key == "loot_bloco" else "recipe") if \
                    dp.singular(dp.info(self.page.target["mc"])["format"]) else (
                    "loot_tables/blocks" if key == "loot_bloco" else "recipes")
                ids = vd.vanilla_ids(folder)
                v = opts[o[0]].split(":")[-1]
                if v not in ids:
                    import difflib
                    m = difflib.get_close_matches(v, ids, 3, 0.5)
                    messagebox.showwarning("Template", f"Não existe '{v}' no Minecraft "
                                           f"oficial." + (f" Quis dizer: {', '.join(m)}?"
                                                          if m else ""), parent=self)
                    return
        self.result = (key, ns, opts)
        self.destroy()


class ImportDialog(_Dlg):
    """Navegar pelos arquivos oficiais do Minecraft e trazer para o pack."""

    def __init__(self, page, vd):
        super().__init__(page, "Importar do Minecraft oficial", "900x580")
        self.vd = vd
        files = [f for f in vd.vanilla_files() if f.startswith("data/minecraft/")]
        self.cats = {}
        for f in files:
            rest = f[len("data/minecraft/"):].split("/")
            cat = "/".join(rest[:2]) if rest[0] in ("tags", "worldgen") and len(rest) > 2 \
                else rest[0]
            self.cats.setdefault(cat, []).append(f)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=10)
        names = sorted(self.cats, key=lambda c: (-len(self.cats[c]) > -50, c))
        self.cat = ctk.CTkOptionMenu(top, values=[f"{c} ({len(self.cats[c])})" for c in names],
                                     width=280, command=lambda _v: self._fill(),
                                     dynamic_resizing=False)
        first = next((c for c in names if c in ("recipe", "recipes")), names[0])
        self.cat.set(f"{first} ({len(self.cats[first])})")
        self.cat.pack(side="left")
        self.q = ctk.CTkEntry(top, placeholder_text="🔎 procurar (ex.: diamond)", width=260)
        self.q.pack(side="left", padx=8)
        self.q.bind("<KeyRelease>", lambda e: self._fill())
        bot = ctk.CTkFrame(self, fg_color="transparent")
        bot.pack(side="bottom", fill="x", padx=14, pady=10)
        ctk.CTkButton(bot, text="✏ Modificar o oficial", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, command=lambda: self._go(False)).pack(side="left")
        ctk.CTkLabel(bot, text="mesmo nome (minecraft:…) → o jogo usa a sua versão",
                     text_color=T.MUTED, font=("Segoe UI", 11)).pack(side="left", padx=8)
        ctk.CTkButton(bot, text="📄 Usar como base para um novo", fg_color=T.CARD,
                      hover_color=T.CARD_H, command=lambda: self._go(True)).pack(side="right")
        mid = tk.PanedWindow(self, orient="horizontal", bg=T.BG, sashwidth=5, bd=0)
        mid.pack(fill="both", expand=True, padx=14)
        self.lb = tk.Listbox(mid, bg=T.PANEL, fg=T.CREAM, selectbackground=T.ACCENT,
                             font=("Consolas", 11), borderwidth=0, highlightthickness=0,
                             activestyle="none")
        self.lb.bind("<<ListboxSelect>>", lambda e: self._preview())
        mid.add(self.lb, width=int(380 * page.k))
        self.pv = tk.Text(mid, bg=ED_BG, fg=ED_FG, font=("Consolas", 10), borderwidth=0,
                          wrap="none")
        i18n.raw(self.pv)
        mid.add(self.pv)
        self._fill()

    def _fill(self):
        cat = self.cat.get().rsplit(" (", 1)[0]
        q = self.q.get().strip().lower()
        pre = f"data/minecraft/{cat}/"
        self.shown = [f for f in self.cats.get(cat, []) if q in f[len(pre):].lower()]
        self.lb.delete(0, "end")
        for f in self.shown[:3000]:
            self.lb.insert("end", f[len(pre):])
        self.pv.delete("1.0", "end")

    def _sel(self):
        s = self.lb.curselection()
        return self.shown[s[0]] if s else None

    def _preview(self):
        f = self._sel()
        self.pv.delete("1.0", "end")
        if not f:
            return
        if f.endswith(".nbt"):
            self.pv.insert("1.0", i18n.tr("(estrutura .nbt — arquivo binário)"))
            return
        self.pv.insert("1.0", self.vd.read_vanilla(f).decode("utf-8", "replace")[:60000])

    def _go(self, as_new):
        f = self._sel()
        if not f:
            return
        page = self.page
        ns = next((n for n in dp.namespaces(page.pack) if n != "minecraft"), None)
        new_name = None
        if as_new:
            if not ns:
                ns = simpledialog.askstring("Namespace", "Seu namespace:", parent=self) or ""
                if not re.fullmatch(r"[a-z0-9_.\-]+", ns):
                    return
            base = os.path.basename(f)
            stem, ext = os.path.splitext(base)
            n = simpledialog.askstring("Novo arquivo", f"Nome do novo (vai para {ns}:):",
                                       initialvalue=stem + "_custom", parent=self)
            if not n:
                return
            new_name = re.sub(r"[^a-z0-9_.\-]", "_", n.lower()) + ext
        try:
            self.result = dp.import_vanilla(page.pack, ns, self.vd, f, as_new, new_name)
        except FileExistsError:
            messagebox.showwarning("Importar", "Esse arquivo já existe no pack.", parent=self)
            return
        self.destroy()


class PickDialog(_Dlg):
    def __init__(self, page, title, text, options, extra=None):
        super().__init__(page, title, "560x420")
        ctk.CTkLabel(self, text=text, wraplength=500, justify="left").pack(padx=18, pady=12)
        lst = ctk.CTkScrollableFrame(self, fg_color="transparent")
        lst.pack(fill="both", expand=True, padx=12)
        for o in options:
            ctk.CTkButton(lst, text=o, anchor="w", fg_color=T.CARD, hover_color=T.CARD_H,
                          command=lambda o=o: self._ok(o)).pack(fill="x", pady=2)
        if extra:
            ctk.CTkButton(self, text=extra, fg_color="transparent", hover_color=T.CARD,
                          command=lambda: self._ok(extra)).pack(pady=8)

    def _ok(self, o):
        self.result = o
        self.destroy()
