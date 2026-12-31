"""Página Oficina de mods: criar um mod Fabric, editar, compilar, testar e instalar."""
import os
import re
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from core import i18n, instances, modproj as P

from . import theme as T
from .worlds import btn

JDK_URL = "https://adoptium.net/temurin/releases/?version=25"
WORDS = r"\b(" + "|".join(sorted(P.RESERVED)) + r")\b"
TAGS = (("word", WORDS, "#ff9a5c"), ("num", r"\b\d[\d_.]*[fFdDlL]?\b", "#8fd0ff"),
        ("ann", r"@\w+", "#e6c34a"), ("cls", r"\b[A-Z]\w*\b", "#9fe0b0"),
        ("str", r'"(?:\\.|[^"\\\n])*"', "#c9e08a"),
        ("com", r"//[^\n]*|/\*[\s\S]*?\*/", "#8a7a74"))


class ModdingPage(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app, self.cur, self.file, self.build, self._loaded = app, None, None, None, ""
        self.enc_crlf, self.errors, self._hl, self.list, self._mtime = False, {}, None, [], 0
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        ctk.CTkLabel(top, text="Oficina de mods", font=("Segoe UI", 22, "bold")).pack(side="left")
        self.menu = ctk.CTkOptionMenu(top, values=["—"], width=230, fg_color=T.CARD,
                                      button_color=T.CARD_H, command=self._chosen)
        self.menu.pack(side="left", padx=12)
        btn(top, "＋ Novo mod", self._new, 100, fg_color=T.ACCENT).pack(side="right")
        btn(top, "📂 Abrir projeto…", self._open_other, 120).pack(side="right", padx=6)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
        self.tools = [
            btn(row, "＋ Adicionar…", self._add, 110),
            btn(row, "🔨 Compilar", lambda: self._run(["build"]), 100, fg_color=T.ACCENT),
            btn(row, "▶ Testar no jogo", lambda: self._run(["runClient"]), 120),
            btn(row, "📥 Pôr na instância…", self._put, 140),
            btn(row, "📁", self._folder, 36)]
        for b in self.tools:
            b.pack(side="left", padx=(0, 6))
        self.stop_btn = btn(row, "⏹ Parar", self._stop, 80, fg_color=T.RED)
        self.info = ctk.CTkLabel(row, text="", text_color=T.MUTED)
        self.info.pack(side="right")
        k = ctk.ScalingTracker.get_widget_scaling(self)
        self.panes = tk.PanedWindow(self, orient="vertical", bg=T.BG, sashwidth=6, bd=0)
        self.panes.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 10))
        up = tk.PanedWindow(self.panes, orient="horizontal", bg=T.BG, sashwidth=6, bd=0)
        f = tk.Frame(up, bg=T.BG)
        self.tree = ttk.Treeview(f, style=T.tree_style(self), show="tree", selectmode="browse")
        self.tree.column("#0", width=round(220 * k))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._pick)
        ed = ctk.CTkFrame(up, fg_color=T.PANEL, corner_radius=6)
        self.title = ctk.CTkLabel(ed, text="", text_color=T.GOLD, font=("Segoe UI", 13, "bold"),
                                  anchor="w")
        self.title.pack(fill="x", padx=10, pady=(4, 0))
        self.text = ctk.CTkTextbox(ed, font=("Consolas", 13), wrap="none", fg_color="#0c0402",
                                   undo=True)
        self.text.pack(fill="both", expand=True, padx=6, pady=6)
        i18n.raw(self.text)
        for name, _rx, col in TAGS:
            self.text.tag_config(name, foreground=col)
        self.text.tag_config("err", background="#5a1414")
        self.text.bind("<Control-s>", lambda e: (self.save(), "break")[1])
        self.text.bind("<Tab>", lambda e: (self.text.insert("insert", "    "), "break")[1])
        self.text.bind("<Return>", self._enter)
        self.text.bind("<KeyRelease>", lambda e: self._color_later())
        up.add(f, minsize=140, width=round(230 * k))
        up.add(ed, minsize=260)
        self.out = ctk.CTkTextbox(self.panes, font=("Consolas", 12), fg_color="#0c0402", height=130,
                                  wrap="word")
        i18n.raw(self.out)
        self.out.tag_config("err", foreground="#ff8b80", underline=True)
        self.out.tag_config("hint", foreground=T.GOLD)
        self.out.tag_config("ok", foreground="#6fdc8c")
        self.out.tag_bind("err", "<Button-1>", self._goto)
        self.out.configure(state="disabled")
        self.panes.add(up, minsize=160, stretch="always")
        self.panes.add(self.out, minsize=70, height=round(130 * k), stretch="never")
        self._empty()

    # ------------------------------------------------------------ projetos
    def on_show(self):
        def done(ps):
            self.list = ps
            self.menu.configure(values=[self._label(p) for p in ps] or ["—"])
            if self.cur is None and ps:
                self.open(ps[0])
            elif not ps:
                self._empty()
        self.app.bg(P.projects, done)

    @staticmethod
    def _label(p):
        return f"{p['name']}  ({p['mc'] or '?'})"

    def _empty(self):
        self._say(i18n.tr(
            "Aqui você faz um mod de Minecraft sem montar nada na mão.\n"
            "1. ＋ Novo mod: escolha o nome e a versão.\n"
            "2. ＋ Adicionar: item, bloco, comando, algo a cada tick ou mixin, já funcionando.\n"
            "3. 🔨 Compilar: os erros aparecem aqui; clique num erro para ir até a linha.\n"
            "4. ▶ Testar no jogo ou 📥 Pôr na instância."), clear=True)
        if not P.find_jdk():
            self._say(i18n.tr("Falta o JDK 25 (o Java que compila). Clique em 🔨 Compilar para ver "
                              "onde baixar."), "hint")

    def _chosen(self, label):
        for p in self.list:
            if self._label(p) == label:
                self.open(p)
                return

    def open(self, p):
        if not self.save():
            return
        self.cur, self.file, self.errors = p, None, {}
        self.menu.set(self._label(p))
        self.text.delete("1.0", "end")
        self.title.configure(text="")
        self._fill()
        try:
            self.edit(P.main_class(p["path"])[0])
        except ValueError:
            pass

    def _fill(self):
        t = self.tree
        t.delete(*t.get_children())
        for rel, folder in P.files(self.cur["path"]):
            par, name = os.path.split(rel)
            t.insert(par, "end", iid=rel, text=("📁 " if folder else "") + name, open=folder and
                     (rel.count(os.sep) < 4 or "java" in rel))

    def _open_other(self):
        d = filedialog.askdirectory(title=i18n.tr("Pasta do projeto (onde está o build.gradle)"))
        if d:
            try:
                P.add_existing(os.path.normpath(d))
            except ValueError as e:
                messagebox.showerror("Oficina de mods", str(e))
                return
            self.open(P.info(os.path.normpath(d)))
            self.on_show()

    def _folder(self):
        if self.cur:
            T.open_path(self.cur["path"])

    def _new(self):
        _NewMod(self)

    def created(self, path):
        self.on_show()
        self.open(P.info(path))
        self._say(i18n.tr("Projeto criado. Na primeira vez, compilar baixa o Gradle e o Minecraft "
                          "(uns 500 MB) e demora alguns minutos; depois leva segundos."), "ok",
                  clear=True)

    def _add(self):
        if not self.cur:
            return
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        for k, (label, _t) in P.KINDS.items():
            m.add_command(label=i18n.tr(label), command=lambda k=k: self._add_kind(k))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _add_kind(self, kind):
        name = ctk.CTkInputDialog(title="Adicionar", text="Nome (ex.: Espada do Caos):").get_input()
        if not name or not self.save():
            return
        try:
            f = P.add(self.cur["path"], kind, name)
        except (ValueError, OSError) as e:
            messagebox.showerror("Oficina de mods", str(e))
            return
        self._fill()
        self.edit(f)
        if kind in ("item", "block"):
            self._say(i18n.tr("Pronto. O desenho provisório está em textures: troque o .png pelo "
                              "seu (16x16)."), "ok")

    # ------------------------------------------------------------ editor
    def _pick(self, _e):
        s = self.tree.selection()
        if s and self.cur:
            p = os.path.join(self.cur["path"], s[0])
            if os.path.isfile(p) and p != self.file:
                self.edit(p)

    def edit(self, path, line=None):
        if path != self.file:
            if not self.save():
                return
            if os.path.splitext(path)[1].lower() in (".png", ".ogg", ".jar", ".nbt"):
                T.open_path(path)
                return
            try:
                if os.path.getsize(path) > 2_000_000:
                    raise ValueError("Arquivo grande demais para este editor.")
                with open(path, "rb") as f:
                    raw = f.read().decode("utf-8")
            except (OSError, ValueError) as e:
                messagebox.showerror("Oficina de mods", str(e))
                return
            self.enc_crlf, self.file = "\r\n" in raw, path
            self._loaded = raw.replace("\r\n", "\n")
            self._mtime = T.file_mtime(path)
            self.text.delete("1.0", "end")
            self.text.insert("1.0", self._loaded)
            self.text.edit_reset()
            self.title.configure(text=os.path.basename(path))
            self._color()
            rel = os.path.relpath(path, self.cur["path"])
            if self.tree.exists(rel) and self.tree.selection() != (rel,):
                self.tree.selection_set(rel)
                self.tree.see(rel)
        if line:
            self.text.see(f"{line}.0")
            self.text.mark_set("insert", f"{line}.0")
            self.text.focus_set()

    def save(self):
        """Grava o arquivo aberto se mudou. False = não deu (o texto continua na tela)."""
        if not self.file:
            return True
        now = self.text.get("1.0", "end-1c")
        if now == self._loaded:
            return True
        try:
            if os.path.exists(self.file) and T.file_mtime(self.file) != self._mtime and \
                    not messagebox.askyesno("Oficina de mods", "Outro programa mudou este arquivo "
                                            "enquanto ele estava aberto aqui. Gravar por cima?"):
                return False
            tmp = self.file + ".tmp"
            with open(tmp, "wb") as f:
                f.write((now.replace("\n", "\r\n") if self.enc_crlf else now).encode("utf-8"))
            os.replace(tmp, self.file)
        except OSError as e:
            messagebox.showerror("Oficina de mods", f"Não consegui salvar:\n{e}")
            return False
        self._loaded, self._mtime = now, T.file_mtime(self.file)
        self.title.configure(text=os.path.basename(self.file) + "  ✔")
        return True

    def _enter(self, _e):
        line = self.text.get("insert linestart", "insert")
        pad = re.match(r"\s*", line)[0] + ("    " if line.rstrip().endswith("{") else "")
        self.text.insert("insert", "\n" + pad)
        self.text.see("insert")
        return "break"

    def _color_later(self):
        if self.file:
            changed = self.text.get("1.0", "end-1c") != self._loaded
            self.title.configure(text=os.path.basename(self.file) + ("  ●" if changed else ""))
        if self._hl:
            self.after_cancel(self._hl)
        self._hl = self.after(250, self._color)

    def _color(self):
        self._hl = None
        for name, _rx, _c in TAGS:
            self.text.tag_remove(name, "1.0", "end")
        self.text.tag_remove("err", "1.0", "end")
        code = self.text.get("1.0", "end-1c")
        if not self.file or not self.file.endswith((".java", ".json", ".gradle")) or \
                len(code) > 200_000:
            return
        starts = [0] + [m.end() for m in re.finditer("\n", code)]
        import bisect

        def at(i):
            n = bisect.bisect_right(starts, i) - 1
            return f"{n + 1}.{i - starts[n]}"
        taken = []                                       # comentário e texto não recebem mais cor
        for name, rx, _c in reversed(TAGS):
            for m in re.finditer(rx, code):
                k = bisect.bisect_right(taken, (m.start(), len(code))) - 1
                if k >= 0 and taken[k][1] > m.start():
                    continue
                self.text.tag_add(name, at(m.start()), at(m.end()))
                if name in ("com", "str"):
                    bisect.insort(taken, (m.start(), m.end()))
        for n in self.errors.get(os.path.normcase(self.file), ()):
            self.text.tag_add("err", f"{n}.0", f"{n + 1}.0")

    # ------------------------------------------------------------ compilar e testar
    def _say(self, line, tag=None, clear=False):
        o = self.out
        o.configure(state="normal")
        if clear:
            o.delete("1.0", "end")
        elif int(o.index("end").split(".")[0]) > 3000:
            o.delete("1.0", "500.0")
        o.insert("end", line + "\n", tag or ())
        o.configure(state="disabled")
        o.see("end")

    def _run(self, args):
        if not self.cur or self.build or not self.save():
            return
        if not P.find_jdk():
            if messagebox.askyesno("Oficina de mods", "Para compilar mods da 26.x é preciso o JDK 25 "
                                   "(grátis). Abrir a página oficial para baixar?\n\nNo instalador, "
                                   "deixe tudo como está e volte aqui depois."):
                webbrowser.open(JDK_URL)
            return
        self.errors, self._pending = {}, []
        self._say(i18n.tr("Trabalhando… na primeira vez demora alguns minutos."), "hint", clear=True)
        root = self.cur["path"]
        try:
            self.build = b = P.Build(root, args, self._pending.append,
                                     lambda code: self.app.ui(self._ended, b, code, args))
        except (ValueError, OSError) as e:
            self.build = None
            messagebox.showerror("Oficina de mods", str(e))
            return
        self.stop_btn.pack(side="left")
        self.info.configure(text="Compilando…" if args == ["build"] else "Jogo de teste ligado")
        self._drain()

    def _drain(self):
        lines, self._pending[:] = self._pending[:], []
        for ln in lines[-400:]:
            e = P.error_of(ln)
            if e:
                f, n, msg, hint = e
                known = self.errors.setdefault(os.path.normcase(os.path.normpath(f)), [])
                if n in known:                           # o Gradle repete cada erro no resumo
                    continue
                known.append(n)
                self._say(f"{f}:{n}: {msg}", "err")
                if hint:
                    self._say("      → " + i18n.tr(hint), "hint")
            elif ln.strip() and not ln.startswith("> Task"):
                self._say(ln)
        if self.build:
            self.after(150, self._drain)

    def _ended(self, b, code, args):
        if b is not self.build:
            return
        self.build = None
        self._drain()
        self.stop_btn.pack_forget()
        self.info.configure(text="")
        if b.stopped:
            self._say(i18n.tr("Parado."), "hint")
        elif code == 0:
            jar = P.built_jar(self.cur["path"])
            if args == ["build"] and jar:
                self._say(i18n.tr("✔ Mod pronto: ") + os.path.basename(jar), "ok")
        else:
            n = sum(map(len, self.errors.values()))
            self._say(i18n.tr(f"✖ {n} erros. Clique num erro para ir até a linha.") if n else
                      i18n.tr("✖ Não deu certo. O motivo está logo acima."), "err")
        self._color()

    def _goto(self, e):
        line = self.out.get(f"@{e.x},{e.y} linestart", f"@{e.x},{e.y} lineend")
        m = re.match(r"(.+?\.java):(\d+):", line)
        if m and os.path.isfile(m[1]):
            self.edit(os.path.normpath(m[1]), int(m[2]))

    def _stop(self):
        if self.build:
            self.app.bg(self.build.stop)

    def close(self):
        """O launcher vai fechar: grava o que está aberto. False = não deu para gravar."""
        if not self.save():
            return False
        if self.build:
            self.build.stop()
        return True

    def _put(self):
        if not self.cur:
            return
        if not P.built_jar(self.cur["path"]):
            messagebox.showinfo("Oficina de mods", "Compile o mod primeiro (🔨 Compilar).")
            return
        cfgs = [c for c in instances.list_instances() if c.get("loader") == "fabric"]
        mine = [c for c in cfgs if c.get("mc_version") == self.cur["mc"]] or cfgs
        if not mine:
            messagebox.showinfo("Oficina de mods", "Crie uma instância Fabric primeiro.")
            return
        m = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT)
        for c in mine:
            m.add_command(label=f"{c['name']}  ({c['mc_version']})", command=lambda c=c:
                          self._put_in(c))
        m.tk_popup(self.winfo_pointerx(), self.winfo_pointery())

    def _put_in(self, c):
        self.app.task(lambda: P.put_in(self.cur["path"], c["name"]), lambda _p: self._say(
            i18n.tr(f"✔ Mod instalado em '{c['name']}'."), "ok"), "Não foi possível instalar o mod")


class _NewMod(ctk.CTkToplevel):
    def __init__(self, page):
        super().__init__(page, fg_color=T.BG)
        self.page = page
        self.title("Novo mod")
        self.geometry("440x330")
        self.transient(page.winfo_toplevel())
        self.after(60, self.grab_set)
        self.name = self._field("Nome do mod", "Meu Mod")
        self.author = self._field("Autor (aparece no mod)", "")
        ctk.CTkLabel(self, text="Versão do Minecraft").pack(anchor="w", padx=20, pady=(8, 0))
        self.mc = ctk.CTkOptionMenu(self, values=list(P.KNOWN), fg_color=T.CARD,
                                    button_color=T.CARD_H, width=400)
        self.mc.pack(padx=20)
        self.go = btn(self, "Criar", self._create, 400, fg_color=T.ACCENT)
        self.go.pack(padx=20, pady=18)
        page.app.bg(P.versions, lambda vs: self.winfo_exists() and self.mc.configure(values=vs))
        self.name.focus_set()

    def _field(self, label, hint):
        ctk.CTkLabel(self, text=label).pack(anchor="w", padx=20, pady=(8, 0))
        e = ctk.CTkEntry(self, width=400, placeholder_text=hint)
        e.pack(padx=20)
        return e

    def _create(self):
        name, author, mc = self.name.get().strip(), self.author.get().strip(), self.mc.get()

        def done(path):
            if self.winfo_exists():
                self.destroy()
            self.page.created(path)
        self.page.app.task(lambda: P.create(name, author, mc), done,
                           "Não foi possível criar o projeto")
