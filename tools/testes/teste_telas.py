"""Telas: cada tarefa fica com a instância em que começou, fechar pergunta e nada some calado."""
import os
import threading
import unittest
from unittest import mock

from base import jar, jars
from telas import app, avisos, espera, respostas, roda, textos
from core import auth, fabric, instances, launch, modmanager as mm, modrinth, server
from ui import modmanager as um

fabric.game_versions = lambda *a: ["1.21.4", "1.21"]


class Processo:
    def __init__(self, vivo=True):
        self.code = None if vivo else 0

    def poll(self):
        return self.code

    def wait(self, *a):
        return self.code


def nova(nome, *mods, loader="fabric"):
    if not instances.get(nome):
        instances.create(nome, "1.21", loader, 2048)
    d = instances.mods_dir(nome)
    for m in mods:
        jar(os.path.join(d, m + ".jar"), m)
    return d


class Principal(unittest.TestCase):
    def setUp(self):
        self.app = app()

    def tearDown(self):
        roda(lambda: not self.app.busy)
        self.app.running.clear()

    def test_horizon_novo_oferece_a_copia(self):
        from core import horizon
        from core import util
        instances.create("Conta", "1.21", "fabric", 2048, shared_dir=util.minecraft_dir())
        auth.add_offline("Teste")
        jogou = []

        def copia(nome, worlds):
            return instances.create("Conta H", "1.21", "fabric", 2048)
        with mock.patch.object(launch, "launch", mock.Mock(side_effect=horizon.NoSession("motivo"))), \
                mock.patch.object(instances, "through_horizon", copia):
            original = self.app.play

            def play(cfg, checked=False, offline=False):
                jogou.append(cfg["name"] + (" offline" if offline else ""))
                if jogou[-1] == "Conta":
                    original(cfg, checked=True)
            with mock.patch.object(self.app, "play", play):
                respostas["Conta Microsoft"] = None
                self.app.play(instances.get("Conta"))
                roda(lambda: any(a[1] == "Conta Microsoft" for a in avisos))
                roda(lambda: not self.app.busy)
                self.assertEqual(jogou, ["Conta"])
                respostas["Conta Microsoft"] = False
                self.app.play(instances.get("Conta"))
                roda(lambda: "Conta offline" in jogou)
                roda(lambda: not self.app.busy)
                respostas["Conta Microsoft"] = True
                self.app.play(instances.get("Conta"))
                roda(lambda: "Conta H" in jogou)
        self.assertFalse([a for a in avisos if a[0] == "showerror"])

    def test_a_propria_instancia_abre_pelo_horizon(self):
        from core import horizon
        nova("Minha")
        auth.add_offline("Teste")
        abriu = []

        def joga(h, *a, **k):
            abriu.append(h)
            return Processo()
        with mock.patch.object(launch, "launch", mock.Mock(side_effect=horizon.NoSession("motivo"))), \
                mock.patch.object(instances, "link_horizon", lambda n: "Minha (Chaortic)"), \
                mock.patch.object(horizon, "set_java_options", lambda *a: None), \
                mock.patch.object(horizon, "play", joga):
            self.app.play(instances.get("Minha"), checked=True)
            roda(lambda: abriu)
            roda(lambda: not self.app.busy)
        self.assertEqual(abriu, ["Minha (Chaortic)"])
        self.assertIn("Minha", self.app.running)          # um card só
        self.assertFalse([a for a in avisos if a[0] == "showerror"])

    def test_pergunta_a_pasta_uma_vez(self):
        from core import util
        d = os.path.join(util.minecraft_dir(), "versions", "TLx")
        os.makedirs(os.path.join(d, "saves", "Mundo"))
        instances.create("DoTL", "26.3", source="minecraft", version_id="TLx",
                         shared_dir=util.minecraft_dir())
        self.app._ask_folders()
        self.assertEqual(avisos[-1][1], "Pasta das instâncias")
        self.assertIn("DoTL", avisos[-1][2])
        self.assertEqual(instances.game_dir("DoTL"), d)
        n = len(avisos)
        self.app._ask_folders()
        self.assertEqual(len(avisos), n)

    def test_sem_autenticar_pergunta_se_entra_offline(self):
        nova("SemRede")
        escrever = {"selected": "u", "accounts": [{"type": "msa", "name": "Ana", "uuid": "u"}]}
        auth.save(escrever)
        self.addCleanup(auth.save, {"selected": None, "accounts": []})
        abriu = []

        def abre(cfg, progress, on_exit, on_output, offline=False):
            abriu.append(auth.for_game(auth.selected(), offline))
            return Processo()
        with mock.patch.object(launch, "launch", abre):
            respostas["Conta Microsoft"] = False
            self.app.play(instances.get("SemRede"), checked=True)
            roda(lambda: avisos and not self.app.busy)
            self.assertIn("Não foi possível autenticar.", avisos[-1][2])
            self.assertEqual(abriu, [])
            respostas["Conta Microsoft"] = True
            self.app.play(instances.get("SemRede"), checked=True)
            roda(lambda: abriu)
        self.assertEqual(abriu[0], {"type": "offline", "name": "Ana", "uuid": "u", "token": "0"})

    def test_editar_vale_na_barra_e_ram_nao_encolhe(self):
        import main
        nova("Edit")
        instances.update("Edit", ram_mb=6144)
        self.app.show("MinecraftPage")
        for _ in range(2):
            d = main.EditInstanceDialog(self.app, self.app.pages["InstancesPage"],
                                        instances.get("Edit"))
            d.fs.select()
            d.save()
        self.assertEqual(instances.get("Edit")["ram_mb"], 6144)
        self.assertTrue(instances.get("Edit")["fullscreen"])
        self.assertEqual([c["fullscreen"] for c in instances.list_instances()
                          if c["name"] == "Edit"], [True])

    def test_nao_exclui_nem_renomeia_com_o_jogo_aberto(self):
        import main
        nova("Aberta")
        self.app.running["Aberta"] = Processo()
        d = main.EditInstanceDialog(self.app, self.app.pages["InstancesPage"],
                                    instances.get("Aberta"))
        d.delete()
        d.name.delete(0, "end")
        d.name.insert(0, "Outra")
        d.save()
        d.destroy()
        self.assertIsNotNone(instances.get("Aberta"))
        self.assertEqual([a[2] for a in avisos], ["Feche o jogo primeiro."] * 2)

    def test_jogar_instancia_excluida(self):
        nova("Foi")
        velha = instances.get("Foi")
        auth.add_offline("Tester")
        instances.delete("Foi")
        with mock.patch.object(launch, "launch", side_effect=AssertionError):
            self.app.play(velha)
        self.assertIsNone(instances.get("Foi"))
        self.assertIn("não existe mais", avisos[-1][2])

    def test_jogo_que_fecha_na_hora_nao_fica_rodando(self):
        nova("Rapida")
        auth.add_offline("Tester")

        def abre(cfg, account, progress, on_exit=None, *a, **k):
            return Processo(vivo=False)
        with mock.patch.object(launch, "launch", abre):
            self.app.play(instances.get("Rapida"))
            roda(lambda: not self.app.busy)
        self.assertNotIn("Rapida", self.app.running)

    def test_criar_com_tarefa_rodando_nao_perde_o_que_foi_preenchido(self):
        import main
        solta = threading.Event()
        self.assertTrue(self.app.task(lambda: solta.wait(10)))
        self.assertFalse(self.app.task(lambda: None))
        d = main.NewInstanceDialog(self.app, self.app.pages["InstancesPage"])
        try:
            d.version.set("1.21")
            d.name.delete(0, "end")
            d.name.insert(0, "Preenchida")
            d.fps.select()
            d.create()
            self.assertTrue(d.winfo_exists())
            self.assertIsNone(instances.get("Preenchida"))
        finally:
            solta.set()
            d.destroy()

    def test_cancelar_fechamento(self):
        for prep, titulo in ((lambda: self.app.running.update(X=Processo()), "Jogo aberto"),
                             (lambda: setattr(self.app, "busy", True), "Tarefa em andamento")):
            prep()
            respostas[titulo] = False
            self.app.restart_after_close = True
            self.app.on_close()
            self.assertFalse(self.app.restart_after_close)
            self.assertFalse(self.app.closing)
            self.assertEqual(avisos[-1][1], titulo)
            self.app.running.clear()
            self.app.busy = False

    def test_servidor_ligando_nao_fica_orfao(self):
        parado = []

        class Rodando:
            finished = threading.Event()
            port_map = None

            def __init__(self):
                self.vivo, self.listeners = True, []

            def alive(self):
                return self.vivo

            def stop(self):
                self.vivo = False
                self.finished.set()
                parado.append(1)
                return True
        solta = threading.Event()

        def liga(cfg, progress):
            solta.wait(10)
            return Rodando()
        with mock.patch.object(server, "start", liga), \
                mock.patch.object(self.app, "destroy") as fim:
            self.app.start_server({"name": "Orfao"})
            self.app.on_close()           # aceita fechar com a tarefa em andamento
            solta.set()
            roda(lambda: fim.called)
        self.assertEqual(parado, [1])
        self.app.closing = False
        self.app.servers.clear()


class Mods(unittest.TestCase):
    def setUp(self):
        self.app = app()
        self.rede = [mock.patch.object(mm, "identify", lambda m: m),
                     mock.patch.object(mm, "check_updates", lambda *a: {})]
        [p.start() for p in self.rede]
        for n in ("AAA", "BBB"):
            if instances.get(n):
                instances.delete(n)
        self.a, self.b = nova("AAA", "da-a"), nova("BBB", "da-b")
        self.pg = self.app.pages.get("ModsPage") or self.app.show("ModsPage") or \
            self.app.pages["ModsPage"]
        self.pg.select_instance("AAA")
        self.pg.view("mods")

    def tearDown(self):
        roda(lambda: not self.app.busy)
        [p.stop() for p in self.rede]

    def troca_para(self, nome):
        self.pg.inst.set(nome)
        self.pg.reload()

    def test_trocar_versao_e_da_instancia_conferida(self):
        solta = threading.Event()
        self.pg.view("versao")
        v = self.pg.views["versao"]
        roda(lambda: v.target.get() == "1.21.4")

        def confere(mods, *a):
            solta.wait(10)
            return [(m, {}) for m in mods], [], []
        with mock.patch.object(mm, "version_check", confere):
            v.check()
            self.troca_para("BBB")
            solta.set()
            roda(lambda: not self.app.busy)
        self.assertIsNone(v.result)
        self.assertEqual(v.go.cget("state"), "disabled")

    def test_dependencias_vao_para_a_instancia_do_pedido(self):
        foi, solta = [], threading.Event()

        def instala(dep, mc, loader, d, p):
            solta.wait(10)
            foi.append(d)
            return []
        with mock.patch.object(mm, "install_missing", instala):
            self.pg.install_deps(["x", "y"])
            self.troca_para("BBB")
            solta.set()
            roda(lambda: not self.app.busy)
        self.assertEqual(foi, [self.a, self.a])

    def test_procura_de_atualizacoes_sobrevive_a_ligar_e_trocar(self):
        solta = threading.Event()

        def identifica(mods):
            solta.wait(10)
            for m in mods:
                m["sha1"] = m["title"] = "T-" + m["id"]
        with mock.patch.object(mm, "identify", identifica):
            self.pg.reload()
            self.pg.toggle(self.pg.mods[0], False)
            solta.set()
            roda(lambda: self.pg.ident_done)
            self.assertEqual(self.pg.mods[0]["title"], "T-da-a")
            self.assertFalse(self.pg.mods[0]["enabled"])
            solta.clear()
            self.pg.reload()
            self.troca_para("BBB")
            solta.set()
            roda(lambda: self.pg.ident_done)
        self.assertEqual([m["id"] for m in self.pg.mods], ["da-b"])

    def test_sem_internet_diz(self):
        with mock.patch.object(mm, "identify", side_effect=OSError), \
                mock.patch.object(modrinth, "search", side_effect=OSError):
            self.pg.reload()
            self.pg.view("upd")
            self.pg.view("loja")
            loja = self.pg.views["loja"]
            loja.search()
            roda(lambda: self.pg.ident_done and "Sem conexão" in loja.info.cget("text"))
            self.pg.view("upd")
        self.assertIn("Sem conexão", self.pg.views["upd"].lbl.cget("text"))

    def test_loja_mostra_so_a_ultima_busca_e_pagina_certo(self):
        loja, pedidos, solta = self.pg.views["loja"], [], threading.Event()

        def busca(q, mc, lo, kind, n, idx, cat, off):
            if q == "lento":
                solta.wait(10)
            pedidos.append((q, off))
            return [{"project_id": f"{q}{off + i}", "slug": "s", "title": q, "description": ""}
                    for i in range(3)]
        with mock.patch.object(modrinth, "search", busca):
            loja.on_show()
            for q in ("lento", "novo"):
                loja.q.delete(0, "end")
                loja.q.insert(0, q)
                loja.search()
            solta.set()
            roda(lambda: {"lento", "novo"} <= {q for q, _o in pedidos} and loja.hits)
            espera(.2)
            self.assertEqual({h["title"] for h in loja.hits}, {"novo"})
            with mock.patch.object(loja, "_installed", lambda: {"novo0": 1, "novo3": 1}):
                loja.hide.select()
                loja.search()
                roda(lambda: len(loja.hits) == 2)
                loja.search(more=True)
                roda(lambda: len(loja.hits) == 4)
            loja.hide.deselect()
        self.assertEqual(pedidos[-2:], [("novo", 0), ("novo", 3)])

    def test_loja_de_instancia_vanilla(self):
        nova("Pura", loader="vanilla")
        self.pg.select_instance("Pura")
        with mock.patch.object(modrinth, "search", side_effect=AssertionError):
            self.pg.view("loja")
            self.pg.views["loja"].search()
        self.assertIn("não usa mods", self.pg.views["loja"].info.cget("text"))

    def test_busca_do_mod_quebrado(self):
        nova("AAA", "m0", "m1", "m2")
        nova("BBB", "m0")
        self.pg.reload()
        self.pg.views["mods"]._bisect()
        w = self.pg.bisect
        self.pg.views["mods"]._bisect()               # segunda vez: a mesma janela
        self.assertIs(self.pg.bisect, w)
        self.troca_para("BBB")
        while not w.finished:
            w._answer("m0.jar" in jars(self.a))
        w.destroy()
        self.assertEqual(jars(self.a), ["da-a.jar", "m0.jar.disabled", "m1.jar", "m2.jar"])
        self.assertEqual(jars(self.b), ["da-b.jar", "m0.jar"])

    def test_busca_interrompida_e_desfeita(self):
        nova("AAA", "m0", "m1", "m2")
        antes = jars(self.a)
        b = mm.Bisect(self.a)
        b.next()
        self.assertNotEqual(jars(self.a), antes)
        self.pg.reload()                              # como abrir o launcher de novo
        roda(lambda: jars(self.a) == antes)
        self.assertFalse(mm.bisect_pending(self.a))
        self.pg.views["mods"]._bisect()               # launcher fechado com a janela aberta
        self.assertNotEqual(jars(self.a), antes)
        self.pg.bisect.destroy()
        self.assertEqual(jars(self.a), antes)

    def test_arquivo_em_uso_avisa(self):
        with mock.patch.object(mm, "set_enabled", side_effect=PermissionError):
            self.pg.toggle(self.pg.mods[0], False)
        self.assertIn("da-a", avisos[-1][2])
        with mock.patch.object(mm, "uninstall", side_effect=PermissionError):
            self.pg.uninstall_many(self.pg.mods)
        self.assertIn("da-a", avisos[-1][2])
        self.assertTrue(textos(self.pg.views["mods"].list))

    def test_dizer_nao_devolve_o_botao(self):
        jar(os.path.join(self.a, "usa.jar"), "usa", depends={"da-a": "*"})
        self.pg.reload()
        respostas["Outros mods precisam dele"] = None
        alvo = next(m for m in self.pg.mods if m["id"] == "da-a")
        with mock.patch.object(self.pg.views["mods"], "render") as r:
            self.pg.toggle(alvo, False)
        self.assertTrue(r.called)
        self.assertEqual(jars(self.a), ["da-a.jar", "usa.jar"])
        respostas["Outros mods precisam dele"] = False      # só ele, mesmo que quebre
        self.pg.toggle(alvo, False)
        self.assertEqual(jars(self.a), ["da-a.jar.disabled", "usa.jar"])
        self.pg.undo()
        respostas["Outros mods precisam dele"] = True
        self.pg.toggle_many([m for m in self.pg.mods if m["id"] == "da-a"], False)
        self.assertEqual(jars(self.a), ["da-a.jar.disabled", "usa.jar.disabled"])


if __name__ == "__main__":
    unittest.main()
