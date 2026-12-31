"""Contas, arquivos de configuração, instâncias e comando de abertura do jogo."""
import json
import os
import threading
import unittest
from unittest import mock

from base import NADA, TMP, escrever, ler, pasta
from core import auth, horizon, instances, launch, mojang, util


def cfg_path(nome):
    return os.path.join(util.DATA, nome)


class Arquivos(unittest.TestCase):
    def tearDown(self):
        escrever(cfg_path("settings.json"), json.dumps({"language": "pt"}))
        escrever(auth.ACCOUNTS, "{}")

    def test_json_de_formato_errado_nao_derruba(self):
        for ruim in ("[]", "5", "null", "{}", '{"accounts": null}', '{"accounts": [1, {}]}', "lixo{"):
            escrever(auth.ACCOUNTS, ruim)
            escrever(auth.SETTINGS, ruim)
            self.assertIsNone(auth.selected())
            self.assertTrue(auth.settings()["close_on_launch"])
            self.assertTrue(util.minecraft_dir())
        for ruim in ("[1]", "5", '"x"', '{"loader": "fabric"}', "lixo"):
            escrever(os.path.join(util.DATA, "instances", "Ruim", "instance.json"), ruim)
            self.assertIsNone(instances.get("Ruim"))
            instances.list_instances()

    def test_arquivo_estragado_fica_guardado_sem_token(self):
        escrever(auth.ACCOUNTS, '{"accounts": [{"name": "Ana", "token": "segredo-muito-longo"')
        auth.add_offline("Beto_1")
        copia = ler(auth.ACCOUNTS + ".corrompido")
        self.assertIn("Ana", copia)
        self.assertNotIn("segredo", copia)

    def test_gravacoes_ao_mesmo_tempo(self):
        p, erros = os.path.join(pasta("json"), "a.json"), []

        def grava(n):
            try:
                for i in range(40):
                    util.write_json(p, {"n": n, "i": i})
            except Exception as e:
                erros.append(e)
        ts = [threading.Thread(target=grava, args=(n,)) for n in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(erros, [])
        self.assertEqual(os.listdir(os.path.dirname(p)), ["a.json"])

    def test_erro_txt_sem_token(self):
        with mock.patch("sys.stderr"):
            for t in ("Bearer abc.def-123", "eyJhbGciOiJIUzI1NiJ9.aaa.bbb", '"token": "0123456789abc"'):
                try:
                    raise RuntimeError("falhou com " + t)
                except RuntimeError:
                    util.log_error()
        s = ler(cfg_path("erro.txt"))
        self.assertEqual(s.count("falhou com"), 6)      # a linha do código e a mensagem
        self.assertNotIn("RuntimeError: falhou com Bearer abc", s)
        self.assertNotIn("eyJhbGci", s)
        self.assertNotIn("0123456789abc", s)


class Contas(unittest.TestCase):
    def setUp(self):
        escrever(auth.ACCOUNTS, "{}")

    def test_token_antigo_sai_do_disco(self):
        escrever(auth.ACCOUNTS, json.dumps({"selected": "u", "accounts": [
            {"type": "microsoft", "name": "Ana", "uuid": "u", "token": "SEGREDO", "refresh": "R1",
             "expires": 9, "xuid": "x"}, {"type": "offline", "name": "João", "uuid": "v"}]}))
        self.assertEqual([a["name"] for a in auth.load()["accounts"]], ["Ana", "João"])
        self.assertNotIn("SEGREDO", ler(auth.ACCOUNTS))
        self.assertNotIn("R1", ler(auth.ACCOUNTS))
        with self.assertRaisesRegex(RuntimeError, "Entre de novo"):
            auth.ensure_valid(auth.selected())

    def test_conta_horizon_so_na_memoria(self):
        contas = [{"uuid": "a" * 32, "name": "Um", "ready": True, "selected": False},
                  {"uuid": "b" * 32, "name": "Dois", "ready": True, "selected": True}]
        sessao = {"name": "Dois", "token": "SESSAO", "xuid": "9"}
        with mock.patch.object(horizon, "accounts", lambda: contas), \
                mock.patch.object(horizon, "session", lambda u: sessao):
            self.assertEqual(auth.import_horizon_accounts()[0]["name"], "Dois")
            self.assertEqual(auth.selected()["name"], "Dois")
            self.assertEqual(auth.ensure_valid(auth.selected())["token"], "SESSAO")
        self.assertNotIn("SESSAO", ler(auth.ACCOUNTS))

    def test_horizon_sem_o_comando_da_sessao(self):
        saida = ("error: unrecognized subcommand 'session'\n\nUsage: horizon-launcher.exe account [OPTIONS] "
                 "[COMMAND]\n\nFor more information, try '--help'.\n")
        r = mock.Mock(returncode=2, stderr=saida, stdout="")
        with mock.patch.object(horizon, "_cmd", lambda *a: list(a)), \
                mock.patch.object(horizon.subprocess, "run", lambda *a, **k: r):
            with self.assertRaisesRegex(RuntimeError, "unrecognized subcommand 'session'"):
                horizon.run("account", "session")
            with self.assertRaises(horizon.NoSession):
                horizon.session("u")

    def test_horizon_joga_no_java_conferido(self):
        meu = os.path.join(pasta("java-meu"), "j")
        exe = escrever(os.path.join(meu, "bin", "javaw.exe"), "x")
        self.assertFalse(mojang.java_whole(meu))
        for f in ("bin/server/jvm.dll", "lib/modules", "release"):
            escrever(os.path.join(meu, f), "x")
        self.assertTrue(mojang.java_whole(meu))
        java = {"minecraft": "1.21.11", "loader": None}
        pedidos = []
        # as instâncias do Horizon não ficam na mesma pasta do Java dele
        with mock.patch.object(horizon, "instances_info",
                               lambda: [{"name": "A", "home": "Z:/outra/pasta", "java": java}]), \
                mock.patch.object(horizon, "run", lambda *a, **k: pedidos.append(a)), \
                mock.patch.object(mojang, "fetch_vanilla_json",
                                  lambda *a: {"javaVersion": {"component": "java-runtime-delta"}}), \
                mock.patch.object(mojang, "ensure_java", lambda c, p, custom=True: exe):
            horizon.use_own_java("A", NADA)
            self.assertEqual(pedidos, [("instance", "java", "A", "--home", os.path.realpath(meu))])
            java["home"] = meu
            horizon.use_own_java("A", NADA)
            self.assertEqual(len(pedidos), 1)
            os.remove(os.path.join(meu, "bin", "server", "jvm.dll"))
            horizon.use_own_java("A", NADA)
            self.assertEqual(len(pedidos), 2)

    def test_pasta_propria_do_tlauncher(self):
        lay = mojang.layout_minecraft()
        for v in ("TL", "TL2", "Oficial"):
            escrever(mojang.version_json_path(v, lay), json.dumps({"id": v, "mainClass": "x"}))
        for v in ("TL", "TL2"):
            escrever(os.path.join(lay.versions, v, "mods", "a.jar"), "x")
        certa = os.path.join(lay.versions, "TL")
        self.assertEqual(instances.create_from_minecraft("TL", "Nova TL")["game_dir"], certa)
        self.assertEqual(instances.create_from_minecraft("Oficial", "Of")["game_dir"], util.minecraft_dir())
        self.assertIsNone(instances.create_from_minecraft("TL", "Sep", shared=False)["game_dir"])
        for n, v in (("Velha", "TL"), ("Velha2", "TL2")):
            instances.create(n, v, source="minecraft", version_id=v, shared_dir=util.minecraft_dir())
        instances.update("Velha", horizon_twin="X")
        achou = dict(instances.wrong_folder())
        self.assertEqual(achou, {"Velha": certa, "Velha2": os.path.join(lay.versions, "TL2")})
        instances.use_version_folders([("Velha", certa)], True)
        instances.use_version_folders([("Velha2", "")], False)
        self.assertEqual(instances.game_dir("Velha"), certa)
        self.assertIsNone(instances.get("Velha")["horizon_twin"])
        self.assertEqual(instances.game_dir("Velha2"), util.minecraft_dir())
        self.assertEqual(instances.wrong_folder(), [])
        instances.delete("Velha")
        self.assertTrue(os.path.isfile(os.path.join(certa, "mods", "a.jar")))

    def _do_tlauncher(self, nome):
        lay = mojang.layout_minecraft()
        escrever(mojang.version_json_path(nome, lay), json.dumps({"id": nome, "mainClass": "x"}))
        d = os.path.join(lay.versions, nome)
        escrever(os.path.join(d, "saves", "Casa", "level.dat"), "original")
        escrever(os.path.join(d, "mods", "a.jar"), "a")
        escrever(os.path.join(d, "options.txt"), "fov:1")
        instances.create(nome, "1.21", "fabric", 2048, source="minecraft", version_id=nome, shared_dir=d)
        return d

    def test_move_do_tlauncher_tudo_ou_nada(self):
        d = self._do_tlauncher("Mover")
        real, n = os.rename, []

        def falha(a, b):
            n.append(a)
            if len(n) == 3:
                raise PermissionError("em uso")
            real(a, b)
        with mock.patch.object(instances.os, "rename", falha), self.assertRaisesRegex(RuntimeError, "Nada foi"):
            instances.bring_home("Mover")
        self.assertEqual(ler(os.path.join(d, "saves", "Casa", "level.dat")), "original")
        self.assertEqual(sorted(os.listdir(d)), ["Mover.json", "mods", "options.txt", "saves"])
        self.assertEqual(instances.game_dir("Mover"), d)
        instances.bring_home("Mover")
        g = instances.game_dir("Mover")
        self.assertTrue(g.startswith(util.INSTANCES))
        for f in ("saves/Casa/level.dat", "mods/a.jar", "options.txt"):
            self.assertTrue(os.path.isfile(os.path.join(g, f)), f)
        self.assertEqual(os.listdir(d), ["Mover.json"])      # a versão continua lá
        instances.create("Geral", "1.21", source="minecraft", version_id="Mover",
                         shared_dir=util.minecraft_dir())
        instances.bring_home("Geral")                          # a .minecraft geral nunca é movida
        self.assertEqual(instances.game_dir("Geral"), util.minecraft_dir())

    def test_traz_o_que_foi_jogado_na_copia(self):
        instances.create("Una", "1.21", "fabric", 2048)
        instances.create("Una H", "1.21", "fabric", 2048)
        instances.update("Una H", engine="horizon")
        instances.update("Una", horizon_twin="Una H")
        a, b = instances.game_dir("Una"), instances.game_dir("Una H")
        for w, x, y in (("Igual", "1", "1"), ("Jogado", "1", "2")):
            escrever(os.path.join(a, "saves", w, "level.dat"), x)
            escrever(os.path.join(b, "saves", w, "level.dat"), y)
        escrever(os.path.join(b, "saves", "Novo", "level.dat"), "3")
        escrever(os.path.join(b, "mods", "novo.jar"), "x")
        instances.take_twin("Una")
        self.assertEqual(sorted(instances.list_worlds("Una")),
                         ["Igual", "Jogado", "Jogado (Microsoft)", "Novo"])
        self.assertEqual(ler(os.path.join(a, "saves", "Jogado", "level.dat")), "1")
        self.assertEqual(ler(os.path.join(a, "saves", "Jogado (Microsoft)", "level.dat")), "2")
        self.assertTrue(os.path.isfile(os.path.join(a, "mods", "novo.jar")))
        self.assertEqual(len(instances.list_worlds("Una H")), 3)
        self.assertIsNone(instances.horizon_twin("Una"))

    def test_horizon_abre_a_pasta_do_launcher(self):
        instances.create("Liga", "1.21", "fabric", 2048)
        g = instances.game_dir("Liga")
        escrever(os.path.join(g, "saves", "Casa", "level.dat"), "m")
        base, feitas = pasta("hz-liga"), {}

        def cria(nome, mc, loader):
            home = os.path.join(base, "x")
            escrever(os.path.join(home, "options.txt"), "o")
            feitas[nome] = home
            return {"name": nome, "home": home}
        with mock.patch.object(horizon, "create_java_instance", cria), \
                mock.patch.object(horizon, "instances_info",
                                  lambda: [{"name": n, "home": h, "java": {"minecraft": "1.21"}} for n, h in feitas.items()
                                           if os.path.isdir(h)]):
            h = instances.link_horizon("Liga")
            home = feitas[h]
            self.assertEqual(ler(os.path.join(home, "saves", "Casa", "level.dat")), "m")
            escrever(os.path.join(home, "saves", "Casa", "novo.dat"), "n")       # o jogo grava pelo atalho
            self.assertTrue(os.path.isfile(os.path.join(g, "saves", "Casa", "novo.dat")))
            self.assertEqual(instances.link_horizon("Liga"), h)
            instances.rename("Liga", "Liga2")
            self.assertEqual(instances.link_horizon("Liga2"), h)
            self.assertTrue(os.path.isfile(os.path.join(home, "saves", "Casa", "level.dat")))
            self.assertIsNone(instances.get(instances.duplicate("Liga2"))["horizon_link"])
            instances.delete("Liga2")
            self.assertFalse(os.path.lexists(home))

    def test_copia_que_abre_pelo_horizon(self):
        instances.create("Orig", "1.21", "fabric", 3000)
        gd = instances.game_dir("Orig")
        escrever(os.path.join(gd, "mods", "a.jar"), "mod")
        escrever(os.path.join(gd, "saves", "Casa", "level.dat"), "mundo")
        escrever(os.path.join(gd, "options.txt"), "fov:1")
        n = []

        def cria(nome, mc, loader, versao):
            home = os.path.join(util.DATA, f"hz{len(n)}")
            os.makedirs(os.path.join(home, "mods"))
            n.append((nome, mc, loader))
            return {"name": nome, "home": home, "java": {"minecraft": mc, "loader": {"kind": loader}}}
        with mock.patch.object(horizon, "create_java_instance", cria), \
                mock.patch.object(horizon, "set_java_options", lambda *a: None):
            self.assertIsNone(instances.horizon_twin("Orig"))
            novo = instances.through_horizon("Orig")
            d = instances.game_dir(novo["name"])
            for f in ("mods/a.jar", "saves/Casa/level.dat", "options.txt"):
                self.assertTrue(os.path.isfile(os.path.join(d, f)), f)
                self.assertTrue(os.path.isfile(os.path.join(gd, f)), f)
            self.assertEqual(instances.horizon_twin("Orig")["name"], novo["name"])
            d = instances.game_dir(instances.through_horizon("Orig", worlds=False)["name"])
            self.assertFalse(os.path.exists(os.path.join(d, "saves")))
        self.assertEqual(n[0], ("Orig (Microsoft)", "1.21", "fabric"))
        instances.create("Opti", "1.21", "optifine", 2048)
        with self.assertRaisesRegex(RuntimeError, "OptiFine"):
            instances.through_horizon("Opti")

    def test_versao_com_nome_proprio(self):
        import zipfile
        lay = mojang.layout_minecraft()

        def poe(vid, dentro=None, **k):
            p = mojang.version_json_path(vid, lay)
            escrever(p, json.dumps(dict({"id": vid, "mainClass": "x.fabric.Knot"}, **k)))
            if dentro:
                with zipfile.ZipFile(p[:-5] + ".jar", "w") as z:
                    z.writestr("version.json", json.dumps({"id": dentro}))
            return mojang.base_game_version(vid, lay)
        self.assertEqual(poe("FDPS 26.3", "26.3"), "26.3")
        self.assertEqual(poe("Velha", "1.14 / 5dac5567e13e46bdb0c1d90aa8d8b3f7"), "1.14")
        self.assertEqual(poe("Forja", arguments={"game": ["--fml.mcVersion", "1.20.1"]}), "1.20.1")
        self.assertEqual(poe("Meu", libraries=[{"name": "net.fabricmc:intermediary:1.21.4"}]), "1.21.4")
        self.assertEqual(poe("Nada"), "Nada")
        self.assertEqual(poe("26.4-snapshot-8"), "26.4-snapshot-8")
        cfg = instances.create("FDPS", "FDPS 26.3", "fabric", 2048, source="minecraft",
                               version_id="FDPS 26.3")
        pedido = []

        def cria(nome, mc, *a):
            pedido.append(mc)
            raise RuntimeError("fim")
        with mock.patch.object(horizon, "create_java_instance", cria), self.assertRaises(RuntimeError):
            instances.through_horizon(cfg["name"])
        self.assertEqual((pedido, instances.get("FDPS")["mc_version"]), (["26.3"], "26.3"))

    def test_nick(self):
        for ruim in ("João", "日本語", "²²²", "ab", "a" * 17, "a b"):
            with self.assertRaises(ValueError):
                auth.add_offline(ruim)
        auth.add_offline("Steve_01")
        self.assertEqual(auth.ensure_valid(auth.selected())["token"], "0")


class Instancias(unittest.TestCase):
    def test_nomes(self):
        self.assertEqual(instances.create("abc .", "1.21", "vanilla", 2048)["name"], "abc")
        self.assertLessEqual(len(instances.create("a" * 300, "1.21", "vanilla", 2048)["name"]), 60)
        instances.create("Casa", "1.21", "vanilla", 2048)
        self.assertEqual(instances.rename("Casa", "CASA"), "CASA")

    @unittest.skipUnless(os.name == "nt", "limite do Java no Windows")
    def test_emoji_no_nome(self):
        self.assertEqual(instances.create("Casa 🎮", "1.21", "vanilla", 2048)["name"], "Casa _")

    def test_excluida_nao_volta(self):
        instances.create("Some", "1.21", "vanilla", 2048)
        instances.delete("Some")
        self.assertIsNone(instances.update("Some", last_played=1))
        self.assertFalse(os.path.exists(os.path.join(util.DATA, "instances", "Some")))

    @unittest.skipUnless(os.name == "nt", "trava de arquivo do Windows")
    def test_excluir_com_arquivo_em_uso_nao_apaga_nada(self):
        instances.create("Usada", "1.21", "vanilla", 2048)
        gd = instances.game_dir("Usada")
        escrever(os.path.join(gd, "saves", "M", "level.dat"), "mundo")
        with open(escrever(os.path.join(gd, "saves", "M", "session.lock"), "x")):
            with self.assertRaises(OSError):
                instances.delete("Usada")
        self.assertEqual(ler(os.path.join(gd, "saves", "M", "level.dat")), "mundo")
        self.assertIsNotNone(instances.get("Usada"))

    def test_update_muda_so_o_pedido(self):
        instances.create("Edita", "1.21", "vanilla", 2048)
        velha = instances.get("Edita")
        instances.update("Edita", ram_mb=4096, fullscreen=True)
        instances.update(velha["name"], last_played=5)
        c = instances.get("Edita")
        self.assertEqual((c["ram_mb"], c["fullscreen"], c["last_played"]), (4096, True, 5))


class Comando(unittest.TestCase):
    G1 = ["-XX:+UseG1GC", "-XX:G1NewSizePercent=20", "-XX:MaxGCPauseMillis=50"]

    def test_argumentos_do_usuario(self):
        def f(extra):
            return util.java_flags(4096, 2048, self.G1, extra)
        self.assertEqual(f(None), ["-Xmx4096M", "-Xms2048M"] + self.G1)
        self.assertEqual(f("-XX:+UseZGC"), ["-Xmx4096M", "-Xms2048M", "-XX:MaxGCPauseMillis=50",
                                            "-XX:+UseZGC"])
        self.assertEqual(f("-Xmx1G"), self.G1 + ["-Xmx1G"])
        self.assertEqual(f("-Xms1G"), ["-Xmx4096M"] + self.G1 + ["-Xms1G"])
        self.assertEqual(f('-Dx="a b" "-Dy=c d"')[-2:], ["-Dx=a b", "-Dy=c d"])
        self.assertIn("-XX:+UseG1GC", f("-XX:+UseStringDeduplication"))

    def test_perfil_de_outro_launcher(self):
        """"values" no lugar de "value": o re.sub recebia None e o jogo não abria."""
        lay = mojang.layout_minecraft()
        art = {"path": "a/b.jar", "url": "https://x/b.jar", "sha1": "1", "size": 2}
        escrever(mojang.version_json_path("Outro", lay), json.dumps({
            "id": "Outro", "mainClass": "x.Main", "inheritsFrom": None, "assetIndex": {"id": "1"},
            "arguments": {
                "GAME": [{"values": ["--username"]}, {"values": ["${auth_player_name}"]},
                         {"values": ["--demo"], "rules": [{"action": "allow",
                                                           "features": {"is_demo_user": True}}]},
                         {"rules": [{"action": "allow"}]}, {"value": None}],
                "JVM": [{"values": ["-cp", "${classpath}"]}, "-Da=${launcher_name}"]},
            "libraries": [{"name": "a:b:1", "artifact": art, "classifies": None, "url": None}]}))
        v = mojang.resolve_version("Outro", NADA, lay)
        self.assertEqual(mojang.library_entries(v, lay)[0][0], "https://x/b.jar")
        cfg = instances.create("Outro", "Outro", "vanilla", 2048, source="minecraft", version_id="Outro")
        cmd = launch.build_command(cfg, v, mojang.library_entries(v, lay), "java",
                                   {"type": "offline", "name": "Ana", "uuid": "u", "token": "0"})
        self.assertEqual(cmd[cmd.index("x.Main"):], ["x.Main", "--username", "Ana"])
        self.assertIn("a/b.jar", cmd[cmd.index("-cp") + 1])
        self.assertIn("-Da=" + util.APP_NAME, cmd)

    def test_certificados_sem_os_do_windows(self):
        import ssl
        with mock.patch.object(ssl.SSLContext, "load_default_certs", lambda *a, **k: None):
            ctx = util.ssl_context()
        self.assertGreater(ctx.cert_store_stats()["x509_ca"], 100)
        self.assertEqual((ctx.verify_mode, ctx.check_hostname), (ssl.CERT_REQUIRED, True))

    def test_fabric_estragado_e_reinstalado(self):
        c = instances.create("Fab", "1.21", "fabric", 2048)
        instances.update("Fab", version_id="fabric-x")
        c = instances.get("Fab")
        with mock.patch.object(launch.fabric, "install", lambda mc, p: "novo"), \
                mock.patch.object(launch.mojang, "version_json_path",
                                  lambda v, la: escrever(os.path.join(TMP, "fab.json"), "{cortado")):
            try:
                launch.prepare(c, NADA)
            except Exception:
                pass                      # sem internet para o resto
        self.assertEqual(instances.get("Fab")["version_id"], "novo")

    @unittest.skipUnless(os.name == "nt", "página de código do Windows")
    def test_caminho_fora_da_pagina_de_codigo(self):
        base = os.path.join(TMP, "日本🎮")
        self.assertEqual(launch.ansi_path(os.path.join(base, "natives"),
                                          os.path.join(base, ".minecraft")), "..\\natives")
        self.assertEqual(launch.ansi_path(TMP, base), TMP)


if __name__ == "__main__":
    unittest.main()
