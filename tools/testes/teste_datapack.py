"""Datapacking Editor: núcleo (formatos, templates, sincronização, conserto) e tela."""
import json
import os
import time
import unittest
import zipfile
from unittest import mock

import base
import telas
from core import datapack as dp
from core import dphelp, dplint, util
from core import mcfunction as mf


def novo_pack(nome="pk", mc="1.21.1", onde=None):
    return dp.create_pack({"path": onde or base.pasta("dp_" + nome), "mc": mc}, nome, "ns", "x")


def fn(pack, nome):
    return os.path.join(pack, "data", "ns", "function", *nome.split("/")) + ".mcfunction"


class Nucleo(unittest.TestCase):
    def test_formatos(self):
        for mc, f in {"1.16.1": 5, "1.16.4": 6, "1.20.3": 26, "1.20.5": 41, "1.21.2": 57,
                      "1.21.6": 80, "1.21.7": 81, "1.21.8": 81, "1.21.9": 88, "26.2": 107,
                      "26.4.1": 129}.items():
            self.assertEqual(dp.info(mc)["format"], f, mc)
        self.assertEqual(dp.info("1.21.11")["minor"], 1)

    def test_formato_antigo_e_um_numero(self):
        util.write_json(os.path.join(dp.vdir("1.16.5"), "version.json"), {"pack_version": 6})
        self.assertEqual(dp.info("1.16.5")["format"], 6)

    def test_sync_troca_inteiro_e_limita_copias(self):
        p, mundo = novo_pack("sinc"), os.path.join(base.pasta("dp_mundo"), "datapacks")
        dst = os.path.join(mundo, "sinc")
        for i in range(9):
            base.escrever(fn(p, "a"), "say " + "x" * i)
            dp.sync(p, mundo, auto=True)
        self.assertEqual(base.ler(fn(dst, "a")), "say " + "x" * 8)
        copias = os.path.join(dp.TRASH, "sincronizados", "sinc")
        self.assertEqual(len(os.listdir(copias)), dp.KEEP_SYNCED)
        base.escrever(fn(p, "a"), "nova versao")
        with mock.patch("shutil.copytree", side_effect=OSError("disco cheio")):
            self.assertRaises(OSError, dp.sync, p, mundo)
        self.assertEqual(base.ler(fn(dst, "a")), "say " + "x" * 8)

    def test_watcher_tenta_de_novo_depois_de_erro(self):
        p, mundo = novo_pack("vig", onde=dp.WORKSPACE), base.pasta("dp_mundo2")
        dp.link("vig", os.path.join(mundo, "datapacks"))
        self.addCleanup(dp.unlink, "vig")
        w = dp.Watcher.__new__(dp.Watcher)
        w.sigs, w.errors, avisos, voltas = {}, {}, [], []
        w.on_sync = lambda n, d, e: avisos.append(e)
        real = dp.sync

        def sync(*a, **k):
            if len(voltas) < 4:
                raise OSError("em uso")
            return real(*a, **k)

        class Stop:
            def wait(self, _s):
                voltas.append(1)
                if len(voltas) == 2:
                    base.escrever(fn(p, "a"), "mudou")
                return len(voltas) > 5
        w.stop = Stop()
        with mock.patch.object(dp, "sync", sync):
            w._loop()
        self.assertEqual([str(e) for e in avisos], ["em uso", "None"])
        self.assertTrue(os.path.isfile(fn(os.path.join(mundo, "datapacks", "vig"), "a")))

    def test_zip_com_pasta_dentro(self):
        d = os.path.join(base.pasta("dp_zip"), "datapacks")
        os.makedirs(d)
        z = os.path.join(d, "m.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("m/pack.mcmeta", "{}")
            f.writestr("m/m/x.txt", "x")
        p = dp.unzip_pack(z)
        self.assertEqual(sorted(os.listdir(p)), ["m", "pack.mcmeta"])
        self.assertEqual(os.listdir(d), ["m"])
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("leia.txt", "nada")
        self.assertRaises(ValueError, dp.unzip_pack, z)
        self.assertEqual(sorted(os.listdir(d)), ["m", "m.zip"])
        self.assertEqual(os.listdir(os.path.dirname(d)), ["datapacks"])

    def test_exportar_dentro_do_pack(self):
        p = novo_pack("exp")
        z = dp.export_zip(p, os.path.join(p, "exp.zip"))
        self.assertEqual(zipfile.ZipFile(z).namelist(), ["pack.mcmeta"])

    def test_lixeira_no_mesmo_segundo(self):
        d = base.pasta("dp_lix")
        alvos = {dp.to_trash(base.escrever(os.path.join(d, "n.json"), t)): t for t in "ab"}
        self.assertEqual({base.ler(p) for p in alvos}, {"a", "b"})

    def test_template_duas_vezes(self):
        p = novo_pack("tpl")
        for key in ("timer", "timer", "boas_vindas", "boas_vindas", "basico", "basico"):
            dp.apply_template(p, "ns", key, "1.21.1")
        self.assertIn("function ns:timer_2 30s", base.ler(fn(p, "timer_2")))
        load = base.ler(fn(p, "load"))
        self.assertEqual([load.count(x) for x in ("ns:timer 30s", "ns:timer_2 30s", "tellraw")],
                         [1, 1, 1])
        adv = util.read_json(os.path.join(p, "data", "ns", "advancement", "entrou_2.json"))
        self.assertEqual(adv["rewards"]["function"], "ns:boas_vindas_2")
        self.assertFalse(os.path.exists(fn(p, "tick_2")))

    def test_template_com_tag_quebrada(self):
        p = novo_pack("tagq")
        tag = os.path.join(p, "data", "minecraft", "tags", "function", "load.json")
        for ruim in ('{"values": [', '{"values": {}}', "[]"):
            base.escrever(tag, ruim)
            self.assertRaises(ValueError, dp.apply_template, p, "ns", "basico", "1.21.1")
            self.assertEqual(base.ler(tag), ruim)
        self.assertFalse(os.path.exists(fn(p, "load")))

    def test_baixar_de_novo_sem_rede_mantem(self):
        d = dp.vdir("9.9")
        util.write_json(os.path.join(d, "commands.json"), {})
        with mock.patch.object(dp, "prepare", side_effect=OSError("sem rede")):
            self.assertRaises(OSError, dp.prepare_again, "9.9")
        self.assertTrue(os.path.isfile(os.path.join(d, "commands.json")))
        util.shutil.rmtree(d)

    def test_dois_jogos_abertos(self):
        with mock.patch.object(dp, "world_open", lambda w: True), \
                mock.patch.object(util, "os_name", lambda: "windows"), \
                mock.patch.object(dp, "_find_game_windows", lambda: [(1, "a"), (2, "b")]), \
                mock.patch.object(dp, "_send_keys_windows") as teclas:
            self.assertEqual(dp.reload_in_game({"kind": "world", "world": "x/y/z"}),
                             (False, dp.MANY_WINDOWS))
        teclas.assert_not_called()

    def test_assistente_palavra_inteira(self):
        for q in ("como instalo o minecraft", "o que é uma flag", "achei uma lagosta"):
            self.assertEqual(dphelp.ask(q)[0], [], q)
        for q in ("tenho lag", "lags no servidor", "como crafto um item", "usar $(nome)"):
            self.assertTrue(dphelp.ask(q)[0], q)

    def test_function_em_comentario_e_conversa(self):
        t = "# use function ns:a\nsay function ns:b\nexecute as @a run say function ns:c\n" \
            "execute as @a run function ns:d\n$function ns:e {a:1}\nfunction ns:f"
        self.assertEqual([r[3] for r in mf.refs(t)], ["ns:d", "ns:f"])


class Conserto(unittest.TestCase):
    def test_minusculas(self):
        p = novo_pack("min")
        f = base.escrever(os.path.join(p, "data", "Meu Ns", "function", "Load.mcfunction"), "a")
        prob = {"fix": "lowercase", "file": f}
        novo = dplint.apply_fix(p, prob, "1.21.1")
        self.assertEqual(novo, os.path.join(p, "data", "meu_ns", "function", "load.mcfunction"))
        self.assertIn("meu_ns", os.listdir(os.path.join(p, "data")))
        self.assertEqual(os.listdir(os.path.dirname(novo)), ["load.mcfunction"])
        self.assertEqual(len(prob["moved"]), 2)

    def test_minusculas_nao_escreve_por_cima(self):
        p = novo_pack("min2")
        f = base.escrever(fn(p, "a b"), "1")
        base.escrever(fn(p, "a_b"), "2")
        self.assertRaises(FileExistsError, dplint.apply_fix, p,
                          {"fix": "lowercase", "file": f}, "1.21.1")
        self.assertEqual((base.ler(f), base.ler(fn(p, "a_b"))), ("1", "2"))

    def conserta_meta(self, pack, mc):
        p = novo_pack("meta" + str(time.time_ns()))
        f = os.path.join(p, "pack.mcmeta")
        util.write_json(f, {"features": {"enabled": []}, "pack": pack})
        dplint.apply_fix(p, {"fix": "mcmeta", "file": f}, mc)
        return util.read_json(f)

    def test_mcmeta_mantem_o_resto(self):
        m = self.conserta_meta({"description": [{"text": "a"}], "pack_format": 41, "meu": 1,
                                "supported_formats": {"min_inclusive": 41, "max_inclusive": 45}},
                               "1.21.1")
        self.assertEqual(m, {"features": {"enabled": []}, "pack": {
            "description": [{"text": "a"}], "pack_format": 48, "meu": 1,
            "supported_formats": [41, 48]}})
        m = self.conserta_meta({"description": "a", "min_format": 88, "max_format": [94, 1]},
                               "26.2")["pack"]
        self.assertEqual((m["min_format"], m["max_format"]), (88, [107, 1]))
        self.assertEqual(self.conserta_meta("x", "1.21.1")["pack"]["pack_format"], 48)
        self.assertIn("pack.mcmeta", base.na_lixeira())

    def test_mcmeta_invalido_nao_e_apagado(self):
        p = novo_pack("metaq")
        f = base.escrever(os.path.join(p, "pack.mcmeta"), '{"pack": {"description": "meu texto"')
        self.assertRaises(ValueError, dplint.apply_fix, p, {"fix": "mcmeta", "file": f}, "1.21.1")
        self.assertIn("meu texto", base.ler(f))

    def test_json_esquisito(self):
        p = novo_pack("esq")
        for i, (pasta, j) in enumerate((
                ("recipe", {"type": "x", "ingredients": 5}), ("advancement", {"rewards": "x"}),
                ("recipe", {"ingredients": [{"tag": 3}]}), ("recipe", {"pattern": [], "key": {
                    "a": 1}}), ("tags/function", {"values": 1}), ("loot_table", [[1]]))):
            base.escrever(os.path.join(p, "data", "ns", *pasta.split("/"), f"a{i}.json"),
                          json.dumps(j))
        msgs = [x["msg"] for x in dplint.check_pack(p, "1.21.1")]
        self.assertTrue(any(m.startswith("Estrutura inesperada") for m in msgs), msgs)


class Tela(unittest.TestCase):
    def setUp(self):
        self.app = telas.app()
        self.pg = self.app.pages["DatapackPage"]
        self.d = base.pasta("dp_tela")
        self.packs = {}

    def tearDown(self):
        self.pg._close_all()
        self.pg.pack = None

    def mundo(self, nome, *packs):
        d = os.path.join(self.d, nome, "datapacks")
        os.makedirs(d)
        for n in packs:
            novo_pack(n, onde=d)
        t = {"kind": "world", "label": nome, "path": d, "mc": "1.21.1", "world": os.path.dirname(d)}
        self.pg.targets = [x for x in self.pg.targets if x["label"] != nome] + [t]
        return d

    def abre(self, path, texto="say velho\n"):
        base.escrever(path, texto)
        self.pg.open_file(path)
        return self.pg.current

    def test_troca_de_mundo_e_de_pack(self):
        a = self.mundo("M1", "mypack", "pack", "zpack")
        b = self.mundo("M2")
        with zipfile.ZipFile(os.path.join(b, "z.zip"), "w") as z:
            z.writestr("pack.mcmeta", "{}")
        self.pg._pick_target("M1")
        self.pg._pick_pack("📦 zpack")
        self.assertEqual(self.pg.pack, os.path.join(a, "zpack"))
        telas.avisos.clear()
        self.pg._pick_target("M2")
        self.pg._refresh_packs()
        self.assertEqual((self.pg.pack, telas.avisos), (None, []))
        self.pg._delete_pack()
        self.assertEqual(sorted(os.listdir(a)), ["mypack", "pack", "zpack"])

    def test_sair_sem_salvar(self):
        d = self.mundo("M3", "p")
        self.pg._pick_target("M3")
        ed = self.abre(fn(os.path.join(d, "p"), "a"))
        ed.text.insert("1.0", "novo ")
        telas.roda(lambda: ed.dirty)
        telas.respostas["Salvar?"] = False
        self.assertTrue(self.pg._confirm_leave())
        self.assertTrue(ed.dirty)
        telas.respostas["Salvar?"] = True
        with mock.patch.object(dp, "write_text", side_effect=OSError("cheio")):
            self.assertFalse(self.pg._confirm_leave())
            self.assertFalse(self.pg.save_all())
        self.assertTrue(ed.dirty)
        self.assertEqual(base.ler(ed.path), "say velho\n")
        self.assertTrue(self.pg.save_all())
        self.assertIn("a.mcfunction", base.na_lixeira())

    def test_excluir_e_renomear_pasta(self):
        d = self.mundo("M4", "p")
        self.pg._pick_target("M4")
        p = os.path.join(d, "p")
        ed = self.abre(fn(p, "abc/y"))
        base.escrever(fn(p, "ab/x"), "a")
        ed.text.insert("1.0", "novo ")
        self.pg._delete(os.path.dirname(fn(p, "ab/x")))
        self.assertIs(self.pg.current, ed)
        with mock.patch.object(self.pg, "_ask_name", lambda *a: "outra"):
            self.pg._rename(os.path.dirname(ed.path))
        self.assertEqual(list(self.pg.editors), [fn(p, "outra/y")])
        self.assertTrue(ed.save())
        self.assertEqual(base.ler(fn(p, "outra/y")), "novo say velho\n")

    def test_nome_nao_sai_do_pack(self):
        with mock.patch("tkinter.simpledialog.askstring", lambda *a, **k: "../../fora"):
            self.assertIsNone(self.pg._ask_name("Novo arquivo"))

    def test_mudanca_por_fora(self):
        d = self.mundo("M5", "p")
        self.pg._pick_target("M5")
        ed = self.abre(fn(os.path.join(d, "p"), "a"))
        base.escrever(ed.path, "de fora")
        os.utime(ed.path, (1, 1))
        self.pg._fill_tree()
        ed.text.insert("1.0", "meu ")
        telas.respostas["Salvar"] = False
        self.assertFalse(ed.save())
        self.assertEqual(base.ler(ed.path), "de fora")
        ed.dirty = False
        with mock.patch.object(self.pg, "winfo_ismapped", lambda: True), \
                mock.patch.object(self.pg, "winfo_x", lambda: 0), \
                mock.patch.object(self.pg, "after"):
            self.pg._watch_tick()
        self.assertEqual(ed.content(), "de fora")

    def test_binario_mostra_explicacao(self):
        d = self.mundo("M6", "p")
        self.pg._pick_target("M6")
        f = os.path.join(d, "p", "x.txt")
        with open(f, "wb") as h:
            h.write(b"\xff\xfe\x00")
        self.pg.open_file(f)
        self.assertGreater(len(self.pg.current.content()), 20)
        self.assertTrue(self.pg.current.save())
        with open(f, "rb") as h:
            self.assertEqual(h.read(), b"\xff\xfe\x00")

    def test_conteudo_nao_e_traduzido(self):
        d = self.mundo("M7", "p")
        self.pg._pick_target("M7")
        ed = self.abre(fn(os.path.join(d, "p"), "a"), "# Salvar\n")
        self.assertTrue(ed.text._raw_text)

    def test_baixar_de_novo_com_tarefa(self):
        self.mundo("M8", "p")
        self.pg._pick_target("M8")
        util.write_json(os.path.join(dp.vdir("1.21.1"), "registries.json"), {})
        self.app.busy = True
        try:
            self.pg._redownload()
        finally:
            self.app.busy = False
        self.assertTrue(os.path.isdir(dp.vdir("1.21.1")))


if __name__ == "__main__":
    unittest.main()
