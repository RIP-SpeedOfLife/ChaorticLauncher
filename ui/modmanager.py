"""Mods e Packs: gerenciador da instância (lista com liga/desliga, dependências inteligentes,
atualizações, perfis, achar o mod quebrado, trocar a versão) + loja do Modrinth em grade."""
import hashlib
import io
import os
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from core import instances, modmanager as mm, modrinth, util

from . import theme as T

ENV = {"client": ("🖥 Cliente", "#5aa7ff"), "server": ("🗄 Servidor", "#f0a040"),
       "both": ("🖥 Cliente e Servidor", "#6fd08c")}
STORE_TABS = {"Mods": "mod", "Resource Packs": "resourcepack", "Shaders": "shader",
              "Data Packs": "datapack"}
CATEGORIES = {"Todas": None, "Desempenho": "optimization", "Utilidade": "utility",
              "Jogabilidade": "game-mechanics", "Mundo": "worldgen", "Aventura": "adventure",
              "Decoração": "decoration", "Tecnologia": "technology", "Magia": "magic",
              "Armazenamento": "storage", "Mobs": "mobs", "Equipamento": "equipment",
              "Comida": "food", "Transporte": "transportation", "Social": "social",
              "Bibliotecas": "library", "Amaldiçoados": "cursed"}
SORTS = {"Relevância": "relevance", "Downloads": "downloads", "Seguidores": "follows",
         "Atualizados": "updated", "Novos": "newest"}
ICON_DIR = os.path.join(util.CACHE, "icons")
_icon_mem = {}


def _ctk_icon(data, size=32):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im = im.resize((size, size), Image.NEAREST if im.width <= 32 else Image.LANCZOS)
        return ctk.CTkImage(im, size=(size, size))
    except Exception:
        return None


def _url_icon_bytes(url):
    os.makedirs(ICON_DIR, exist_ok=True)
    p = os.path.join(ICON_DIR, hashlib.sha1(url.encode()).hexdigest() + ".img")
    if not os.path.isfile(p):
        util.download_file(url, p)
    with open(p, "rb") as f:
        return f.read()


def _fmt_num(n):
    n = int(n or 0)
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e3 else str(n)


class ModsPage(ctk.CTkFrame):
    VIEWS = (("mods", "🧩", "Mods"), ("loja", "🛒", "Loja"), ("upd", "⬆", "Atualizações"),
             ("prob", "⚠", "Problemas"), ("versao", "🔁", "Trocar versão"))

    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.mods, self.updates, self.ident_done = [], {}, False
        self.ident_failed, self._ident = False, 0
        self._seen = None         # como a pasta estava na última leitura
        self.undos = []           # o que dá para desfazer com Ctrl+Z
        self.bisect = None        # janela "Achar o mod quebrado" (uma por vez)
        self.grid_columnconfigure(1, weight=1)
        # ---- trilho da esquerda
        rail = ctk.CTkFrame(self, width=86, fg_color=T.PANEL, corner_radius=0)
        rail.grid(row=0, column=0, rowspan=3, sticky="nsw")
        rail.grid_propagate(False)
        self.rail_btns = {}
        for key, ico, label in self.VIEWS:
            b = ctk.CTkButton(rail, text=f"{ico}\n{label}", width=78, height=58,
                              corner_radius=10, fg_color="transparent", hover_color=T.CARD,
                              text_color=T.CREAM, font=("Segoe UI", 11),
                              command=lambda k=key: self.view(k))
            b.pack(pady=3, padx=4)
            self.rail_btns[key] = b
        # ---- topo
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=1, sticky="ew", padx=14, pady=(12, 4))
        top.grid_columnconfigure(1, weight=1)
        self.title_lbl = ctk.CTkLabel(top, text="Mods", font=("Segoe UI", 22, "bold"))
        self.title_lbl.grid(row=0, column=0, sticky="w")
        self.count_lbl = ctk.CTkLabel(top, text="", text_color=T.MUTED)
        self.count_lbl.grid(row=1, column=0, sticky="w")
        self.inst = ctk.CTkOptionMenu(top, values=["—"], width=260, fg_color=T.CARD,
                                      button_color=T.CARD_H, command=lambda _v: self.reload())
        self.inst.grid(row=0, column=2, rowspan=2, sticky="e")
        self.banner = ctk.CTkFrame(self, fg_color="#3a2a06", corner_radius=10)
        self.banner_lbl = ctk.CTkLabel(self.banner, text="", text_color=T.GOLD)
        self.banner_lbl.pack(side="left", padx=12, pady=6)
        self.banner_btn = ctk.CTkButton(self.banner, text="Reabrir quando eu fechar o jogo",
                                        fg_color=T.GOLD, text_color=T.GOLD_TXT,
                                        hover_color=T.GREEN_H, command=self._relaunch)
        self.banner_btn.pack(side="right", padx=8, pady=6)
        # ---- corpo
        self.body = ctk.CTkFrame(self, fg_color=T.BG, corner_radius=0)
        self.body.grid(row=2, column=1, sticky="nsew")
        self.grid_rowconfigure(2, weight=1)
        self.body.grid_columnconfigure(0, weight=1)
        self.body.grid_rowconfigure(0, weight=1)
        self.views = {"mods": ModsList(self.body, self), "loja": Store(self.body, self),
                      "upd": Updates(self.body, self), "prob": Problems(self.body, self),
                      "versao": VersionSwitch(self.body, self)}
        self.current = "mods"
        self.dirty = False

    # ------------------------------------------------------------ instância
    def on_show(self):
        cfgs = [c for c in instances.list_instances() if c.get("loader") != "horizon"]
        self._cfgs = {c["name"]: c for c in cfgs}
        names = list(self._cfgs) or ["Nenhuma instância"]
        self.inst.configure(values=names)
        if self.inst.get() not in self._cfgs:
            last = auth_last()
            self.inst.set(last if last in self._cfgs else names[0])
        if self._seen and self._seen == self._folder_sig() and self.ident_done and \
                not self.ident_failed and not mm.bisect_pending(self.mods_dir()):
            self._refresh_counts()       # nada mudou na pasta: a lista pronta continua valendo
            return
        self.reload()

    def _folder_sig(self):
        d = self.mods_dir()
        try:
            return d, self.mc(), self.loader(), sorted(
                (e.name, e.stat().st_mtime_ns, e.stat().st_size) for e in os.scandir(d))
        except (OSError, TypeError):
            return None

    def select_instance(self, name):
        self.on_show()
        if name in self._cfgs:
            self.inst.set(name)
            self.reload()

    def cfg(self):
        return self._cfgs.get(self.inst.get()) if hasattr(self, "_cfgs") else None

    def mods_dir(self):
        c = self.cfg()
        return instances.mods_dir(c["name"]) if c else None

    def loader(self):
        """Loader da instância, ou None se ela não usa mods (vanilla, OptiFine)."""
        lo = (self.cfg() or {}).get("loader")
        return lo if lo in ("fabric", "forge", "neoforge", "quilt") else None

    def mc(self):
        return (self.cfg() or {}).get("mc_version")

    def reload(self, keep_ident=False):
        d = self.mods_dir()
        if self.undos and os.path.dirname(self.undos[-1][0][0]) != d:
            self.undos = []                              # outra instância
        self._seen = self._folder_sig()
        old = {m["file"].replace(".disabled", ""): m for m in self.mods} if keep_ident else {}
        self.mods = mm.list_mods(d) if d else []
        for m in self.mods:
            o = old.get(m["file"].replace(".disabled", ""))
            if o:
                for k in ("sha1", "project", "slug", "title", "icon_url", "mr_version",
                          "client_side", "server_side"):
                    if k in o:
                        m[k] = o[k]
        if not keep_ident:
            self.ident_done, self.updates = False, {}
            self._identify()
        self._refresh_counts()
        self.view(self.current)
        if mm.bisect_pending(d):
            self.after(200, self._offer_restore, self.cfg()["name"], d)

    def _offer_restore(self, name, d):
        """Uma busca pelo mod quebrado parou no meio (launcher fechado): mods ainda desligados."""
        c = self.cfg()
        if not c or c["name"] != name or not mm.bisect_pending(d) or \
                name in self.app.running or (self.bisect and self.bisect.winfo_exists()):
            return
        if messagebox.askyesno("Achar o mod quebrado",
                               f"A busca pelo mod quebrado de '{name}' parou no meio e deixou "
                               "mods desligados.\n\nVoltar os mods como estavam antes dela?\n"
                               "(Não = deixar como estão agora)"):
            self._warn_locked(mm.bisect_restore(d))
        else:
            os.remove(os.path.join(d, mm.BISECT))
        self.reload()

    def _identify(self):
        c, mods = self.cfg(), list(self.mods)
        self._ident += 1
        self.ident_failed = False
        if not c or not mods:
            self.ident_done = True
            return
        n, mc, loader = self._ident, c["mc_version"], self.loader()

        def work():
            try:
                mm.identify(mods)
                return (mm.check_updates(mods, mc, loader) if loader else {}), False
            except Exception:             # sem internet
                util.log_error()
                return {}, True

        def done(r):
            if n != self._ident:          # outra instância, ou já procurou de novo
                return
            known = {self._key(m): m for m in mods}
            if set(known) != {self._key(m) for m in self.mods}:
                self._identify()          # instalou ou tirou um mod enquanto procurava
                return
            for m in self.mods:           # a lista pode ser outra: ligou ou desligou algum
                for k in ("sha1", "project", "slug", "title", "icon_url", "mr_version",
                          "client_side", "server_side"):
                    if k in known[self._key(m)]:
                        m[k] = known[self._key(m)][k]
            (self.updates, self.ident_failed), self.ident_done = r, True
            self._refresh_counts()
            v = self.views[self.current]
            if hasattr(v, "on_ident"):
                v.on_ident()
        self.app.bg(work, done)

    def _refresh_counts(self):
        on = sum(1 for m in self.mods if m["enabled"])
        probs = mm.problems(self.mods, self.mc())
        self.count_lbl.configure(text=f"{on} de {len(self.mods)} mods ligados")
        self.rail_btns["upd"].configure(text=f"⬆\nAtualizações" + (
            f" ({len(self.updates)})" if self.updates else ""))
        self.rail_btns["prob"].configure(text=f"⚠\nProblemas" + (f" ({len(probs)})" if probs
                                                                  else ""),
                                         text_color=T.RED if probs else T.CREAM)
        c = self.cfg()
        if c and c["name"] in self.app.running and self.dirty:
            self.banner_lbl.configure(text="⏳ O jogo está aberto: as mudanças nos mods valem "
                                           "quando ele abrir de novo.")
            self.banner_btn.configure(text="✔ Vai reabrir quando fechar" if c["name"] in
                                      self.app.relaunch else "Reabrir quando eu fechar o jogo")
            self.banner.grid(row=1, column=1, sticky="ew", padx=14, pady=(0, 4))
        else:
            self.banner.grid_forget()

    def changed(self):
        """Chamado depois de ligar/desligar/instalar algo."""
        self.dirty = True
        self.reload(keep_ident=True)

    def _relaunch(self):
        c = self.cfg()
        if c:
            self.app.relaunch.add(c["name"])
            self._refresh_counts()

    def view(self, key):
        self.current = key
        for k, b in self.rail_btns.items():
            b.configure(fg_color=T.CARD if k == key else "transparent")
        self.title_lbl.configure(text=dict((k, l) for k, _i, l in self.VIEWS)[key])
        v = self.views[key]
        T.only(self.views, key)
        v.on_show()

    # ------------------------------------------------------------ ações com dependências
    def _warn_locked(self, names):
        if names:
            names = "\n".join(names)
            messagebox.showwarning("Mods", f"Não consegui mudar (o jogo está usando?):\n{names}")

    def _change(self, mods, fn):
        """fn(mod) em cada um; avisa os que não deram (arquivo em uso) e atualiza a tela."""
        fail, back = [], []
        for m in mods:
            try:
                got = fn(m)
            except OSError:
                fail.append(m["name"])
                continue
            if os.path.isdir(got or ""):                 # desinstalado: guarda onde ele foi parar
                back.append((m["path"], os.path.join(got, m["file"])))
            elif got and got != m["file"]:
                back.append((m["path"], os.path.join(os.path.dirname(m["path"]), got)))
        if back:
            self.undos = self.undos[-29:] + [back]
        self.changed()
        self._warn_locked(fail)
        return len(mods) - len(fail)

    def toggle(self, mod, on):
        if on:
            need = mm.requirements(self.mods, mod)
            if need:
                names = ", ".join(m["name"] for m in need)
                if not messagebox.askyesno("Dependências", f"{mod['name']} precisa de: {names}."
                                                           "\nLigar junto?"):
                    self.view(self.current)       # o botão volta ao estado de verdade
                    return
            self._change(need + [mod], lambda m: mm.set_enabled(m, True))
            missing = [p for p in mm.problems(self.mods, self.mc())
                       if p["kind"] == "missing" and p["mod"]["file"].replace(".disabled", "") ==
                       mod["file"].replace(".disabled", "") and not p.get("off")]
            if missing and messagebox.askyesno(
                    "Dependências", f"{mod['name']} também precisa de: " +
                    ", ".join(p["dep"] for p in missing) + "\n(não instalados). Baixar agora?"):
                self.install_deps([p["dep"] for p in missing])
        else:
            deps = mm.dependents(self.mods, mod)
            if deps:
                names = ", ".join(m["name"] for m in deps[:12]) + ("…" if len(deps) > 12 else "")
                if not messagebox.askyesno(
                        "Outros mods precisam dele",
                        f"Estes mods precisam de {mod['name']}:\n{names}\n\nDesligar todos "
                        "juntos? (Não = cancelar)"):
                    self.view(self.current)
                    return
            self._change(self._cascade(deps) + [mod], lambda m: mm.set_enabled(m, False))

    # ------------------------------------------------------------ em lote
    @staticmethod
    def _key(m):
        return m["file"].replace(".disabled", "")

    def toggle_many(self, mods, on):
        """Liga/desliga vários de uma vez, com uma pergunta só sobre as dependências."""
        keys = {self._key(m) for m in mods}
        if on:
            extra, todo = [], list(mods)
            while todo:          # dependências desligadas, e as dependências delas
                m = todo.pop()
                for r in mm.requirements(self.mods, m):
                    if self._key(r) not in keys and r not in extra:
                        extra.append(r)
                        todo.append(r)
            if extra and not messagebox.askyesno(
                    "Dependências", "Para funcionar, também vou ligar:\n" +
                    "\n".join("• " + m["name"] for m in extra[:15]) +
                    ("\n…" if len(extra) > 15 else "") + "\n\nContinuar?"):
                return
            targets = [m for m in mods if not m["enabled"]] + extra
        else:
            deps = []
            for m in mods:
                for d in self._cascade(mm.dependents(self.mods, m)):
                    if self._key(d) not in keys and d not in deps:
                        deps.append(d)
            if deps and not messagebox.askyesno(
                    "Outros mods precisam deles", "Estes mods ligados precisam dos que você "
                    "escolheu e também vão ser desligados:\n" +
                    "\n".join("• " + m["name"] for m in deps[:15]) +
                    ("\n…" if len(deps) > 15 else "") + "\n\nContinuar?"):
                return
            targets = [m for m in mods if m["enabled"]] + deps
        done = self._change(targets, lambda m: mm.set_enabled(m, on))
        self.app.status.configure(text=f"{done} mod(s) {'ligados' if on else 'desligados'}")
        if on:
            missing = sorted({p["dep"] for p in mm.problems(self.mods, self.mc())
                              if p["kind"] == "missing" and not p.get("off") and
                              self._key(p["mod"]) in keys})
            if missing and messagebox.askyesno(
                    "Dependências", "Faltam estes mods (não instalados):\n" +
                    ", ".join(missing) + "\n\nBaixar agora?"):
                self.install_deps(missing)

    def undo(self):
        """Desfaz a última vez que mods foram ligados, desligados ou desinstalados."""
        if not self.undos:
            self.app.status.configure(text="Nada para desfazer.")
            return
        fail, n = [], 0
        for was, now in reversed(self.undos.pop()):
            try:
                if os.path.exists(was) or not os.path.exists(now):
                    raise OSError
                util.move_whole(now, was)
                n += 1
            except OSError:
                fail.append(os.path.basename(was))
        self.changed()
        self._warn_locked(fail)
        self.app.status.configure(text=f"Desfeito: {n} mod(s) como estavam antes.")

    def uninstall_many(self, mods):
        keys = {self._key(m) for m in mods}
        deps = []
        for m in mods:
            for d in self._cascade(mm.dependents(self.mods, m)):
                if self._key(d) not in keys and d not in deps:
                    deps.append(d)
        msg = (f"Desinstalar {len(mods)} mod(s)?\nOs arquivos vão para dados/lixeira (dá para "
               "voltar).")
        if deps:
            msg += "\n\n⚠ Estes precisam deles e serão desligados:\n" + \
                   "\n".join("• " + d["name"] for d in deps[:12])
        if not messagebox.askyesno("Desinstalar", msg):
            return
        self._remove(mods, deps)

    def _remove(self, mods, deps):
        off = [d for d in deps if d["enabled"]]
        self._change(off + mods, lambda m: mm.uninstall(m) if m in mods else
                     mm.set_enabled(m, False))

    def _cascade(self, first):
        out, todo = [], list(first)
        while todo:
            m = todo.pop()
            if m in out:
                continue
            out.append(m)
            todo += [x for x in mm.dependents(self.mods, m) if x not in out]
        return out

    def uninstall(self, mod):
        deps = mm.dependents(self.mods, mod)
        msg = f"Desinstalar {mod['name']}?\nO arquivo vai para dados/lixeira (dá para voltar)."
        if deps:
            msg += "\n\n⚠ Estes mods precisam dele e serão desligados:\n" + \
                   ", ".join(m["name"] for m in deps[:12])
        if not messagebox.askyesno("Desinstalar", msg):
            return
        self._remove([mod], self._cascade(deps))

    def update_mod(self, mod):
        v = self.updates.get(mod.get("sha1"))
        if not v:
            return

        def work():
            return mm.apply_update(mod, v, self.app.progress)

        def done(_n):
            self.updates.pop(mod.get("sha1"), None)
            self.reload()
        self.app.task(work, done, "Não foi possível atualizar")

    def install_project(self, slug, kind, world=None):
        c = self.cfg()
        if not c:
            return
        # tudo da instância de agora: dá para escolher outra enquanto baixa
        gd, d, loader = instances.game_dir(c["name"]), self.mods_dir(), self.loader()

        def work():
            if kind == "mod":
                files, missing = mm.install_with_deps(slug, c["mc_version"], loader, d,
                                                      self.app.progress)
                if missing:
                    self.app.ui(lambda: messagebox.showwarning(
                        "Dependências",
                        "Instalei o mod, mas não achei no Modrinth: " + ", ".join(missing) +
                        "\nProcure na Loja pelo nome ou baixe no site do mod."))
                return files
            if kind == "datapack":
                return [modrinth.install_resource(slug, c["mc_version"],
                                                  os.path.join(gd, "saves", world, "datapacks"),
                                                  self.app.progress, loader="datapack")]
            sub = "resourcepacks" if kind == "resourcepack" else "shaderpacks"
            return [modrinth.install_resource(slug, c["mc_version"], os.path.join(gd, sub),
                                              self.app.progress)]

        def done(files):
            self.app.status.configure(text="Instalado: " + ", ".join(files))
            if kind == "mod":
                self.dirty = True
                self.reload()
                self.views["loja"].refresh_buttons()
        self.app.task(work, done, "Não foi possível instalar")

    def install_deps(self, deps):
        c, folder, loader = self.cfg(), self.mods_dir(), self.loader()

        def work():
            got, fail = [], []
            for d in deps:
                try:
                    got += mm.install_missing(d, c["mc_version"], loader, folder,
                                              self.app.progress)
                except Exception:
                    util.log_error()
                    fail.append(d)
            return got, fail

        def done(r):
            got, fail = r
            if fail:
                messagebox.showwarning("Dependências", "Não achei no Modrinth: " +
                                       ", ".join(fail) + "\nProcure na Loja pelo nome.")
            self.dirty = True
            self.reload()
        self.app.task(work, done, "Não foi possível baixar")


def auth_last():
    from core import auth
    return auth.settings().get("last_pick")


# ====================================================================== lista
class ModsList(ctk.CTkFrame):
    ORDER = {"Nome": lambda m: 0, "Mais novos na pasta": lambda m: -m.get("mtime", 0),
             "Maiores": lambda m: -m.get("size", 0), "Ligados primeiro": lambda m: not m["enabled"]}

    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(2, 6))
        self.q = ctk.CTkEntry(bar, placeholder_text="🔎 Procurar nos mods…", width=240)
        self.q.pack(side="left")
        self.q.bind("<KeyRelease>", self._typed)
        self.q.bind("<Escape>", lambda e: (self.q.delete(0, "end"), self.render()))
        self.filter = ctk.CTkSegmentedButton(bar, values=["Todos", "Ligados", "Desligados"],
                                             command=lambda _v: self.render())
        self.filter.set("Todos")
        self.filter.pack(side="left", padx=8)
        self.libs = ctk.CTkCheckBox(bar, text="Bibliotecas", width=20,
                                    command=self.render)
        self.libs.select()
        self.libs.pack(side="left", padx=4)
        self.sort = ctk.CTkOptionMenu(bar, values=list(self.ORDER), width=150, fg_color=T.CARD,
                                      button_color=T.CARD_H, command=lambda _v: self.render())
        self.sort.pack(side="right")
        self.undo_btn = ctk.CTkButton(bar, text="↶ Desfazer", width=90, fg_color=T.CARD,
                                      hover_color=T.CARD_H, command=page.undo)
        # barra da seleção (aparece quando há mods marcados)
        self.selbar = ctk.CTkFrame(self, fg_color=T.CARD_H, corner_radius=10)
        self.sel_lbl = ctk.CTkLabel(self.selbar, text="", font=("Segoe UI", 13, "bold"),
                                    text_color=T.GOLD)
        self.sel_lbl.pack(side="left", padx=12, pady=6)
        ctk.CTkButton(self.selbar, text="✔ Ligar", width=90, fg_color=T.GOLD,
                      text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                      command=lambda: self._bulk(True)).pack(side="left", padx=4)
        ctk.CTkButton(self.selbar, text="⏻ Desligar", width=100, fg_color=T.PANEL,
                      hover_color=T.CARD, command=lambda: self._bulk(False)).pack(side="left",
                                                                                padx=4)
        ctk.CTkButton(self.selbar, text="🗑 Desinstalar", width=110, fg_color=T.PANEL,
                      hover_color=T.RED, command=self._bulk_uninstall).pack(side="left", padx=4)
        ctk.CTkButton(self.selbar, text="Limpar seleção", width=120, fg_color="transparent",
                      hover_color=T.CARD, command=self._clear_sel).pack(side="right", padx=8)
        bar2 = ctk.CTkFrame(self, fg_color="transparent")
        bar2.pack(fill="x", padx=14, pady=(0, 4))
        self.all_btn = ctk.CTkButton(bar2, text="☑ Selecionar visíveis", width=160,
                                     fg_color=T.CARD, hover_color=T.CARD_H,
                                     command=self._select_visible)
        self.all_btn.pack(side="left")
        ctk.CTkButton(bar2, text="🔍 Achar o mod quebrado", fg_color=T.CARD,
                      hover_color=T.CARD_H, command=self._bisect).pack(side="right")
        ctk.CTkButton(bar2, text="＋ .jar", width=70, fg_color=T.CARD, hover_color=T.CARD_H,
                      command=self._add_jar).pack(side="right", padx=6)
        ctk.CTkButton(bar2, text="📁", width=40, fg_color=T.CARD, hover_color=T.CARD_H,
                      command=lambda: self.page.mods_dir() and T.open_path(
                          self.page.mods_dir())).pack(side="right")
        self.profile = ctk.CTkOptionMenu(bar2, values=["Perfil…"], width=170, fg_color=T.CARD,
                                         button_color=T.CARD_H, command=self._profile)
        self.profile.pack(side="right", padx=6)
        ctk.CTkLabel(bar2, text="Marque os mods para ligar/desligar vários de uma vez  ·  "
                                "Ctrl+A tudo, Espaço liga/desliga, Del desinstala, Ctrl+Z desfaz",
                     text_color=T.MUTED, font=("Segoe UI", 11)).pack(side="left", padx=10)
        self.selbar_anchor = bar2
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._gen = 0
        self._order = []
        self._rows, self._row_set = {}, set()       # linhas já desenhadas, por arquivo
        self.sel = set()          # nomes dos arquivos (sem .disabled) marcados
        self.checks = {}
        self._last_click = None
        top = self.winfo_toplevel()
        for key, fn in (("<Control-a>", self._select_visible), ("<Control-z>", page.undo),
                        ("<Control-f>", self.q.focus_set), ("<Delete>", self._bulk_uninstall),
                        ("<space>", self._flip), ("<Escape>", self._clear_sel)):
            top.bind(key, lambda e, fn=fn: self._hotkey(e, fn), add="+")

    def _hotkey(self, e, fn):
        """Os atalhos só valem com a lista de mods na tela e ninguém digitando."""
        page = self.page
        if not T.is_front(page) or page.current != "mods" or \
                e.widget.winfo_toplevel() is not self.winfo_toplevel():
            return None
        if isinstance(e.widget, (tk.Entry, tk.Text)) and fn != self.q.focus_set:
            return None
        fn()
        return "break"

    def _typed(self, e):
        if e.keysym == "Escape":
            return
        q = self.q.get()
        if q != getattr(self, "_last_q", ""):            # setas e Ctrl não mudam a busca
            self._last_q = q
            self.render()

    def _flip(self):
        mods = self._selected()
        if mods:
            self.page.toggle_many(mods, not all(m["enabled"] for m in mods))

    def on_show(self):
        d = self.page.mods_dir()
        names = sorted(mm.profiles(d)) if d else []
        self.profile.configure(values=[f"📋 {n}" for n in names] + ["💾 Salvar perfil atual…",
                                                                    "🗑 Excluir um perfil…"])
        self.profile.set("Perfis")
        self.render()

    def on_ident(self):
        self.render()

    def _visible(self):
        q = self.q.get().strip().lower()
        f = self.filter.get()
        out = []
        for m in self.page.mods:
            if f == "Ligados" and not m["enabled"] or f == "Desligados" and m["enabled"]:
                continue
            if not self.libs.get() and self._is_lib(m):
                continue
            if q and q not in (m["name"] + " " + (m.get("id") or "") + " " + m["file"]).lower():
                continue
            out.append(m)
        return sorted(out, key=self.ORDER.get(self.sort.get(), self.ORDER["Nome"]))

    def _is_lib(self, m):
        return any(m is not x and x["enabled"] and m.get("id") in x.get("depends", {})
                   for x in self.page.mods) and m.get("env") != "client" and \
            ("api" in (m.get("id") or "") or "lib" in (m.get("id") or "") or
             "config" in (m.get("id") or ""))

    def render(self):
        self._gen += 1
        gen = self._gen
        mods = self._visible()
        if self.page.undos and not self.undo_btn.winfo_manager():
            self.undo_btn.pack(side="right", padx=6)
        elif not self.page.undos:
            self.undo_btn.pack_forget()
        order = [m["path"] for m in mods]
        same = bool(order) and order == self._order       # mesmas linhas: não tira do lugar
        self._order = order
        for w in self.list.winfo_children():
            if w not in self._row_set:
                w.destroy()
            elif not same:
                w.pack_forget()
        self._shown = mods
        self.checks = {}
        exists = {ModsPage._key(m) for m in self.page.mods}
        self.sel &= exists
        self._sel_changed()
        if not self.page.cfg():
            ctk.CTkLabel(self.list, text="Crie uma instância (Minecraft: Java → Instâncias).",
                         text_color=T.MUTED).pack(pady=30)
            return
        if not mods:
            ctk.CTkLabel(self.list, text="Nenhum mod aqui. Use a 🛒 Loja para instalar.",
                         text_color=T.MUTED).pack(pady=30)
            return
        req_of = {}
        for m in self.page.mods:
            if m["enabled"]:
                for d in m.get("depends", {}):
                    req_of.setdefault(d, []).append(m["name"])

        def chunk(i):
            if gen != self._gen or not self.winfo_exists():
                return
            end = time.perf_counter() + 0.025       # um pouco por vez: a janela não trava
            while i < len(mods) and time.perf_counter() < end:
                self._put_row(mods[i], req_of)
                i += 1
            if i < len(mods):
                self.after(5, lambda: chunk(i))
        alive = {m["path"] for m in self.page.mods}
        for path in [p for p in self._rows if p not in alive]:
            self._drop_row(path)
        chunk(0)

    def _drop_row(self, path):
        r = self._rows.pop(path)[1]
        self._row_set.discard(r)
        r.destroy()

    def _put_row(self, m, req_of):
        """Mostra a linha do mod; só desenha de novo se algo que aparece nela mudou."""
        look = (m["enabled"], m.get("title") or m["name"], m.get("version"), m.get("env"),
                bool(m.get("broken")), m.get("icon_url"), len(req_of.get(m.get("id") or "-", [])),
                m.get("sha1") in self.page.updates)
        old = self._rows.get(m["path"])
        if old and old[0] == look:
            _look, r, cb, sw, box = old
            box.clear()
            box.update(m)
            cb.select() if ModsPage._key(m) in self.sel else cb.deselect()
            sw.select() if m["enabled"] else sw.deselect()
            self.checks[ModsPage._key(m)] = cb
            if not r.winfo_manager():
                r.pack(fill="x", padx=4, pady=2)
            return
        after = None
        if old:                          # a linha nova entra no lugar da antiga
            if old[1].winfo_manager():
                after = (old[1],)
        box = dict(m)                    # o que os botões da linha usam, sempre atualizado
        r, cb, sw = self._row(box, req_of)
        r.pack(fill="x", padx=4, pady=2, **({"before": after[0]} if after else {}))
        if old:
            self._drop_row(m["path"])
        self._rows[m["path"]] = (look, r, cb, sw, box)
        self._row_set.add(r)

    def _row(self, m, req_of):
        # textos e botão são do tkinter puro: numa lista com 100 mods, os do customtkinter
        # (um canvas cada) deixavam a página e o redimensionamento lentos
        bg = T.CARD if m["enabled"] else T.PANEL
        k = ctk.ScalingTracker.get_widget_scaling(self)

        def label(parent, text, size, color, **kw):
            bold = ("bold",) if kw.pop("bold", False) else ()
            return tk.Label(parent, text=text, bg=bg, fg=color, bd=0, pady=0,
                            font=("Segoe UI", -round(size * k), *bold), **kw)
        r = ctk.CTkFrame(self.list, fg_color=bg, corner_radius=8, height=50)
        key = ModsPage._key(m)
        cb = ctk.CTkCheckBox(r, text="", width=24, checkbox_width=20, checkbox_height=20,
                             fg_color=T.GOLD, hover_color=T.GREEN_H)
        if key in self.sel:
            cb.select()
        cb.pack(side="left", padx=(10, 0))
        cb.configure(command=lambda: self._check(key, bool(cb.get())))
        self.checks[key] = cb
        icon = ctk.CTkLabel(r, text="🧩" if not m.get("broken") else "💥", width=36)
        icon.pack(side="left", padx=(6, 6), pady=6)
        self._load_icon(icon, m)
        # o lado direito entra antes: em janela estreita quem encolhe é o nome
        sw = ctk.CTkSwitch(r, text="", width=46, progress_color=T.GOLD,
                           command=lambda: self.page.toggle(m, bool(sw.get())))
        if m["enabled"]:
            sw.select()
        sw.pack(side="right", padx=(4, 10))
        more = label(r, "⋯", 16, T.CREAM, cursor="hand2", padx=round(8 * k))
        more.bind("<Enter>", lambda e: more.configure(bg=T.CARD_H))
        more.bind("<Leave>", lambda e: more.configure(bg=bg))
        more.bind("<Button-1>", lambda e: self._menu(m, r))
        more.pack(side="right", padx=2)
        if m.get("sha1") in self.page.updates:
            ctk.CTkButton(r, text="⬆ Atualizar", width=90, fg_color=T.ACCENT,
                          command=lambda: self.page.update_mod(m)).pack(side="right", padx=4)
        lab, col = ENV.get(m.get("env", "both"), ENV["both"])
        label(r, lab, 11, col).pack(side="right", padx=round(8 * k))
        txt = tk.Frame(r, bg=bg)
        txt.pack(side="left", fill="x", expand=True)
        label(txt, m.get("title") or m["name"], 13, T.CREAM if m["enabled"] else T.MUTED,
              anchor="w", bold=True).pack(anchor="w")
        sub = m.get("version") or m["file"]
        if m.get("size"):
            sub += f"   ·   {m['size'] / 1048576:.1f} MB"
        users = req_of.get(m.get("id") or "-", [])
        if users:
            sub += f"   ·   necessário para {len(users)} mod(s)"
        label(txt, sub, 11, T.MUTED, anchor="w").pack(anchor="w")
        for w in (r, txt, icon, *txt.winfo_children()):
            w.bind("<Button-3>", lambda e: self._menu(m, r, e))
            # clique no nome também marca/desmarca (Shift = vários seguidos)
            w.bind("<Button-1>", lambda e: self._click_row(key, e))
        return r, cb, sw

    # ------------------------------------------------------------ seleção
    def _check(self, key, on):
        (self.sel.add if on else self.sel.discard)(key)
        self._last_click = key
        self._sel_changed()

    def _click_row(self, key, e):
        if e.state & 0x0001:          # Shift
            self._shift(key)
            return
        on = key not in self.sel
        cb = self.checks.get(key)
        if cb:
            cb.select() if on else cb.deselect()
        self._check(key, on)

    def _shift(self, key):
        order = [ModsPage._key(m) for m in getattr(self, "_shown", [])]
        if self._last_click in order and key in order:
            a, b = sorted((order.index(self._last_click), order.index(key)))
            for k in order[a:b + 1]:
                self.sel.add(k)
                if k in self.checks:
                    self.checks[k].select()
        else:
            self.sel.add(key)
        self._last_click = key
        self.after(1, self._sync_checks)
        self._sel_changed()

    def _sync_checks(self):
        for k, cb in self.checks.items():
            if cb.winfo_exists():
                cb.select() if k in self.sel else cb.deselect()
        self._sel_changed()

    def _select_visible(self):
        keys = [ModsPage._key(m) for m in getattr(self, "_shown", [])]
        if keys and all(k in self.sel for k in keys):
            self.sel -= set(keys)
        else:
            self.sel |= set(keys)
        self._sync_checks()

    def _clear_sel(self):
        self.sel.clear()
        self._sync_checks()

    def _selected(self):
        return [m for m in self.page.mods if ModsPage._key(m) in self.sel]

    def _sel_changed(self):
        n = len(self.sel)
        shown = [ModsPage._key(m) for m in getattr(self, "_shown", [])]
        self.all_btn.configure(text="☐ Desmarcar visíveis" if shown and all(
            k in self.sel for k in shown) else "☑ Selecionar visíveis")
        if n:
            on = sum(1 for m in self._selected() if m["enabled"])
            self.sel_lbl.configure(text=f"{n} selecionado(s)  ·  {on} ligado(s), "
                                        f"{n - on} desligado(s)")
            self.selbar.pack(fill="x", padx=14, pady=(0, 4), after=self.selbar_anchor)
        else:
            self.selbar.pack_forget()

    def _bulk(self, on):
        mods = self._selected()
        if mods:
            self.page.toggle_many(mods, on)

    def _bulk_uninstall(self):
        mods = self._selected()
        if mods:
            self.page.uninstall_many(mods)
            self.sel.clear()
            self._sel_changed()

    def _load_icon(self, label, m):
        key = m["file"].replace(".disabled", "")
        if key in _icon_mem:
            if _icon_mem[key]:
                label.configure(image=_icon_mem[key], text="")
            return
        data = mm.icon_bytes(m)
        img = _ctk_icon(data) if data else None
        if img:
            _icon_mem[key] = img
            label.configure(image=img, text="")
        elif m.get("icon_url"):
            def work():
                return _url_icon_bytes(m["icon_url"])

            def done(b):
                im = _ctk_icon(b)
                _icon_mem[key] = im
                if im and label.winfo_exists():
                    label.configure(image=im, text="")
            self.page.app.bg(work, done)

    def _menu(self, m, row, e=None):
        menu = tk.Menu(self, tearoff=0, bg=T.CARD, fg=T.CREAM, activebackground=T.ACCENT,
                       activeforeground="#ffffff", bd=0)
        menu.add_command(label="Desligar" if m["enabled"] else "Ligar",
                         command=lambda: self.page.toggle(m, not m["enabled"]))
        menu.add_command(label="Detalhes", command=lambda: self._details(m))
        menu.add_command(label="Configurações do mod", command=lambda: self._config(m))
        if m.get("sha1") in self.page.updates:
            menu.add_command(label="Atualizar", command=lambda: self.page.update_mod(m))
        if m.get("slug"):
            menu.add_command(label="Abrir no Modrinth", command=lambda: __import__(
                "webbrowser").open(f"https://modrinth.com/mod/{m['slug']}"))
        menu.add_command(label="Quem precisa dele?", command=lambda: self._who(m))
        menu.add_separator()
        menu.add_command(label="Desinstalar", command=lambda: self.page.uninstall(m))
        x = e.x_root if e else row.winfo_rootx() + row.winfo_width() - 160
        y = e.y_root if e else row.winfo_rooty() + row.winfo_height()
        menu.tk_popup(x, y)

    def _details(self, m):
        deps = [d for d in m.get("depends", {}) if d not in mm.BUILTIN]
        messagebox.showinfo(m.get("title") or m["name"],
                            f"ID: {m.get('id')}\nVersão: {m.get('version')}\nArquivo: {m['file']}\n"
                            f"Loader: {m.get('loader')}\nLado: {ENV[m.get('env', 'both')][0]}\n"
                            f"Precisa de: {', '.join(deps) or 'nada'}\n\n"
                            f"{(m.get('description') or '')[:400]}")

    def _who(self, m):
        deps = mm.dependents(self.page.mods, m)
        messagebox.showinfo("Quem precisa", f"{m['name']} é usado por:\n" +
                            ("\n".join("• " + d["name"] for d in deps) or "ninguém (pode desligar "
                                                                         "sem quebrar outros)"))

    def _config(self, m):
        c = self.page.cfg()
        cfgdir = os.path.join(instances.game_dir(c["name"]), "config")
        mid = (m.get("id") or "").lower()
        hits = []
        if os.path.isdir(cfgdir) and mid:
            for f in os.listdir(cfgdir):
                if f.lower().startswith(mid) or mid.replace("-", "") in f.lower().replace("-", ""):
                    hits.append(os.path.join(cfgdir, f))
        if not hits:
            messagebox.showinfo("Configurações", "Esse mod ainda não criou arquivo de "
                                                 "configuração (abra o jogo uma vez) ou configura "
                                                 "só dentro do jogo (Mod Menu).")
            return
        p = hits[0]
        if os.path.isfile(p):
            from .servers import TextEditor
            TextEditor(self.page.app, p)
        else:
            T.open_path(p)

    def _add_jar(self):
        c = self.page.cfg()
        if not c:
            return
        files = filedialog.askopenfilenames(filetypes=[("Mods", "*.jar")])
        if files:
            try:
                instances.add_mod_files(c["name"], files)
            except OSError as e:
                messagebox.showwarning("Mods", "Não consegui mudar (o jogo está usando?):\n"
                                               f"{e}")
            self.page.dirty = True
            self.page.reload()

    def _profile(self, v):
        d = self.page.mods_dir()
        if not d:
            return
        if v.startswith("💾"):
            dlg = ctk.CTkInputDialog(text="Nome do perfil (ex.: PvP, Técnico, Leve):",
                                     title="Salvar perfil")
            name = (dlg.get_input() or "").strip()
            if name:
                mm.save_profile(d, name, self.page.mods)
                self.page.app.status.configure(text=f"Perfil '{name}' salvo")
        elif v.startswith("🗑"):
            dlg = ctk.CTkInputDialog(text="Nome do perfil para excluir:", title="Excluir perfil")
            name = (dlg.get_input() or "").strip()
            if name:
                mm.delete_profile(d, name)
        elif v.startswith("📋"):
            name = v[2:].strip()
            if messagebox.askyesno("Perfil", f"Ligar só os mods do perfil '{name}'?"):
                fail = mm.load_profile(d, name, self.page.mods)
                self.page.changed()
                self.page._warn_locked(fail)
        self.on_show()

    def _bisect(self):
        c = self.page.cfg()
        if not c or sum(1 for m in self.page.mods if m["enabled"]) < 2:
            messagebox.showinfo("Achar o mod quebrado", "Precisa de pelo menos 2 mods ligados.")
            return
        if c["name"] in self.page.app.running:
            messagebox.showinfo("Achar o mod quebrado", "Feche o jogo primeiro.")
            return
        w = self.page.bisect
        if w and w.winfo_exists():
            w.lift()
            return
        try:
            self.page.bisect = BisectWindow(self.page)
        except OSError as e:
            messagebox.showwarning("Mods", f"Não consegui mudar (o jogo está usando?):\n{e}")


class BisectWindow(ctk.CTkToplevel):
    def __init__(self, page):
        super().__init__(page.app, fg_color=T.BG)
        self.page, self.app = page, page.app
        self.cfg = page.cfg()
        self.title("Achar o mod quebrado")
        self.geometry("560x340")
        self.transient(self.app)
        self.finished = False
        self.b = mm.Bisect(page.mods_dir())
        ctk.CTkLabel(self, text="🔍 Achar o mod quebrado", font=("Segoe UI", 20, "bold"),
                     text_color=T.GOLD).pack(pady=(18, 4))
        self.info = ctk.CTkLabel(self, text="", wraplength=500, justify="left")
        self.info.pack(padx=20, pady=8)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=8)
        self.play = ctk.CTkButton(row, text="▶ Abrir o jogo", fg_color=T.GOLD,
                                  text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                                  command=lambda: self.app.play(self.cfg))
        self.play.pack(side="left", padx=4)
        self.ok = ctk.CTkButton(row, text="✔ Funcionou", fg_color="#2f7d46",
                                command=lambda: self._answer(False))
        self.ok.pack(side="left", padx=4)
        self.bad = ctk.CTkButton(row, text="✖ Deu problema", fg_color=T.RED,
                                 command=lambda: self._answer(True))
        self.bad.pack(side="left", padx=4)
        ctk.CTkButton(self, text="Cancelar e voltar os mods como estavam", fg_color=T.CARD,
                      hover_color=T.CARD_H, command=self._cancel).pack(pady=(10, 0))
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self._next()

    def _next(self):
        try:
            t = self.b.next()
        except OSError as e:
            messagebox.showwarning("Mods", f"Não consegui mudar (o jogo está usando?):\n{e}",
                                   parent=self)
            self._cancel()
            return
        self.page.changed()
        if t is None:
            self._found()
            return
        left = len(self.b.suspects)
        self.info.configure(text=f"Teste {self.b.step}: deixei ligada metade dos {left} mods "
                                 f"suspeitos (e o que eles precisam).\n\n1. Abra o jogo e faça o "
                                 "que dava problema.\n2. Feche o jogo e diga se funcionou.")

    def _answer(self, broke):
        if self.cfg["name"] in self.app.running:
            messagebox.showinfo("Achar o mod quebrado", "Feche o jogo antes de responder.",
                                parent=self)
            return
        self.b.answer(broke)
        self._next()

    def _found(self):
        found = self.b.suspects
        if not found:
            text = ("Nenhum mod sozinho causa o problema: ele não apareceu em nenhum teste.\n\n"
                    "Vou voltar todos os mods como estavam.")
        elif len(found) == 1:
            text = (f"Achei! O problema vem de:\n\n   {found[0]}\n\nVou voltar os outros "
                    "mods como estavam e deixar esse desligado.")
        else:
            names = "\n   ".join(found)
            text = (f"O problema está num destes, que só funcionam juntos:\n\n   {names}\n\nVou "
                    "voltar todos os mods como estavam.")
        self.info.configure(text=text)
        self.finished = True
        fail = self.b.restore()
        for m in mm.list_mods(self.b.dir):
            if [m["file"].replace(".disabled", "")] == found:
                try:
                    mm.set_enabled(m, False)
                except OSError:
                    fail.append(m["name"])
        self.page.changed()
        self.page._warn_locked(fail)
        for w in (self.play, self.ok, self.bad):
            w.configure(state="disabled")

    def _cancel(self):
        if not self.finished:
            self.finished = True
            self.page._warn_locked(self.b.restore())
            self.page.changed()
        self.destroy()

    def destroy(self):
        # launcher fechando no meio da busca (se o jogo estiver usando os arquivos, a volta é
        # oferecida na próxima vez)
        if not self.finished and hasattr(self, "b"):
            self.finished = True
            self.b.restore()
        super().destroy()


# ====================================================================== loja
class Store(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=(2, 4))
        self.q = ctk.CTkEntry(bar, placeholder_text="🔎 Procurar no Modrinth…", width=260)
        self.q.pack(side="left")
        self.q.bind("<Return>", lambda e: self.search())
        self.tab = ctk.CTkSegmentedButton(bar, values=list(STORE_TABS),
                                          command=lambda _v: self.search())
        self.tab.set("Mods")
        self.tab.pack(side="left", padx=8)
        self.hide = ctk.CTkCheckBox(bar, text="Esconder instalados", command=self.search)
        self.hide.pack(side="right")
        bar2 = ctk.CTkFrame(self, fg_color="transparent")
        bar2.pack(fill="x", padx=14, pady=(0, 6))
        self.cat = ctk.CTkOptionMenu(bar2, values=list(CATEGORIES), width=150, fg_color=T.CARD,
                                     button_color=T.CARD_H, command=lambda _v: self.search())
        self.cat.pack(side="left")
        self.sort = ctk.CTkOptionMenu(bar2, values=list(SORTS), width=140, fg_color=T.CARD,
                                      button_color=T.CARD_H, command=lambda _v: self.search())
        self.sort.set("Downloads")
        self.sort.pack(side="left", padx=6)
        self.info = ctk.CTkLabel(bar2, text="", text_color=T.MUTED)
        self.info.pack(side="left", padx=8)
        self.more = ctk.CTkButton(bar2, text="Mais resultados", width=130, fg_color=T.CARD,
                                  hover_color=T.CARD_H, command=lambda: self.search(more=True))
        self.more.pack(side="right")
        self.grid_area = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.grid_area.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        for i in range(3):
            self.grid_area.grid_columnconfigure(i, weight=1, uniform="c")
        self.hits, self.cards, self.loaded_for = [], {}, None
        self.req = self.offset = 0        # nº do último pedido; resultados já pedidos

    def on_show(self):
        key = (self.page.inst.get(), self.tab.get())
        if self.loaded_for != key:
            self.search()
        else:
            self.refresh_buttons()

    def _installed(self):
        """project_id -> mod instalado."""
        out = {}
        for m in self.page.mods:
            if m.get("project"):
                out[m["project"]] = m
        idx = modrinth.installed_index(self.page.mods_dir())[0] if self.page.mods_dir() else {}
        for pid, info in idx.items():
            if pid not in out:
                m = next((x for x in self.page.mods if x["file"].replace(".disabled", "") ==
                          info.get("file")), None)
                if m:
                    out[pid] = m
        return out

    def search(self, more=False):
        c = self.page.cfg()
        if not c:
            return
        kind = STORE_TABS[self.tab.get()]
        self.loaded_for = (self.page.inst.get(), self.tab.get())
        self.req += 1
        req, offset = self.req, self.offset if more else 0
        q, cat, idx = self.q.get().strip(), CATEGORIES[self.cat.get()], SORTS[self.sort.get()]
        loader = self.page.loader() if kind == "mod" else None
        if kind == "mod" and not loader:
            self._clear()
            self.info.configure(text="Esta instância não usa mods: ela não tem Fabric, Quilt, "
                                     "Forge nem NeoForge.")
            return
        self.info.configure(text="Carregando…")

        def work():
            return modrinth.search(q, c["mc_version"], loader, kind, 30, idx, cat, offset)

        def done(hits):
            if req != self.req:           # já começou outra busca
                return
            if not more:
                self._clear()
            self.offset = offset + len(hits)
            inst = self._installed() if self.hide.get() else {}
            hits = [h for h in hits if h["project_id"] not in inst and
                    h["project_id"] not in self.cards]
            start = len(self.hits)
            self.hits += hits
            for i, h in enumerate(hits):
                self._card(h, start + i, kind)
            self.info.configure(text=f"{len(self.hits)} resultados para {c['mc_version']}"
                                     + (f" ({loader})" if loader else ""))

        def failed(_e):
            if req == self.req:
                self.loaded_for = None
                self.info.configure(text="Sem conexão com o Modrinth. Tente de novo.")
        self.page.app.bg(work, done, failed)

    def _clear(self):
        self.hits, self.cards, self.offset = [], {}, 0
        for w in self.grid_area.winfo_children():
            w.destroy()

    def _card(self, h, i, kind):
        card = ctk.CTkFrame(self.grid_area, fg_color=T.CARD, corner_radius=10, height=150)
        card.grid(row=i // 3, column=i % 3, sticky="nsew", padx=4, pady=4)
        card.grid_propagate(False)
        card.grid_columnconfigure(1, weight=1)
        icon = ctk.CTkLabel(card, text="📦", width=48, height=48)
        icon.grid(row=0, column=0, rowspan=2, padx=10, pady=(10, 0), sticky="n")
        if h.get("icon_url"):
            def work(u=h["icon_url"]):
                return _url_icon_bytes(u)

            def done(b, icon=icon):
                im = _ctk_icon(b, 48)
                if im and icon.winfo_exists():
                    icon.configure(image=im, text="")
                    icon._img = im
            self.page.app.bg(work, done)
        ctk.CTkLabel(card, text=h["title"], font=("Segoe UI", 13, "bold"), anchor="w").grid(
            row=0, column=1, sticky="w", pady=(8, 0))
        ctk.CTkLabel(card, text=f"{h.get('author', '')}   ⬇ {_fmt_num(h.get('downloads'))}",
                     text_color=T.MUTED, font=("Segoe UI", 11), anchor="w").grid(
            row=1, column=1, sticky="nw")
        desc = (h.get("description") or "")
        ctk.CTkLabel(card, text=desc[:85] + ("…" if len(desc) > 85 else ""), wraplength=250,
                     justify="left", anchor="w", text_color=T.CREAM,
                     font=("Segoe UI", 11)).grid(row=2, column=0, columnspan=2, sticky="w",
                                                 padx=10)
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.grid(row=3, column=0, columnspan=2, sticky="e", padx=8, pady=(2, 8))
        self.cards[h["project_id"]] = (btns, h, kind)
        self._buttons(h["project_id"])

    def refresh_buttons(self):
        for pid in list(self.cards):
            self._buttons(pid)

    def _buttons(self, pid):
        btns, h, kind = self.cards[pid]
        if not btns.winfo_exists():
            return
        for w in btns.winfo_children():
            w.destroy()
        m = self._installed().get(pid) if kind == "mod" else None
        if m:
            if m.get("sha1") in self.page.updates:
                ctk.CTkButton(btns, text="⬆ Atualizar", width=86, height=28, fg_color=T.ACCENT,
                              command=lambda: self.page.update_mod(m)).pack(side="left", padx=2)
            ctk.CTkButton(btns, text="Desligar" if m["enabled"] else "Ligar", width=76,
                          height=28, fg_color=T.PANEL if m["enabled"] else T.GOLD,
                          text_color=T.CREAM if m["enabled"] else T.GOLD_TXT,
                          command=lambda: (self.page.toggle(m, not m["enabled"]),
                                           self.refresh_buttons())).pack(side="left", padx=2)
            ctk.CTkButton(btns, text="🗑", width=34, height=28, fg_color=T.PANEL,
                          hover_color=T.RED, command=lambda: (self.page.uninstall(m),
                                                              self.refresh_buttons())).pack(
                side="left", padx=2)
        else:
            ctk.CTkButton(btns, text="⬇ Instalar", width=96, height=28, fg_color=T.GOLD,
                          text_color=T.GOLD_TXT, hover_color=T.GREEN_H,
                          command=lambda: self._install(h, kind)).pack(side="left")

    def _install(self, h, kind):
        world = None
        if kind == "datapack":
            c = self.page.cfg()
            saves = os.path.join(instances.game_dir(c["name"]), "saves")
            worlds = sorted(os.listdir(saves)) if os.path.isdir(saves) else []
            if not worlds:
                messagebox.showinfo("Data pack", "Data packs vão dentro de um mundo. Crie um "
                                                 "mundo no jogo primeiro.")
                return
            dlg = WorldPick(self.page.app, worlds)
            self.wait_window(dlg)
            world = dlg.choice
            if not world:
                return
        self.page.install_project(h["slug"], kind, world)


class WorldPick(ctk.CTkToplevel):
    def __init__(self, master, worlds):
        super().__init__(master, fg_color=T.BG)
        self.title("Em qual mundo?")
        self.geometry("360x200")
        self.choice = None
        ctk.CTkLabel(self, text="Instalar o data pack no mundo:").pack(pady=(18, 6))
        self.opt = ctk.CTkOptionMenu(self, values=worlds, width=280)
        self.opt.pack()
        ctk.CTkButton(self, text="Instalar", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      command=self._ok).pack(pady=16)
        self.grab_set()

    def _ok(self):
        self.choice = self.opt.get()
        self.destroy()


# ====================================================================== atualizações
class Updates(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=4)
        self.lbl = ctk.CTkLabel(bar, text="", text_color=T.MUTED)
        self.lbl.pack(side="left")
        ctk.CTkButton(bar, text="⬆ Atualizar todos", fg_color=T.GOLD, text_color=T.GOLD_TXT,
                      hover_color=T.GREEN_H, command=self._all).pack(side="right")
        ctk.CTkButton(bar, text="⟳ Procurar de novo", fg_color=T.CARD, hover_color=T.CARD_H,
                      command=lambda: self.page.reload()).pack(side="right", padx=6)
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=8, pady=8)

    def on_ident(self):
        self.on_show()

    def on_show(self):
        for w in self.list.winfo_children():
            w.destroy()
        if not self.page.ident_done:
            self.lbl.configure(text="Procurando atualizações no Modrinth…")
            return
        if self.page.ident_failed:
            self.lbl.configure(text="Sem conexão com o Modrinth. Tente de novo.")
            return
        ups = [(m, self.page.updates[m["sha1"]]) for m in self.page.mods
               if m.get("sha1") in self.page.updates]
        self.lbl.configure(text=f"{len(ups)} mod(s) com atualização para "
                                f"{self.page.mc()}" if ups else "Tudo atualizado ✔")
        for m, v in ups:
            r = ctk.CTkFrame(self.list, fg_color=T.CARD, corner_radius=8)
            r.pack(fill="x", padx=4, pady=2)
            ctk.CTkLabel(r, text=m.get("title") or m["name"], font=("Segoe UI", 13, "bold")).pack(
                side="left", padx=12, pady=8)
            ctk.CTkLabel(r, text=f"{m.get('version')}  →  {v['version_number']}",
                         text_color=T.MUTED).pack(side="left", padx=8)
            ctk.CTkButton(r, text="Atualizar", width=90, fg_color=T.ACCENT,
                          command=lambda m=m: self.page.update_mod(m)).pack(side="right", padx=8)

    def _all(self):
        ups = [(m, self.page.updates[m["sha1"]]) for m in self.page.mods
               if m.get("sha1") in self.page.updates]
        if not ups:
            return

        def work():
            fail = []
            for m, v in ups:
                try:
                    mm.apply_update(m, v, self.page.app.progress)
                except Exception:
                    util.log_error()
                    fail.append(m.get("title") or m["name"])
            return fail

        def done(fail):
            self.page.dirty = True
            self.page.reload()
            if fail:
                names = "\n".join(fail)
                messagebox.showwarning("Atualização interrompida",
                                       f"Não consegui atualizar:\n{names}")
        self.page.app.task(work, done, "Atualização interrompida")


# ====================================================================== problemas
class Problems(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=8, pady=8)

    def on_show(self):
        for w in self.list.winfo_children():
            w.destroy()
        probs = mm.problems(self.page.mods, self.page.mc())
        if not probs:
            ctk.CTkLabel(self.list, text="✔ Nenhum problema de dependência encontrado.",
                         text_color="#6fd08c", font=("Segoe UI", 15)).pack(pady=30)
            return
        for p in probs:
            r = ctk.CTkFrame(self.list, fg_color=T.CARD, corner_radius=8)
            r.pack(fill="x", padx=4, pady=3)
            ctk.CTkLabel(r, text="⚠  " + p["text"], wraplength=640, justify="left",
                         anchor="w").pack(side="left", padx=12, pady=8)
            fix = self._fix(p)
            if fix:
                ctk.CTkButton(r, text=fix[0], width=120, fg_color=T.ACCENT,
                              command=fix[1]).pack(side="right", padx=8)

    def _fix(self, p):
        pg = self.page
        if p["kind"] == "missing" and p.get("off"):
            return "Ligar " + p["off"]["name"][:14], lambda: pg.toggle(p["off"], True)
        if p["kind"] == "missing":
            return "Baixar", lambda: pg.install_deps([p["dep"]])
        if p["kind"] == "old" and p["dep_mod"].get("sha1") in pg.updates:
            return "Atualizar", lambda: pg.update_mod(p["dep_mod"])
        if p["kind"] in ("mc", "breaks", "dup", "broken"):
            return "Desligar", lambda: pg.toggle(p["mod"], False)
        return None


# ====================================================================== trocar versão
class VersionSwitch(ctk.CTkFrame):
    def __init__(self, master, page):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.page = page
        top = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=12)
        top.pack(fill="x", padx=14, pady=6)
        self.cur = ctk.CTkLabel(top, text="", font=("Segoe UI", 14, "bold"))
        self.cur.pack(side="left", padx=14, pady=12)
        self.target = ctk.CTkComboBox(top, values=["carregando…"], width=180)
        self.target.pack(side="left", padx=8)
        ctk.CTkButton(top, text="Conferir os mods", fg_color=T.ACCENT,
                      command=self.check).pack(side="left", padx=4)
        self.go = ctk.CTkButton(top, text="Trocar a versão", fg_color=T.GOLD,
                                text_color=T.GOLD_TXT, hover_color=T.GREEN_H, state="disabled",
                                command=self.switch)
        self.go.pack(side="right", padx=14)
        self.out = ctk.CTkTextbox(self, fg_color=T.PANEL, wrap="word")
        self.out.pack(fill="both", expand=True, padx=14, pady=(4, 12))
        self.result = None
        self.shown = 0        # muda a cada vez que a tela é montada (outra instância, outra lista)

    def on_show(self):
        c = self.page.cfg()
        self.result = None
        self.shown += 1
        shown, loader = self.shown, self.page.loader()
        self.go.configure(state="disabled")
        self._write("Escolha a versão e clique em 'Conferir os mods'. Eu vejo no Modrinth se "
                    "cada mod ligado tem versão para ela (dá para subir ou descer de versão).\n\n"
                    "Antes de trocar, os mods atuais vão para uma pasta mods_backup_<data>.")
        if not c:
            return
        self.cur.configure(text=f"{c['name']}: {c['mc_version']} ({c['loader']})  →")
        self.target.set("carregando…")

        def work():
            from core import fabric, mojang
            if loader == "fabric":
                return fabric.game_versions(False)
            vs, _ = mojang.version_list(False, False)
            return [v["id"] for v in vs]

        def done(vs):
            if shown == self.shown:
                self.target.configure(values=vs[:120])
                self.target.set(vs[0] if vs else "")
        self.page.app.bg(work, done, lambda _e: shown == self.shown and
                         self.target.set("sem internet?"))

    def _write(self, s):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("end", s)
        self.out.configure(state="disabled")

    def check(self):
        c, t = self.page.cfg(), self.target.get().strip()
        if not c or not t or t == c["mc_version"] or t.endswith(("…", "?")):
            return
        mods, shown, loader = list(self.page.mods), self.shown, self.page.loader()

        def work():
            return mm.version_check(mods, t, loader, self.page.app.progress)

        def done(r):
            if shown != self.shown:       # trocou de instância (ou os mods mudaram)
                return
            ok, miss, unk = r
            self.result = (c["name"], t, ok, miss, unk)
            lines = [f"Para {t}:", f"  ✔ {len(ok)} mod(s) têm versão"]
            if miss:
                lines += [f"  ✖ {len(miss)} sem versão para {t}:"] + \
                         [f"      • {m.get('title') or m['name']}" for m in miss]
            if unk:
                lines += [f"  ? {len(unk)} não estão no Modrinth (confira você):"] + \
                         [f"      • {m['name']}" for m in unk]
            lines.append("")
            if not miss and not unk:
                lines.append("Tudo certo: dá para trocar sem perder nenhum mod.")
            else:
                lines.append("Dá para trocar mesmo assim: os que faltam ficam desligados.")
            can = c.get("source") != "minecraft" and c.get("engine") != "horizon" and \
                loader in ("fabric", "quilt")
            if not can:
                lines.append("\n⚠ A troca automática é só para instâncias Fabric/Quilt do "
                             "launcher. Para as da .minecraft, troque a versão pelo launcher "
                             "oficial e use as atualizações daqui.")
            self._write("\n".join(lines))
            self.go.configure(state="normal" if can else "disabled", text=f"Trocar para {t}")
        self.page.app.task(work, done, "Não foi possível conferir")

    def switch(self):
        if not self.result:
            return
        name, t, ok, miss, unk = self.result      # a instância que foi conferida
        c = instances.get(name)
        if not c:
            return
        if c["name"] in self.page.app.running:
            messagebox.showinfo("Trocar versão", "Feche o jogo primeiro.")
            return
        if not messagebox.askyesno(
                "Trocar versão", f"Trocar {c['name']} de {c['mc_version']} para {t}?\n\n"
                                 f"{len(ok)} mods serão baixados para {t}"
                                 + (f", {len(miss) + len(unk)} ficam desligados" if miss or unk
                                    else "") + ".\nOs mods de agora ficam guardados em "
                                               "mods_backup_<data>.\n\n⚠ Mundos abertos numa "
                                               "versão mais nova podem não abrir numa mais velha: "
                                               "faça backup dos mundos antes de dar downgrade."):
            return
        d = instances.mods_dir(name)

        def work():
            backup, fail = mm.switch_version(d, ok, t, self.page.app.progress), []
            instances.update(name, mc_version=t, version_id=None)
            for m in miss + unk:
                try:
                    if os.path.exists(m["path"]):
                        mm.set_enabled(m, False)
                except OSError:
                    fail.append(m["name"])
            return backup, fail

        def done(r):
            backup, fail = r
            self.page._warn_locked(fail)
            messagebox.showinfo("Pronto", f"Agora a instância é {t}.\nBackup dos mods:\n{backup}")
            self.page.app.instances_changed()
            self.page.on_show()
        self.page.app.task(work, done, "Não foi possível trocar")
