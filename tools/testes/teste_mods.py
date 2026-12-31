"""Mods: baixar antes de trocar, uma cópia ligada por mod, troca de versão, perfis, busca."""
import hashlib
import os
import shutil
import unittest
from unittest import mock

from base import MC, NADA, TMP, escrever, jar, jars, ler, na_lixeira, pasta
from core import boost, instances, modmanager as mm, modrinth, util


def versao(pid, arquivo, url=None):
    return {"id": arquivo, "project_id": pid, "version_number": "2", "version_type": "release",
            "date_published": "2026", "dependencies": [],
            "files": [{"filename": arquivo, "url": url or arquivo, "primary": True}]}


def baixar(url, path, *a):
    if "FALHA" in url:
        raise OSError("a internet caiu")
    if url.endswith(".jar"):
        jar(path, url.split("-")[0].replace(".jar", ""), "2.0")
    return True


class Downloads(unittest.TestCase):
    def test_arquivo_antigo_fica_se_o_download_falha(self):
        p = escrever(os.path.join(MC, "assets", "indexes", "17.json"), "{}")
        with self.assertRaises(OSError):
            util.download_file("http://x", p, "0" * 40)
        self.assertEqual(ler(p), "{}")

    def test_copia_da_minecraft_nao_apaga_o_antigo(self):
        rel = os.path.join("assets", "objects", "aa", "x")
        escrever(os.path.join(MC, rel), "certo")
        p = escrever(os.path.join(util.DATA, rel), "velho")
        util.download_file("http://x", p, hashlib.sha1(b"certo").hexdigest(), 5)
        self.assertEqual(ler(p), "certo")
        self.assertEqual(ler(os.path.join(MC, rel)), "certo")

    def test_arquivo_pequeno_estragado_e_baixado_de_novo(self):
        p = escrever(os.path.join(pasta("peq"), "a"), "ruim!")
        job = [("http://x", p, hashlib.sha1(b"bom!!").hexdigest(), 5)]
        util.download_many(job, util.Progress())          # sem internet: segue com o que tem
        self.assertEqual(ler(p), "ruim!")
        with mock.patch.object(util, "get_bytes", lambda u: b"bom!!"):
            util.download_many(job, util.Progress())
        self.assertEqual(ler(p), "bom!!")

    def test_lixeira_nunca_escreve_por_cima(self):
        for i in range(3):
            util.to_trash(escrever(os.path.join(pasta("lx"), "igual.txt"), str(i)), "teste")
        d = os.path.join(util.DATA, "lixeira", "teste")
        self.assertEqual(sorted(ler(os.path.join(d, x, "igual.txt")) for x in os.listdir(d)),
                         ["0", "1", "2"])


@mock.patch.object(util, "download_file", baixar)
class Instalar(unittest.TestCase):
    def setUp(self):
        self.d = pasta("mods")

    def instalar(self, v):
        with mock.patch.object(modrinth, "best_version", lambda *a: v):
            return modrinth.install("a", "1.21", "fabric", self.d, NADA)

    def indice(self, arquivo):
        util.write_json(os.path.join(self.d, ".modrinth.json"),
                        {"PA": {"file": arquivo, "version": "1", "slug": "a"}})

    def test_falha_mantem_o_antigo(self):
        jar(self.d + "/a-1.jar", "a")
        self.indice("a-1.jar")
        with self.assertRaises(OSError):
            self.instalar(versao("PA", "a-2.jar", "FALHA"))
        self.assertEqual(jars(self.d), ["a-1.jar"])

    def test_antigo_vai_para_a_lixeira(self):
        jar(self.d + "/a-1.jar", "a")
        self.indice("a-1.jar")
        self.instalar(versao("PA", "a-2.jar"))
        self.assertEqual(jars(self.d), ["a-2.jar"])
        self.assertIn("a-1.jar", na_lixeira())

    def test_uma_copia_ligada(self):
        jar(self.d + "/posto-a-mao.jar", "a", "0.5")
        jar(self.d + "/a-2.jar.disabled", "a", "2.0")
        jar(self.d + "/outro.jar", "outro")
        self.instalar(versao("PA", "a-2.jar"))
        self.assertEqual(jars(self.d), ["a-2.jar", "outro.jar"])

    def test_pacote_fps_sem_internet_da_erro(self):
        with self.assertRaises(OSError), \
                mock.patch.object(modrinth, "best_version", side_effect=OSError("rede")):
            instances.create("Pacote", "1.21")
            boost.fps_pack("Pacote", NADA)

    def test_troca_de_versao_tudo_ou_nada(self):
        jar(self.d + "/a-1.jar", "a"), jar(self.d + "/b-1.jar.disabled", "b")
        self.indice("a-1.jar")
        a, b = mm.list_mods(self.d)
        with self.assertRaises(OSError):
            mm.switch_version(self.d, [(a, versao("PA", "a-2.jar")),
                                       (b, versao("PB", "b-2.jar", "FALHA"))], "1.22", NADA)
        self.assertEqual(jars(self.d), ["a-1.jar", "b-1.jar.disabled"])
        self.assertFalse([f for f in os.listdir(self.d) if f.endswith(".baixando")])
        bk = mm.switch_version(self.d, [(a, versao("PA", "a-2.jar")),
                                        (b, versao("PB", "b-2.jar"))], "1.22", NADA)
        self.assertEqual(jars(self.d), ["a-2.jar", "b-2.jar.disabled"])
        self.assertEqual(jars(bk), ["a-1.jar", "b-1.jar.disabled"])
        self.instalar(versao("PA", "a-3.jar"))            # o índice acompanhou a troca
        self.assertEqual(jars(self.d), ["a-3.jar", "b-2.jar.disabled"])

    def test_troca_de_versao_desfaz_se_a_troca_falha(self):
        jar(self.d + "/a-1.jar", "a"), jar(self.d + "/b-1.jar", "b")
        ok = [(m, versao(m["id"], m["id"] + "-2.jar")) for m in mm.list_mods(self.d)]
        real, n = os.replace, []

        def replace(s, d):
            if str(s).endswith(".baixando"):
                n.append(1)
                if len(n) == 2:
                    raise PermissionError("em uso")
            return real(s, d)
        with self.assertRaises(OSError), mock.patch.object(mm.os, "replace", replace):
            mm.switch_version(self.d, ok, "1.22", NADA)
        self.assertEqual(jars(self.d), ["a-1.jar", "b-1.jar"])

    def test_troca_recusa_mods_de_outra_instancia(self):
        outra = pasta("mods_outra")
        jar(outra + "/a-1.jar", "a")
        with self.assertRaises(ValueError):
            mm.switch_version(self.d, [(mm.list_mods(outra)[0], versao("PA", "a-2.jar"))],
                              "1.22", NADA)
        self.assertEqual(jars(outra), ["a-1.jar"])


class Pasta(unittest.TestCase):
    def setUp(self):
        self.d = pasta("mods2")

    def test_ligado_e_desligado_juntos(self):
        jar(self.d + "/x.jar", "x"), jar(self.d + "/x.jar.disabled", "x")
        mm.set_enabled(mm.list_mods(self.d)[0], False)
        self.assertEqual(jars(self.d), ["x.jar.disabled"])

    def test_jar_fora_do_padrao_nao_derruba_a_lista(self):
        import json
        import zipfile
        jar(self.d + "/bom.jar", "bom")
        for i, meta in enumerate(([], {"id": "r", "jars": None, "provides": None},
                                  {"id": "r", "depends": ["b"]}, {"id": "r", "name": {"x": 1}},
                                  {"id": "r", "environment": ["client"]})):
            with zipfile.ZipFile(f"{self.d}/ruim{i}.jar", "w") as z:
                z.writestr("fabric.mod.json", json.dumps(meta))
        mods = mm.list_mods(self.d)
        self.assertEqual(len(mods), 6)
        self.assertTrue(all(isinstance(m["name"], str) for m in mods))
        mm.problems(mods, "1.21")

    def test_kotlin_nao_e_da_fabric_api(self):
        jar(self.d + "/api.jar", "fabric-api")
        jar(self.d + "/m.jar", "m", depends={"fabric-language-kotlin": "*",
                                             "fabric-networking-api-v1": "*"})
        mods = mm.list_mods(self.d)
        self.assertEqual([p["dep"] for p in mm.problems(mods)], ["fabric-language-kotlin"])
        self.assertEqual([m["id"] for m in mm.dependents(mods, mods[0])], ["m"])

    def test_copia_dentro_de_outro_mod_nao_e_dependencia(self):
        # como o Meteor: traz dentro dele pedaços da Fabric API e bibliotecas soltas
        mod = "fabric-resource-loader-v1"
        jar(self.d + "/a-meteor.jar", "meteor", provides=[mod, "orbit"])
        jar(self.d + "/fabric-api.jar", "fabric-api", provides=[mod, "fabric-api-base"])
        jar(self.d + "/usa.jar", "usa", depends={mod: "*"})
        jar(self.d + "/addon.jar", "addon", depends={"orbit": "*"})
        jar(self.d + "/fim.jar", "fim", depends={"addon": "*"})
        jar(self.d + "/traz.jar", "traz", provides=["orbit"], depends={"lib": "*"})
        mods = {m["id"]: m for m in mm.list_mods(self.d)}
        todos = list(mods.values())

        def quem(*ids):
            return sorted(m["id"] for m in mm.needing(todos, [mods[i] for i in ids]))
        self.assertEqual(quem("meteor"), [])
        self.assertEqual(quem("fabric-api"), [])           # o Meteor ainda traz esse pedaço
        self.assertEqual(quem("meteor", "fabric-api"), ["usa"])
        self.assertEqual(quem("meteor", "traz"), ["addon", "fim"])
        self.assertEqual([m["id"] for m in mm.dependents(todos, mods["addon"])], ["fim"])
        for i in ("meteor", "fabric-api"):                 # ligar 'usa' pede a Fabric API, não o Meteor
            mm.set_enabled(mods[i], False)
        todos = mm.list_mods(self.d)
        usa = next(m for m in todos if m["id"] == "usa")
        self.assertEqual([m["id"] for m in mm.requirements(todos, usa)], ["fabric-api"])
        off = [p["off"]["id"] for p in mm.problems(todos) if p["mod"]["id"] == "usa"]
        self.assertEqual(off, ["fabric-api"])
        os.remove(self.d + "/fabric-api.jar.disabled")
        baixou = []
        with mock.patch.object(mm, "find_project", lambda d, *a: baixou.append(d) or d), \
                mock.patch.object(mm.modrinth, "install", lambda *a, **k: ["x"]):
            mm.install_missing(mod, "1.21", "fabric", self.d, lambda *a: None)
        self.assertEqual(baixou, ["fabric-api"])

    def test_regras_de_versao(self):
        self.assertTrue(mm.version_ok(">=0.6.0-beta.9", "0.6.0-beta.10+mc1.21"))
        self.assertFalse(mm.version_ok(">=0.6.0-beta.10", "0.6.0-beta.9"))
        self.assertTrue(mm.version_ok(">=1.0-rc.1", "1.0"))
        jar(self.d + "/x.jar", "x", "2.0", provides=["b"])
        jar(self.d + "/y.jar", "y", breaks={"b": "<0.5"})
        self.assertEqual(mm.problems(mm.list_mods(self.d)), [])
        jar(self.d + "/y.jar", "yy", breaks={"b": "*"})
        self.assertEqual([p["kind"] for p in mm.problems(mm.list_mods(self.d))], ["breaks"])

    def test_perfil_reconhece_mod_atualizado(self):
        jar(self.d + "/a-1.jar", "a"), jar(self.d + "/b.jar.disabled", "b")
        mm.save_profile(self.d, "p", mm.list_mods(self.d))
        os.rename(self.d + "/a-1.jar", self.d + "/a-2.jar")
        mm.load_profile(self.d, "p", mm.list_mods(self.d))
        self.assertEqual(jars(self.d), ["a-2.jar", "b.jar.disabled"])

    def test_perfil_antigo_continua_valendo(self):
        jar(self.d + "/a.jar", "a"), jar(self.d + "/b.jar", "b")
        util.write_json(os.path.join(self.d, mm.PROFILES), {"p": ["a.jar"]})
        mm.load_profile(self.d, "p", mm.list_mods(self.d))
        self.assertEqual(jars(self.d), ["a.jar", "b.jar.disabled"])

    def test_adicionar_jar(self):
        c = instances.create("adicionar", "1.21", "fabric", 2048)
        d = instances.mods_dir(c["name"])
        jar(d + "/a-1.jar", "a")
        novo = jar(os.path.join(TMP, "a-2.jar"), "a", "2.0")
        instances.add_mod_files(c["name"], [novo, d + "/a-1.jar"][:1])
        self.assertEqual(jars(d), ["a-2.jar"])
        instances.add_mod_files(c["name"], [d + "/a-2.jar"])      # o próprio arquivo da pasta
        self.assertEqual(jars(d), ["a-2.jar"])
        self.assertTrue(os.path.exists(novo))


class Busca(unittest.TestCase):
    def buscar(self, mods, culpado):
        d = pasta("busca")
        for n, deps in mods.items():
            jar(f"{d}/{n}.jar", n, depends={x: "*" for x in deps})
        b, n = mm.Bisect(d), 0
        while b.next() is not None:
            on = {m["id"] for m in mm.list_mods(d) if m["enabled"]}
            falta = any(x not in on for i in on for x in mods[i])
            self.assertFalse(falta, "ligou um mod sem a dependência")
            b.answer(culpado in on)
            n += 1
            self.assertLess(n, 20)
        b.restore()
        self.assertEqual(len(jars(d)), len([f for f in jars(d) if f.endswith(".jar")]))
        self.assertFalse(mm.bisect_pending(d))
        return b.suspects

    def test_acha_o_culpado(self):
        mods = {"a": ["z"], "b": ["y"], "c": [], "d": ["y", "z"], "y": ["z"], "z": []}
        for culpado in mods:
            self.assertEqual(self.buscar(mods, culpado), [culpado + ".jar"])

    def test_dependencia_em_circulo(self):
        self.assertEqual(sorted(self.buscar({"a": ["b"], "b": ["a"], "c": []}, "a")),
                         ["a.jar", "b.jar"])

    def test_nenhum_culpado(self):
        self.assertEqual(self.buscar({x: [] for x in "abcd"}, "nenhum"), [])

    def test_volta_depois_de_fechar_no_meio(self):
        d = pasta("busca2")
        for n in "abcdef":
            jar(f"{d}/{n}.jar" + (".disabled" if n == "f" else ""), n)
        antes = jars(d)
        mm.Bisect(d).next()
        self.assertNotEqual(jars(d), antes)
        self.assertTrue(mm.bisect_pending(d))
        self.assertEqual(mm.bisect_restore(d), [])
        self.assertEqual(jars(d), antes)
        self.assertFalse(mm.bisect_pending(d))


if __name__ == "__main__":
    unittest.main()
