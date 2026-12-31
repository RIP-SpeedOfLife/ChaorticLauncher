"""2.2.0: telas montadas só quando abrem, conferência dos mods ao jogar e importar modpack."""
import json
import os
import unittest
import zipfile
from tkinter import filedialog
from unittest import mock

from telas import app, avisos, respostas, roda
from ui import theme
from core import instances, launch, modmanager as mm, mrpack, util


def jar(pasta, mid, **extra):
    with zipfile.ZipFile(os.path.join(pasta, mid + ".jar"), "w") as z:
        z.writestr("fabric.mod.json", json.dumps(
            {"schemaVersion": 1, "id": mid, "version": "1.0", "name": mid, **extra}))


def pack(nome, arquivos=(), extra=None, deps=None):
    p = os.path.join(util.DATA, nome)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("modrinth.index.json", json.dumps({
            "formatVersion": 1, "game": "minecraft", "versionId": "1.0", "name": "Pacote",
            "files": list(arquivos), "dependencies": deps or {"minecraft": "1.21.1"}}))
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return p


def arq(caminho, url="https://cdn.modrinth.com/x.jar"):
    return {"path": caminho, "downloads": [url], "hashes": {"sha1": "0" * 40, "sha512": "0" * 128}}


class Telas(unittest.TestCase):
    def test_so_a_tela_aberta_fica_no_layout(self):
        a = app()
        for n in ("HomePage", "InstancesPage", "ModsPage", "SettingsPage", "HelpPage"):
            a.show(n)
            principal = a.NESTED.get(n, (n,))[0]
            no_layout = [k for k in a.pages.classes if k in a.pages and theme.is_front(a.pages[k])]
            self.assertEqual(no_layout, [principal])
        a.show("InstancesPage")
        v = a.pages["MinecraftPage"].views
        self.assertEqual([k for k in v if theme.is_front(v[k])], ["Instâncias"])
        roda(lambda: not a.busy)

    def test_tela_desconhecida(self):
        with self.assertRaises(KeyError):
            app().pages["NaoExiste"]

    def test_linhas_dos_mods_sao_reaproveitadas(self):
        a = app()
        c = instances.create("Linhas", "1.21.1", "fabric")
        for m in ("aaa", "bbb", "ccc"):
            jar(instances.mods_dir(c["name"]), m)
        with mock.patch.object(mm, "identify", lambda m: m), \
                mock.patch.object(mm, "check_updates", lambda *k: {}):
            a.show("ModsPage")
            pg = a.pages["ModsPage"]
            pg.select_instance(c["name"])
            pg.view("mods")
            v = pg.views["mods"]
            roda(lambda: len(v._rows) == 3 and pg.ident_done)
            antes = {k: r[1] for k, r in v._rows.items()}
            v.render()
            roda(lambda: len(v._rows) == 3)
            self.assertEqual(antes, {k: r[1] for k, r in v._rows.items()})
            pg.toggle(next(m for m in pg.mods if m["id"] == "bbb"), False)
            roda(lambda: any(k.endswith(".disabled") for k in v._rows) and len(v._rows) == 3)
            ordem = [w for w in v.list.pack_slaves()]
            self.assertEqual(len(ordem), 3)
            v.q.insert(0, "ccc")
            v.render()
            self.assertEqual(len(v.list.pack_slaves()), 1)
            v.q.delete(0, "end")
            v.render()
        roda(lambda: not a.busy)


class Jogar(unittest.TestCase):
    def joga(self, nome, resposta, **dep):
        a = app()
        c = instances.create(nome, "1.21.1", "fabric")
        jar(instances.mods_dir(c["name"]), "meu", **dep)
        respostas["Conferir os mods"] = resposta
        abriu = []

        def finge(cfg, *k):
            abriu.append(cfg["name"])
            raise RuntimeError("teste")
        with mock.patch.object(launch, "launch", finge), \
                mock.patch("core.auth.selected", lambda: {"name": "x", "type": "offline"}), \
                mock.patch.object(mm, "identify", lambda m: m), \
                mock.patch.object(mm, "check_updates", lambda *k: {}):
            a.play(c)
            roda(lambda: not a.busy)
            a.update()
            roda(lambda: not a.busy)
        return a, abriu, [x for x in avisos if x[0] == "askyesnocancel"]

    def test_sem_problema_abre_direto(self):
        _a, abriu, perguntas = self.joga("Boa", None)
        self.assertEqual((abriu, perguntas), (["Boa"], []))

    def test_com_problema_pergunta(self):
        falta = {"depends": {"nao-tenho": "*"}}
        a, abriu, p = self.joga("Ruim1", True, **falta)
        self.assertEqual((abriu, len(p)), ([], 1))
        self.assertIn("nao-tenho", p[0][2])
        self.assertEqual(a.pages["ModsPage"].current, "prob")
        self.assertEqual(a.pages["ModsPage"].inst.get(), "Ruim1")
        self.assertEqual(self.joga("Ruim2", None, **falta)[1], [])
        self.assertEqual(self.joga("Ruim3", False, **falta)[1], ["Ruim3"])


class Modpack(unittest.TestCase):
    def test_recusa_pacotes_perigosos(self):
        casos = [pack("a.mrpack", [arq("../../fora.jar")]), pack("b.mrpack", [arq("C:/x.jar")]),
                 pack("c.mrpack", [arq("mods/x.jar", "https://exemplo.com/x.jar")]),
                 pack("d.mrpack", [arq("mods/x.jar", "http://cdn.modrinth.com/x.jar")]),
                 pack("e.mrpack", extra={"overrides/../../fora.txt": "x"}),
                 pack("f.mrpack", deps={"minecraft": "1.20.1", "forge": "47.4.0"})]
        antes = os.listdir(util.INSTANCES)
        for p in casos:
            with self.assertRaises(mrpack.PackError, msg=p):
                mrpack.install(p, lambda *k: None)
        self.assertEqual(os.listdir(util.INSTANCES), antes)

    def test_importar_pela_tela(self):
        a = app()
        p = pack("bom.mrpack", extra={"overrides/config/a.txt": "um",
                                      "client-overrides/config/a.txt": "dois"})
        with mock.patch.object(filedialog, "askopenfilename", lambda **k: p):
            a.pages["InstancesPage"].import_modpack()
        roda(lambda: not a.busy)
        with open(os.path.join(instances.game_dir("Pacote"), "config", "a.txt")) as f:
            self.assertEqual(f.read(), "dois")
        self.assertEqual(instances.get("Pacote")["mc_version"], "1.21.1")


if __name__ == "__main__":
    unittest.main()
