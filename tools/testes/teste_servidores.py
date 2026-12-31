"""Servidores: ligar/parar, porta do roteador, propriedades, convites e modo vanilla do Paper."""
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from base import NADA, escrever, ler, na_lixeira
from core import nbt, network, paperconf, server, util

SERVIDOR = """import sys, time
print('Done (1s)! For help', flush=True)
for l in sys.stdin:
    if l.strip() == 'stop':
        for i in range(%d):
            time.sleep(.5); print('Saving chunks', flush=True)
        if %d: time.sleep(60)
        break
"""


def ligado(salvando=0, trava=0):
    p = subprocess.Popen([sys.executable, "-I", "-c", SERVIDOR % (salvando, trava)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, creationflags=0x08000000 if os.name == "nt" else 0)
    r = server.Running("S", p)
    limite = time.time() + 10
    while not r.ready and time.time() < limite:
        time.sleep(.05)
    return r


def criar(nome, **k):
    os.makedirs(server.server_dir(nome), exist_ok=True)
    c = {"name": nome, "kind": "paper", "mc_version": "1.21.4", "ram_mb": 1024, **k}
    server.save(c)
    return c


class Parar(unittest.TestCase):
    def test_espera_o_mundo_ser_salvo(self):
        r = ligado(salvando=5)            # demora mais que o limite de inatividade
        self.assertTrue(r.stop(timeout=2))
        self.assertEqual(r.proc.returncode, 0)

    def test_travado_nao_e_morto_sem_perguntar(self):
        r = ligado(trava=1)
        self.assertFalse(r.stop(timeout=2))
        self.assertTrue(r.alive())
        r.kill()
        self.assertFalse(r.alive())

    def test_porta_do_roteador_fecha_depois_de_abrir(self):
        log = []

        def abrir(*a):
            time.sleep(.4)
            log.append("abriu")

        def fechar(*a):
            time.sleep(.2)
            log.append("fechou")
            return True
        with mock.patch.object(network, "upnp_open", abrir), \
                mock.patch.object(network, "upnp_close", fechar):
            r = ligado()
            r.port_map = server.PortMap(r, 25565, "x")
            r.listeners.append(lambda linha: r.port_map.close() if linha is None else None)
            self.assertTrue(r.stop())     # quem fecha o launcher espera por isto
        self.assertEqual(log, ["abriu", "fechou"])

    def test_prazo_da_porta(self):
        pedidos = []
        with mock.patch.object(network, "_soap", lambda a, args: pedidos.append(dict(args))), \
                mock.patch.object(network, "public_ip", lambda: "203.0.113.9"), \
                mock.patch.object(network, "lan_ip", lambda: "127.0.0.1"):
            network.upnp_open(25565)
        self.assertGreater(pedidos[0]["NewLeaseDuration"], 0)


class Arquivos(unittest.TestCase):
    def test_config_de_formato_errado(self):
        for i, ruim in enumerate(("[1]", "5", "{}", '{"kind": "x", "mc_version": "1"}', "lixo")):
            escrever(os.path.join(server.SERVERS, f"ruim{i}", server.CFG_NAME), ruim)
        criar("Bom")
        self.assertEqual([c["name"] for c in server.list_servers()], ["Bom"])

    def test_propriedades_em_latin1(self):
        criar("L1")
        p = os.path.join(server.server_dir("L1"), "server.properties")
        escrever(p, "#c\nmotd=Olá\nserver-port=25565\n", "latin-1")
        self.assertEqual(server.read_properties("L1")["motd"], "Olá")
        server.write_properties("L1", {"server-port": "25570"})
        self.assertEqual(ler(p, "latin-1").split(), ["#c", "motd=Olá", "server-port=25570"])

    def test_nome_com_colchetes_tem_jogadores(self):
        c = criar("Casa [1]")
        escrever(os.path.join(server.server_dir("Casa [1]"), "world", "playerdata", "x.dat"), "")
        self.assertEqual(len(server.player_files(server.world_dir(c))), 1)

    def test_plugins_removidos_ficam_na_lixeira(self):
        c = criar("Plug")
        for _ in range(2):
            escrever(os.path.join(server.addons_dir(c), "p.jar"), "x")
            server.remove_addon(c, "p.jar")
        self.assertEqual(na_lixeira().count("p.jar"), 2)

    def test_excluir_vai_para_a_lixeira(self):
        criar("Vai")
        escrever(os.path.join(server.server_dir("Vai"), "world", "level.dat"), "mundo")
        d = server.delete("Vai")
        self.assertEqual(ler(os.path.join(d, "world", "level.dat")), "mundo")


class Portas(unittest.TestCase):
    def test_validas(self):
        for p, ok in ((25565, 1), ("1024", 1), (65535, 1), (99999, 0), (0, 0), ("abc", 0),
                      ("²", 0), ("", 0)):
            self.assertEqual(server.valid_port(p), bool(ok), p)
        for p in (99999, "abc", -1):
            self.assertFalse(server.port_free(p))

    def test_ocupada_so_neste_pc(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.assertFalse(server.port_free(s.getsockname()[1]))

    def test_ligar_com_porta_errada_explica(self):
        c = criar("Porta")
        server.accept_eula("Porta")
        server.write_properties("Porta", {"server-port": "99999"})
        with self.assertRaisesRegex(RuntimeError, "não é válida"):
            server.start(c, NADA)


class Convites(unittest.TestCase):
    def test_codigos_e_enderecos(self):
        ok = network.parse_code(network.make_code("Casa", "abc.joinmc.link:1234"))
        self.assertEqual(ok, {"name": "Casa", "host": "abc.joinmc.link", "port": 1234})
        self.assertEqual(network.parse_code("[::1]:25570")["host"], "::1")
        self.assertEqual(network.parse_code("10.0.0.2")["port"], 25565)
        for ruim in ("", None, ":25565", "-", "CHAOS-", "CHAOS-!!", "CHAOS-W10", "a b", "x:0",
                     "x:99999", "CHAOS-eyJuIjoieCIsImEiOjV9"):
            with self.assertRaises(ValueError, msg=ruim):
                network.parse_code(ruim)

    def test_enderecos_do_proprio_playit_nao_sao_tunel(self):
        f = network.ADDR_RE.findall
        self.assertEqual(f("api.playit.gg www.playit.gg https://playit.gg/claim/x"), [])
        self.assertEqual(f("tunnel casa-azul.gl.joinmc.link => x.gl.at.ply.gg:51234"),
                         ["casa-azul.gl.joinmc.link", "x.gl.at.ply.gg:51234"])

    def test_registro_srv(self):
        import struct
        q = b"\x0a_minecraft\x04_tcp\x01a\x02gg\x00"
        data = (struct.pack(">HHHHHH", 7, 0x8180, 1, 1, 0, 0) + q + b"\0\x21\0\1" + b"\xc0\x0c" +
                struct.pack(">HHIH", 33, 1, 60, 12) + struct.pack(">HHH", 0, 5, 1234) +
                b"\x03srv\xc0\x1c")
        self.assertEqual(network._srv_answers(data, 7), [(0, -5, "srv.a.gg", 1234)])
        nome = "_srv_windows" if util.os_name() == "windows" else "_srv_resolv"
        with mock.patch.object(network, nome, lambda n: [(0, -5, "srv.a.gg.", 1234)]):
            self.assertEqual(network.resolve_srv("a.gg", 25565), ("srv.a.gg", 1234))
            self.assertEqual(network.resolve_srv("a.gg", 25570), ("a.gg", 25570))
            self.assertEqual(network.resolve_srv("10.0.0.1", 25565), ("10.0.0.1", 25565))

    def test_lista_estragada_nao_e_trocada(self):
        d = os.path.join(server.SERVERS, "jogo")
        p = escrever(os.path.join(d, "servers.dat"), "lixo")
        with self.assertRaisesRegex(ValueError, "servers.dat"):
            network.add_to_server_list(d, "Casa", "a:1")
        self.assertEqual(ler(p), "lixo")
        os.remove(p)
        network.add_to_server_list(d, "Casa", "a:1")
        self.assertEqual(nbt.load(p)[0].type, nbt.COMPOUND)


SPIGOT = """# meu comentário
settings:
  debug: false
world-settings:
  default:
    max-tnt-per-tick: 100
    hopper-amount: 1
    mob-spawn-range: 6
    entity-activation-range:
      animals: 32
      monsters: 32
      tick-inactive-villagers: true
    ticks-per:
      hopper-transfer: 8
      hopper-check: 1
  world_nether:
    max-tnt-per-tick: 5
    view-distance: 4
"""


class Paper(unittest.TestCase):
    def setUp(self):
        self.root = server.server_dir("P")
        escrever(os.path.join(self.root, "config", "paper-global.yml"), "_version: 30\n")
        escrever(os.path.join(self.root, "config", "paper-world-defaults.yml"), "_version: 31\n")
        self.sp = escrever(os.path.join(self.root, "spigot.yml"), SPIGOT)

    def test_vanilla_mexe_no_spigot_yml(self):
        self.assertFalse(paperconf.is_vanilla(self.root))
        self.assertTrue(paperconf.apply_vanilla(self.root))
        s = ler(self.sp)
        self.assertTrue(paperconf.is_vanilla(self.root))
        self.assertIn("animals: 0", s)
        self.assertNotIn("max-tnt-per-tick: 100", s)
        self.assertNotIn("max-tnt-per-tick: 5", s)
        for fica in ("# meu comentário", "mob-spawn-range: 6", "view-distance: 4"):
            self.assertIn(fica, s)

        def copias():
            return [x for x in os.listdir(os.path.join(self.root, "config")) if "backup" in x]
        self.assertEqual(ler(os.path.join(self.root, "config", copias()[0], "spigot.yml")), SPIGOT)
        antes = copias()
        paperconf.apply_vanilla(self.root)              # todo início de servidor passa aqui
        self.assertEqual(copias(), antes)
        time.sleep(1.1)
        paperconf.reset_defaults(self.root)
        self.assertNotIn("max-tnt-per-tick", ler(self.sp))
        self.assertIn("mob-spawn-range: 6", ler(self.sp))


if __name__ == "__main__":
    unittest.main()
