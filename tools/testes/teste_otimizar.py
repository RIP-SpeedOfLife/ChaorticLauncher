"""Otimizar Minecraft (mods por função, vídeo, memória, Java, energia, espaço) e a vista 3D."""
import io
import json
import os
import unittest
import zipfile
from unittest import mock

from base import NADA, escrever, jar, jars, ler, na_lixeira
from telas import app, avisos, respostas, roda
from teste_ferramentas import mundo
from core import auth, boost as B, instances, launch, limpeza, modrinth, util, world3d as V

IDS = {"sodium": "sodium", "lithium": "lithium", "ferrite-core": "ferritecore", "ebe": "ebe",
       "clumps": "clumps", "krypton": "krypton"}
EXTRA = {"lithium": {"breaks": {"sodium": "*"}}, "krypton": {"depends": {"nao_existe": "*"}}}


def melhor(slug, mc, loader="fabric"):
    if slug not in IDS:
        return None
    return {"id": slug, "project_id": "P" + slug, "version_number": "1", "date_published": "1",
            "version_type": "release", "dependencies": [],
            "files": [{"filename": slug + ".jar", "url": slug, "primary": True}]}


def baixar(url, path, *a):
    if url == "FALHA":
        raise OSError("caiu")
    jar(path, IDS[url], **EXTRA.get(url, {}))
    return True


def alvo(nome, *mods, loader="fabric"):
    if instances.get(nome):
        instances.delete(nome)
    instances.create(nome, "1.21", loader, 2048, fps_options=False)
    for m in mods:
        jar(os.path.join(instances.mods_dir(nome), m + ".jar"), m)
    return B.Target("client", nome)


@mock.patch.object(util, "download_file", baixar)
@mock.patch.object(modrinth, "best_version", melhor)
@mock.patch.object(B.modmanager, "find_project", lambda *a: None)
class Mods(unittest.TestCase):
    def test_instala_por_funcao_e_desfaz(self):
        t = alvo("Oti", "meu")
        added, had, skipped = B.install_mods(
            t, {"engine", "logic", "memory", "chests", "light", "net"}, NADA)
        self.assertEqual(sorted(added), ["ebe", "ferritecore", "sodium"])
        # lithium briga com o sodium aqui; krypton pede algo que não existe; luz não tem versão
        self.assertEqual(len(skipped), 3)
        self.assertEqual(jars(t.mods_dir), ["ebe.jar", "ferrite-core.jar", "meu.jar", "sodium.jar"])
        self.assertEqual(B.install_mods(t, {"engine"}, NADA)[1], ["sodium"])
        self.assertTrue(any("3" in x for x in B.undo_all(B.Target("client", "Oti"))))
        self.assertEqual(jars(t.mods_dir), ["meu.jar"])
        self.assertIn("sodium.jar", na_lixeira())

    def test_o_que_outro_mod_precisa_fica(self):
        t = alvo("Oti dep")
        B.install_mods(t, {"engine", "memory"}, NADA)
        jar(os.path.join(t.mods_dir, "iris.jar"), "iris", depends={"sodium": "*"})
        gone, kept = B.remove_mods(t)
        self.assertEqual((gone, kept), (["ferritecore"], ["sodium"]))

    def test_o_seu_mod_nao_sai(self):
        t = alvo("Oti meu", "sodium")
        self.assertEqual(B.install_mods(t, {"engine", "memory"}, NADA)[1], ["sodium"])
        B.undo_all(t)
        self.assertEqual(jars(t.mods_dir), ["sodium.jar"])

    def test_internet_cai_no_meio(self):
        t = alvo("Oti rede")

        def cai(slug, *a):
            if slug == "ferrite-core":
                raise OSError("rede")
            return melhor(slug, *a)
        with mock.patch.object(modrinth, "best_version", cai), self.assertRaises(OSError):
            B.install_mods(t, {"engine", "memory"}, NADA)
        self.assertEqual(jars(t.mods_dir), ["sodium.jar"])
        B.undo_all(B.Target("client", "Oti rede"))          # o que entrou ficou anotado
        self.assertEqual(jars(t.mods_dir), [])

    def test_vanilla_e_optifine(self):
        with self.assertRaises(RuntimeError):
            B.install_mods(alvo("Oti van", loader="vanilla"), {"engine"}, NADA)
        with self.assertRaises(RuntimeError):
            B.install_mods(alvo("Oti of", "OptiFine_1.21"), {"engine"}, NADA)

    def test_tudo_pela_tela(self):
        a = app()
        t = alvo("Oti tela", "meu")
        escrever(B.options_file(t), "renderDistance:16\nlang:pt_br\n")
        a.show("BoostPage")
        pg = a.pages["BoostPage"]
        pg.select("Oti tela")
        roda(lambda: pg.boxes and pg.t.name == "Oti tela")
        with mock.patch.object(util, "total_ram_mb", lambda: 16000):
            pg.everything()
            roda(lambda: not a.busy and "engine" in B.active(t))
        roda(lambda: str(pg.boxes["engine"].cget("state")) == "disabled")
        t.reload()
        self.assertEqual((t.cfg["ram_mb"], t.cfg["java_mojang"]), (3072, True))
        self.assertIn("renderDistance:8", ler(B.options_file(t)))
        pg.undo()
        roda(lambda: not a.busy and "engine" not in B.active(t))
        t.reload()
        self.assertEqual((t.cfg["ram_mb"], t.cfg["java_mojang"], t.record), (2048, False, {}))
        self.assertIn("renderDistance:16", ler(B.options_file(t)))
        self.assertFalse([x for x in avisos if x[0] == "showerror"], avisos)


class Video(unittest.TestCase):
    TXT = ('version:5023\r\nrenderDistance:5\r\nsimulationDistance:12\r\nmaxFps:120\r\n'
           'renderClouds:"true"\r\nparticles:2\r\nentityDistanceScaling:1.0\r\nenableVsync:true\r\n'
           'graphicsPreset:"fancy"\r\nkey_key.attack:key.mouse.left\r\nlastServer:a:b\r\n')

    def test_nunca_pesa_mais_e_volta_igual(self):
        t = alvo("Vid")
        escrever(B.options_file(t), self.TXT)
        B.set_video(t, "fast")
        now = B._parse(B.read_options(t))
        self.assertEqual([now[k] for k in ("renderDistance", "simulationDistance", "maxFps",
                                           "renderClouds", "particles", "entityDistanceScaling",
                                           "enableVsync", "graphicsPreset", "lastServer")],
                         ["5", "6", "260", '"fast"', "2", "0.75", "false", '"custom"', "a:b"])
        B.set_video(t, "weak")
        B.undo_video(t)
        self.assertEqual(ler(B.options_file(t)), self.TXT)

    def test_mudou_no_jogo_depois(self):
        t = alvo("Vid2")
        escrever(B.options_file(t), "renderDistance:20\nmaxFps:60\nrenderClouds:fancy\n")
        B.set_video(t, "fast")
        self.assertIn("renderClouds:fast\n", B.read_options(t))
        escrever(B.options_file(t), B.read_options(t).replace("Distance:8", "Distance:10"))
        B.undo_video(t)
        self.assertEqual(B.read_options(t), "renderDistance:10\nmaxFps:60\nrenderClouds:fancy\n")

    def test_jogo_nunca_aberto(self):
        t = alvo("Vid3")
        self.assertIsNone(B.set_video(t, "fast"))
        self.assertIn("renderDistance:8", B.read_options(t))


class Java(unittest.TestCase):
    V26 = {"arguments": {"default-user-jvm": [
        {"value": ["-Xms2G", "-Xmx4G", "-XX:+UseCompactObjectHeaders", "-XX:+AlwaysPreTouch"]},
        {"rules": [{"action": "allow", "os": {"name": n}} for n in ("osx", "linux", "windows")],
         "value": ["-XX:+UseZGC"]},
        {"rules": [{"action": "allow", "os": {"name": "windows", "versionRange": {
            "max": "10.0.17134"}}}], "value": ["-XX:+UseG1GC"]}]}}

    def test_argumentos_da_mojang(self):
        f = B.java_flags(self.V26, 25, 4096, launch.PERF_FLAGS)
        self.assertEqual([a for a in f if not a.startswith("-D")],
                         ["-XX:+UseCompactObjectHeaders", "-XX:+UseZGC"])
        f = B.java_flags(self.V26, 25, 2048, launch.PERF_FLAGS)       # pouca memória: fica no G1
        self.assertTrue("-XX:+UseG1GC" in f and "-XX:+UseZGC" not in f)
        self.assertEqual(B.java_flags({"arguments": {}}, 21, 4096, launch.PERF_FLAGS),
                         launch.PERF_FLAGS)

    def test_um_coletor_so(self):
        for tuned in (launch.PERF_FLAGS, ["-XX:+UseZGC"]):
            for extra in ("-XX:+UseG1GC", "-XX:+UseZGC", "-XX:+UseParallelGC", ""):
                f = util.java_flags(4096, 1024, tuned, extra)
                self.assertEqual(len({a for a in f if a.startswith("-XX:+Use") and
                                      a.endswith("GC")}), 1, (tuned, extra, f))


class Energia(unittest.TestCase):
    def test_volta_so_no_ultimo_jogo(self):
        from core import winopt
        cmds, vivos = [], []

        class P:
            def poll(self):
                return None if self in vivos else 0
        a, b = P(), P()
        with mock.patch.object(util, "os_name", lambda: "windows"), \
                mock.patch.object(winopt, "current_power_scheme", lambda: "meu"), \
                mock.patch.object(winopt, "set_max_power",
                                  lambda m: m.update(created_schemes=["novo"]) or "x"), \
                mock.patch.object(winopt, "_run",
                                  lambda c: cmds.append(c[1:]) or mock.Mock(returncode=0)):
            vivos += [a, b]
            B._playing[:] = [a, b]
            B._power_set(), B._power_set()
            vivos.remove(a)
            B.power_back()
            self.assertEqual(cmds, [])
            vivos.remove(b)
            B.power_back(), B.power_back()
        B._playing.clear()
        self.assertEqual(cmds, [["/setactive", "meu"], ["/delete", "novo"]])
        self.assertFalse(os.path.exists(B.POWER))


class Espaco(unittest.TestCase):
    def test_so_o_que_pode(self):
        t = alvo("Esp", "meu")
        gd = instances.game_dir("Esp")
        velho = escrever(os.path.join(gd, "logs", "2026-01-01-1.log.gz"), "x" * 99)
        fica = [escrever(os.path.join(gd, *p), "x") for p in (
            ("logs", "latest.log"), ("saves", "m", "level.dat"))]
        for v in ("1.21", "1.5"):
            escrever(os.path.join(util.VERSIONS, v, v + ".json"), "{}")
        keys = {i["key"] for i in limpeza.scan()}
        self.assertTrue({"logs", "versions"} <= keys, keys)
        limpeza.clean({"logs", "versions"})
        self.assertFalse(os.path.exists(velho))
        self.assertTrue(all(map(os.path.exists, fica)))
        self.assertEqual(jars(t.mods_dir), ["meu.jar"])
        self.assertTrue(os.path.exists(os.path.join(util.VERSIONS, "1.21")))
        self.assertFalse(os.path.exists(os.path.join(util.VERSIONS, "1.5")))


class Vista3D(unittest.TestCase):
    def test_quem_aparece_igual_a_conta_lenta(self):
        """A conta de bits dá o mesmo que seguir os seis raios de cada bloco, um por um."""
        import random
        rnd, w, d, h = random.Random(3), 7, 6, 8
        op = {(x, y, z) for x in range(w) for y in range(h) for z in range(d)
              if rnd.random() < .35}
        S, n = w + 1, (w + 1) * (d + 1)

        def camada(y):
            b = bytearray(n)
            for x, yy, z in op:
                if yy == y:
                    b[x + z * S] = 1
            return int.from_bytes(b, "little")
        lay = {y: camada(y) for y in range(h)}
        vis = V._visible(lay, lay, n, S, list(range(h)))

        def livre(p, ordem):
            p = list(p)
            for i in range(3 * (w + h + d)):
                p[ordem[i % 3]] += 1
                if tuple(p) in op:
                    return False
            return True
        ordens = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))
        for x, y, z in op:
            self.assertEqual(vis[y][x + z * S], int(any(livre((x, y, z), o) for o in ordens)),
                             (x, y, z))

    def pacote(self):
        from PIL import Image
        p = os.path.join(util.DATA, "jogo.jar")
        png = io.BytesIO()
        Image.new("RGBA", (16, 16), (200, 40, 40, 255)).save(png, "PNG")
        faces = {f: {"texture": "#all"} for f in ("up", "down", "north", "south", "east", "west")}
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("assets/minecraft/textures/block/stone.png", png.getvalue())
            z.writestr("assets/minecraft/blockstates/stone.json", json.dumps(
                {"variants": {"": {"model": "minecraft:block/stone"}}}))
            z.writestr("assets/minecraft/models/block/stone.json", json.dumps(
                {"parent": "block/cubo", "textures": {"all": "block/stone"}}))
            z.writestr("assets/minecraft/models/block/cubo.json", json.dumps(
                {"elements": [{"from": [0, 0, 0], "to": [16, 16, 16], "faces": faces}]}))
        return p

    def test_desenha_e_gira(self):
        for novo in (False, True):
            _p, dim = mundo(f"M3d {novo}", novo)
            reg = os.path.join(dim, "region")
            for turn in range(4):
                im = V.render(reg, 0, 0, 64, 32, turn, [self.pacote()])
                # 64 x 32 blocos, 8 de altura, u=16
                self.assertEqual(im.size, (96 * 16, 96 * 8 + 8 * 16))
                r, g, b = im.getpixel((im.width // 2, im.height // 3))
                self.assertTrue(r > 200 and g < 60, (r, g, b))
            self.assertIsNone(V.render(reg, 4096, 0, 4160, 64, 0, []))
            self.assertLess(V.render(reg, 0, 0, 64, 32, 0, [], ymax=66).height, 96 * 8 + 5 * 16)

    def test_pela_tela(self):
        a = app()
        mundo("M3d tela", True)
        a.show("WorldsPage")
        pg = a.pages["WorldsPage"]
        roda(lambda: any(w.get("owner") == "M3d tela" for w in pg.worlds))
        pg.open(next(w for w in pg.worlds if w.get("owner") == "M3d tela"))
        mp = pg.views[pg.TABS[0]] if pg.TABS[0] in pg.views else None
        roda(lambda: pg.views.get(pg.TABS[0]) is not None and pg.views[pg.TABS[0]].dim)
        mp = pg.views[pg.TABS[0]]
        mp.cx = mp.cz = 32
        pg.select(pg.TABS[1])
        v = pg.views[pg.TABS[1]]
        roda(lambda: v.base is not None, 40)
        v._turn(1)
        roda(lambda: v.job is None, 40)
        self.assertFalse([f for f in os.listdir(V.M.CACHE) if f.startswith("vista-")])


if __name__ == "__main__":
    unittest.main()
