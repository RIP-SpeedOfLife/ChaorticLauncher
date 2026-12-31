"""Telas de servidor: salvar não desfaz o que outra aba mudou, editores preservam o arquivo."""
import os
import threading
import unittest
from unittest import mock

from base import escrever, ler, pasta
from telas import app, avisos, espera, respostas, roda, textos
from core import i18n, nbt, server
from ui import nbt_view, network_ui, servers


def criar(nome, props="server-port=25565\nwhite-list=false\nmotd=Oi\n", **k):
    os.makedirs(server.server_dir(nome), exist_ok=True)
    c = {"name": nome, "kind": "paper", "mc_version": "1.21.4", "ram_mb": 4096, **k}
    server.save(c)
    escrever(os.path.join(server.server_dir(nome), "server.properties"), props)
    return c


class Ligado:
    def __init__(self, **net):
        self.net, self.players, self.ready = net, set(), True
        self.lines, self.listeners = [], []

    def alive(self):
        return True


class Servidor(unittest.TestCase):
    def setUp(self):
        self.app = app()
        self.cfg = criar("Casa")
        self.pg = self.app.pages["ServersPage"]
        self.pg.open("Casa")
        self.v = self.pg.view

    def tearDown(self):
        self.app.servers.clear()
        self.pg.back()

    def props(self):
        return server.read_properties("Casa")

    def test_salvar_nao_desfaz_a_aba_rede(self):
        server.write_properties("Casa", {"white-list": "true", "server-port": "25590"})
        e = self.v.fields["motd"][1]
        e.delete(0, "end")
        e.insert(0, "Novo")
        self.v._save_settings()
        p = self.props()
        self.assertEqual((p["white-list"], p["server-port"], p["motd"]), ("true", "25590", "Novo"))
        self.assertEqual(server.get("Casa")["ram_mb"], 4096)

    def test_entrar_na_aba_mostra_o_atual_sem_perder_o_digitado(self):
        e = self.v.fields["motd"][1]
        e.delete(0, "end")
        e.insert(0, "Digitando")
        server.write_properties("Casa", {"server-port": "25591", "motd": "Outro"})
        self.v._load_settings()
        self.assertEqual(self.v.fields["server-port"][1].get(), "25591")
        self.assertEqual(e.get(), "Digitando")

    def test_porta_invalida(self):
        e = self.v.fields["server-port"][1]
        e.delete(0, "end")
        e.insert(0, "99999")
        self.v._save_settings()
        self.assertEqual(self.props()["server-port"], "25565")
        self.assertEqual(avisos[-1][1], "Porta")

    def test_endereco_do_tunel(self):
        net = self.v.net
        for texto, fica in (("abc.joinmc.link", "abc.joinmc.link"),
                            (network_ui.network.make_code("x", "h.gg:1234"), "h.gg:1234"),
                            ("CHAOS-W10", "h.gg:1234"), ("", "")):
            net.t_addr.delete(0, "end")
            net.t_addr.insert(0, texto)
            net._save_addr()
            self.assertEqual(server.get("Casa").get("tunnel_addr"), fica)

    def test_modo_so_vale_depois_de_reiniciar(self):
        self.app.servers["Casa"] = Ligado(mode="open")
        self.v.cfg["net_mode"] = "tunnel"
        self.v.net.refresh()
        t = self.v.net.p_info.cget("text")
        self.assertNotIn("fechada para fora", t)
        self.assertIn("reinicie", t)

    def test_nbt_nao_salva_com_o_servidor_ligado(self):
        p = os.path.join(server.server_dir("Casa"), "world", "level.dat")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(nbt.dumps(nbt.Tag(nbt.COMPOUND, {"a": nbt.Tag(nbt.INT, 1)})))
        with mock.patch.object(servers, "NbtEditor", wraps=servers.NbtEditor) as ed:
            self.v._open_level()
        w = [x for x in self.v.winfo_children() if isinstance(x, nbt_view.NbtEditor)][-1]
        self.assertTrue(ed.called)
        w.root_tag.value["a"].value = 2
        self.app.servers["Casa"] = Ligado()
        w.save()
        self.assertEqual(nbt.load(p)[0].get("a").value, 1)
        self.app.servers.clear()
        os.utime(p, (1, 1))                 # o servidor salvou nesse meio-tempo
        respostas["Salvar"] = False
        w.save()
        self.assertEqual(nbt.load(p)[0].get("a").value, 1)
        respostas["Salvar"] = True
        w.save()
        self.assertEqual(nbt.load(p)[0].get("a").value, 2)
        w.destroy()

    def test_plugin_removido_e_travado(self):
        d = server.addons_dir(self.cfg)
        escrever(os.path.join(d, "p.jar"), "x")
        with mock.patch.object(server, "remove_addon", side_effect=PermissionError("travado")):
            self.v._remove_addon("p.jar")
        self.assertIn("travado", avisos[-1][2])
        self.v._remove_addon("p.jar")
        self.assertEqual(os.listdir(d), [])

    def test_lista_de_versoes_do_tipo_escolhido(self):
        solta = threading.Event()

        def versoes(kind, snaps):
            if kind == "paper":
                solta.wait(10)
            return [kind]
        with mock.patch.object(server, "game_versions", versoes):
            d = servers.CreateServerDialog(self.app, self.pg)
            d.kind.set(server.KINDS["fabric"])
            d._load_versions()
            solta.set()
            roda(lambda: d.version.get() == "fabric")
            espera(.2)
            self.assertEqual(d.version.get(), "fabric")
        self.app.busy = True
        d.create()
        self.app.busy = False
        self.assertTrue(d.winfo_exists())
        d.destroy()


class Editores(unittest.TestCase):
    def setUp(self):
        self.app = app()

    def test_codificacao_e_fim_de_linha_ficam(self):
        d = pasta("txt")
        for nome, texto, enc in (("a.properties", "motd=Olá\r\nx=1\r\n", "cp1252"),
                                 ("b.properties", "motd=Olá 日本\nx=1\n", "utf-8")):
            p = escrever(os.path.join(d, nome), texto, enc)
            w = servers.TextEditor(self.app, p)
            w.text.insert("1.0", "#")
            w.save()
            w.text.insert("1.0", "#")
            w.save()
            self.assertEqual(ler(p, enc), "##" + texto)
            self.assertEqual(ler(p + ".bak", enc), texto)
            w.destroy()

    def test_conteudo_nunca_e_traduzido(self):
        import tkinter
        velho = tkinter.Text.insert
        try:
            i18n._installed = False
            with mock.patch.object(i18n, "configured_lang", lambda: "en"):
                i18n.install()
            texto = "Salvar\nExcluir\n# Porta\nPronto"
            p = escrever(os.path.join(pasta("en"), "x.cfg"), texto)
            w = servers.TextEditor(self.app, p)
            self.assertEqual(w.text.get("1.0", "end-1c"), texto)
            w.save()
            self.assertEqual(ler(p), texto)
            w.destroy()
            t = tkinter.Text(self.app)
            t.insert("end", "Salvar")
            self.assertEqual(t.get("1.0", "end-1c"), "Save")     # textos do launcher, sim
            t.destroy()
        finally:
            i18n.load("pt")
            tkinter.Text.insert = velho

    def test_valores_nbt(self):
        self.assertEqual(nbt.parse_value(nbt.STRING, " [Admin] "), " [Admin] ")
        self.assertEqual(nbt.parse_value(nbt.INT, " 5 "), 5)
        for t, v in ((nbt.FLOAT, "1e50"), (nbt.STRING, "a" * 70000), (nbt.INT, "x")):
            with self.assertRaises(ValueError):
                nbt.parse_value(t, v)

    def test_jogador_com_tipos_estranhos(self):
        def tag(t, v):
            return nbt.Tag(t, v)
        p = os.path.join(pasta("jog"), "a.dat")
        raiz = tag(nbt.COMPOUND, {"Health": tag(nbt.STRING, "a"), "Pos": tag(nbt.INT, 3),
                                  "Inventory": tag(nbt.LIST, [tag(nbt.INT, 1)]),
                                  "XpP": tag(nbt.STRING, "b")})
        with open(p, "wb") as f:
            f.write(nbt.dumps(raiz))
        w = nbt_view.PlayerWindow(self.app, p, "Ana")
        self.assertIn("Ana", textos(w))
        w.destroy()


if __name__ == "__main__":
    unittest.main()
