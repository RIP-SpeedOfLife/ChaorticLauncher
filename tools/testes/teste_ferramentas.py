"""Ferramentas da 2.2.0: Mundos, Laboratório, Oficina de mods e o desfazer da lista de mods."""
import glob
import gzip
import hashlib
import json
import os
import unittest
from unittest import mock

from telas import app, avisos, roda
from core import instances, lab, modmanager as mm, modproj, nbt, util, world as W
from core.nbt import Tag

C, L, S, I = nbt.COMPOUND, nbt.LIST, nbt.STRING, nbt.INT


def assina(p):
    return {f: hashlib.md5(open(f, "rb").read()).hexdigest()
            for f in glob.glob(p + "/**/*", recursive=True) if os.path.isfile(f)}


def lista(itens, tipo=nbt.COMPOUND):
    t = Tag(nbt.LIST, itens)
    if hasattr(t, "item_type"):
        t.item_type = tipo
    return t


def chunk(x, z, novo):
    """Seção com pedra na metade de baixo e ar em cima. novo: paleta da 26.3 (só texto)."""
    pal = [Tag(S, "minecraft:stone"), Tag(S, "minecraft:air")] if novo else \
        [Tag(C, {"Name": Tag(S, n)}) for n in ("minecraft:stone", "minecraft:air")]
    data = W.pack_longs([0] * 2048 + [1] * 2048, 4, False)
    s = {"Y": Tag(nbt.BYTE, 4), "block_states": Tag(C, {
        "palette": lista(pal, S if novo else C), "data": Tag(nbt.LONG_ARRAY, data)}),
        "biomes": Tag(C, {"palette": lista([Tag(S, "minecraft:plains")], S)})}
    return Tag(C, {"DataVersion": Tag(I, 4900 if novo else 3955), "xPos": Tag(I, x),
                   "zPos": Tag(I, z), "yPos": Tag(I, -4), "Status": Tag(S, "minecraft:full"),
                   "sections": lista([Tag(C, s)]), "block_entities": lista([])})


def mundo(nome, novo):
    c = instances.create(nome, "26.3" if novo else "1.21.1", "vanilla")
    p = os.path.join(instances.game_dir(c["name"]), "saves", "Teste")
    dim = os.path.join(p, "dimensions", "minecraft", "overworld") if novo else p
    r = W.Region(os.path.join(dim, "region", "r.0.0.mca"))
    for x in range(4):
        for z in range(4):
            r.set(x + z * 32, chunk(x, z, novo))
    r.save()
    import gzip as g
    root = Tag(C, {"Data": Tag(C, {"LevelName": Tag(S, "Teste"), "Difficulty": Tag(nbt.BYTE, 1),
                                   "DataVersion": Tag(I, 3955)})})
    with open(os.path.join(p, "level.dat"), "wb") as f:
        f.write(g.compress(nbt.dumps(root)))
    return p, W.dimensions(p)[0]["path"]


def conta(dim, nome, area=(0, 0, 3, 3)):
    n = 0
    for x in range(area[0], area[2] + 1):
        for z in range(area[1], area[3] + 1):
            got = W.chunk_file(dim, x, z)
            c = W.Chunk(got[0])
            pal, idx = c.blocks(4)
            ids = {i for i, s in enumerate(pal) if s[0] == nome}
            n += sum(v in ids for v in idx)
    return n


class Mundos(unittest.TestCase):
    def edita(self, novo):
        p, dim = mundo("Mundo novo" if novo else "Mundo velho", novo)
        antes = assina(p)
        self.assertEqual(conta(dim, "minecraft:stone"), 16 * 2048)
        n = W.replace_blocks(p, dim, (0, 0, 1, 1), "stone", "oak_stairs[facing=north]")
        self.assertEqual((n, conta(dim, "minecraft:oak_stairs")), (4 * 2048, 4 * 2048))
        W.undo(p)
        self.assertEqual(assina(p), antes)
        W.set_biome(p, dim, (0, 0, 0, 0), "cherry_grove")
        self.assertIn(b"cherry_grove", nbt.dumps(W.chunk_file(dim, 0, 0)[0]))
        W.undo(p)
        W.copy_chunks(dim, (0, 0, 1, 1), p, dim, (10, 10))
        self.assertEqual(W.Chunk(W.chunk_file(dim, 11, 11)[0]).pos(), (11, 11))
        W.undo(p)
        self.assertEqual(W.delete_chunks(p, dim, (0, 0, 1, 0)), 2)
        with self.assertRaises(W.WorldError):
            W.chunk_file(dim, 0, 0)
        W.undo(p)
        self.assertEqual(assina(p), antes)

    def test_editar_e_desfazer_1_21(self):
        self.edita(False)

    def test_editar_e_desfazer_26_3(self):
        self.edita(True)

    def test_guardar_numeros(self):
        for bits, spanning in ((4, False), (5, False), (5, True), (13, False), (13, True)):
            v = [(i * 7919) % (1 << bits) for i in range(4096)]
            self.assertEqual(W.unpack_longs(W.pack_longs(v, bits, spanning), 4096, bits, spanning),
                             v)


def grava(eventos, ns=60_000_000):
    p = os.path.join(util.DATA, "t.lab.gz")
    t = {"t": 10, "ns": ns, "tree": ["tick", ns, 1, [["levels", ns - 1000, 1, []]]],
         "n": {}, "ev": eventos, "cut": 0}
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"lab": 1, "mc": "26.3", "dim": "minecraft:overworld",
                            "center": [0, 64, 0], "radius": 0,
                            "chunks": {"minecraft:overworld": [[0, 0, 3], [1, 0, 2]]}}) + "\n")
        f.write(json.dumps(t) + "\n" + json.dumps(t)[:50])         # a última linha veio cortada
    return p


def ev(tipo, pos, nome="minecraft:stone", extra="", ns=0):
    return [tipo, 5, "minecraft:overworld", *pos, nome, ns, extra]


class Laboratorio(unittest.TestCase):
    def test_suspeitas(self):
        a, b = (1, 64, 1), (2, 64, 2)
        e = [ev("update", a) for _ in range(9)]
        e += [ev("set", a, extra="[powered=false] -> [powered=true]"),
              ev("set", a, extra="[powered=true] -> [powered=false]"),
              ev("set", b, extra="(no change)"), ev("event", b, extra="0 1 (failed)")]
        e += [ev("explosion", a, "minecraft:tnt", "blocks 0 rays_ns 900 entities_ns 50 power 4.0",
                 1000) for _ in range(6)]
        r = lab.Record(grava(e))
        self.assertEqual(len(r.ticks), 1)
        t = {f["title"]: f for f in lab.findings(r)}
        for quer in ("Ticks acima de 50 ms (lag)", "O mesmo bloco avisado várias vezes no mesmo tick",
                     "Blocos que mudam e voltam no mesmo tick", "Trocas de bloco que não mudaram nada",
                     "Eventos de bloco que falharam", "Explosões repetidas no mesmo ponto",
                     "Explosões que não quebraram nada", "Chunks lazy na área"):
            self.assertIn(quer, t)
        self.assertEqual(t["Eventos de bloco que falharam"]["pos"], b)
        self.assertIn("tick 10", lab.report(r))

    def test_relatorio_do_jogo(self):
        p = os.path.join(util.DATA, "profile-results-x.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("Time span: 1000 ms\nTick span: 20 ticks\n\n"
                    "[00] tick(20/1) - 100.00%/100.00%\n"
                    "[01] |   levels(20/1) - 80.00%/80.00%\n"
                    "[02] |   |   entities(40/2) - 50.00%/40.00%\n[01] |   rest(20/1) - 20.00%/20.00%\n")
        r = lab.Record(p)
        c = {" ".join(x[0]): x for x in r.costs()}
        self.assertAlmostEqual(c["tick levels entities"][2], 20e6)
        self.assertEqual(c["tick levels entities"][3], 2)
        self.assertAlmostEqual(c["tick levels"][1], 20e6)

    def test_arquivo_errado(self):
        p = os.path.join(util.DATA, "nada.txt")
        open(p, "w").close()
        with self.assertRaises(ValueError):
            lab.Record(p)

    def test_tela(self):
        a = app()
        a.show("LabPage")
        pg = a.pages["LabPage"]
        pg.load(grava([ev("update", (1, 64, 1))]))
        roda(lambda: pg.rec)
        for t in pg.TABS:
            pg.seg.set(t)
            pg._show()
            a.update()
        pg._select(0)
        roda(lambda: pg._job is None)


class Oficina(unittest.TestCase):
    def test_projeto_completo(self):
        p = modproj.create("Ção Legal 2", "Eu", "26.3")
        self.assertTrue(os.path.isfile(os.path.join(p, "gradle", "wrapper", "gradle-wrapper.jar")))
        for k in modproj.KINDS:
            f = modproj.add(p, k, f"Coisa {k}")
            self.assertTrue(os.path.isfile(f))
        with open(modproj.main_class(p)[0], encoding="utf-8") as f:
            code = f.read()
        self.assertEqual(code.count(".init();"), 4)           # o mixin não precisa ser ligado
        self.assertIn(modproj.MARK, code)
        for f in glob.glob(p + "/src/**/*.json", recursive=True):
            with open(f, encoding="utf-8") as h:
                json.load(h)
        with self.assertRaises(ValueError):
            modproj.add(p, "item", "Coisa item")
        with self.assertRaises(ValueError):
            modproj.create("Ção Legal 2", "Eu", "26.3")
        self.assertIn(p, [x["path"] for x in modproj.projects()])

    def test_nome_que_o_java_nao_aceita(self):
        p = modproj.create("New", "int", "26.3")
        self.assertIn(os.path.join("java", "int_", "new_"), modproj.main_class(p)[0])

    def test_erros_do_compilador(self):
        e = modproj.error_of(r"C:\a b\X.java:12: error: cannot find symbol")
        self.assertEqual(e[:2], (r"C:\a b\X.java", 12))
        self.assertTrue(e[3])
        self.assertIsNone(modproj.error_of("> Task :compileJava FAILED"))

    def test_editor_salva_ao_trocar(self):
        a = app()
        p = modproj.create("Editor", "", "26.3")
        a.show("ModdingPage")
        pg = a.pages["ModdingPage"]
        pg.open(modproj.info(p))
        main = pg.file
        pg.text.insert("end", "// olá\n")
        pg.edit(os.path.join(p, "gradle.properties"))
        with open(main, encoding="utf-8") as f:
            self.assertTrue(f.read().rstrip().endswith("// olá"))
        self.assertTrue(pg.close())


class DesfazerMods(unittest.TestCase):
    def test_desliga_desinstala_e_volta(self):
        from teste_novidades211 import jar
        a = app()
        c = instances.create("Volta", "1.21.1", "fabric")
        d = instances.mods_dir(c["name"])
        for m in ("aaa", "bbb"):
            jar(d, m)
        with mock.patch.object(mm, "identify", lambda m: m), \
                mock.patch.object(mm, "check_updates", lambda *k: {}):
            a.show("ModsPage")
            pg = a.pages["ModsPage"]
            pg.select_instance(c["name"])
            pg.view("mods")
            roda(lambda: pg.ident_done and len(pg.mods) == 2)
            jars = lambda: sorted(f for f in os.listdir(d) if ".jar" in f)
            pg.toggle(pg.mods[0], False)
            pg.uninstall(pg.mods[1])
            self.assertEqual(jars(), ["aaa.jar.disabled"])
            pg.undo()
            self.assertEqual(jars(), ["aaa.jar.disabled", "bbb.jar"])
            pg.undo()
            self.assertEqual(jars(), ["aaa.jar", "bbb.jar"])
            pg.undo()
            self.assertEqual(jars(), ["aaa.jar", "bbb.jar"])
            v = pg.views["mods"]
            for o in v.ORDER:
                v.sort.set(o)
                v.render()
                self.assertEqual(len(v._shown), 2)
            roda(lambda: not a.busy)
        self.assertFalse([x for x in avisos if x[0] == "showerror"])


if __name__ == "__main__":
    unittest.main()
