"""Otimizador e desinstalador, com registro, energia e administrador de mentira."""
import os
import subprocess
import unittest
from unittest import mock

import base
from core import instalacao, linuxopt, util, winopt

winopt = base.copia(winopt)
NO_WINDOWS = unittest.skipUnless(os.name == "nt", "só no Windows")


class R:
    def __init__(self, code=0, out=""):
        self.returncode, self.stdout = code, out


@NO_WINDOWS
class Otimizador(unittest.TestCase):
    def setUp(self):
        import winreg
        self.reg, self.cmds, self.log = {}, [], []
        self.falha, self.aceita = False, True
        self.hags = (winreg.HKEY_LOCAL_MACHINE, winopt.HAGS_KEY, "HwSchMode")
        for p in (mock.patch.object(winopt, "_reg_get", lambda *k: self.reg.get(k)),
                  mock.patch.object(winopt, "_reg_set",
                                    lambda r, k, n, v, t: self.reg.__setitem__((r, k, n), (v, t))),
                  mock.patch.object(winopt, "_reg_del", lambda *k: self.reg.pop(k, None)),
                  mock.patch.object(winopt, "_run", self.run_),
                  mock.patch.object(winopt, "current_power_scheme", lambda: "orig"),
                  mock.patch.object(winopt, "set_max_power", lambda b: "max"),
                  mock.patch.object(winopt, "game_executables", lambda e=(): ["C:/j.exe"])):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(winopt.BACKUP) and os.remove(winopt.BACKUP))

    def run_(self, cmd):
        self.cmds.append(cmd)
        if cmd[0] == "powershell" and self.aceita:
            if "reg delete" in cmd[-1]:
                self.reg.pop(self.hags, None)
            else:
                self.reg[self.hags] = (int(cmd[-1].split("/d ")[1].split()[0]), 4)
        return R(1 if self.falha else 0, "orig")

    def test_restaurar_desfaz_tudo(self):
        for antes in ({}, {self.hags: (1, 4)}):
            self.reg.clear()
            self.reg.update(antes)
            winopt.apply(log=self.log.append)
            winopt.enable_hags(self.log.append)
            self.assertEqual(self.reg[self.hags][0], 2)
            winopt.restore(self.log.append)
            self.assertEqual(self.reg, antes)
            self.assertFalse(os.path.exists(winopt.BACKUP))

    def test_sem_pedir_administrador_a_toa(self):
        self.aceita = False
        winopt.enable_hags(self.log.append)
        self.cmds.clear()
        winopt.restore(self.log.append)
        self.assertFalse([c for c in self.cmds if c[0] == "powershell"])

    def test_falha_guarda_o_backup(self):
        winopt.apply(log=self.log.append)
        winopt.enable_hags(self.log.append)
        self.falha, self.aceita = True, False
        winopt.restore(self.log.append)
        self.assertIn("✖ 2 ajuste", self.log[-1])
        b = util.read_json(winopt.BACKUP)
        self.assertEqual((b["power"], len(b["registry"])), ("orig", 1))
        self.falha, self.aceita = False, True
        winopt.restore(self.log.append)
        self.assertEqual(self.reg, {})
        self.assertFalse(os.path.exists(winopt.BACKUP))

    def test_erro_no_meio_ainda_da_para_desfazer(self):
        with mock.patch.object(winopt, "set_max_power", side_effect=OSError("x")):
            self.assertRaises(OSError, winopt.apply, log=self.log.append)
        winopt.restore(self.log.append)
        self.assertEqual(self.reg, {})


class Linux(unittest.TestCase):
    def test_falha_guarda_o_perfil(self):
        log = []
        util.write_json(linuxopt.BACKUP, {"power": "balanced"})
        with mock.patch.object(linuxopt, "_which", lambda n: n):
            with mock.patch.object(linuxopt, "_run", lambda a: (1, "")):
                linuxopt.restore(log.append)
            self.assertTrue(os.path.exists(linuxopt.BACKUP))
            with mock.patch.object(linuxopt, "_run", lambda a: (0, "")):
                linuxopt.restore(log.append)
        self.assertFalse(os.path.exists(linuxopt.BACKUP))


@NO_WINDOWS
class Desinstalador(unittest.TestCase):
    def test_powershell_com_acento(self):
        self.assertEqual(instalacao._ps("'João 日本'"), "João 日本")

    def test_pasta_com_acento(self):
        import winreg
        for nome in ("João", "100% Zé", "日本"):
            raiz = base.pasta(nome)
            app = os.path.join(raiz, "Programs", "Chaortic Launcher")
            fora = base.escrever(os.path.join(raiz, "mundo", "level.dat"), "x")
            base.escrever(os.path.join(app, "x.txt"), "x")
            with mock.patch.object(instalacao, "install_dir", lambda: app), \
                    mock.patch.object(instalacao, "_shortcut_paths", lambda: []), \
                    mock.patch.object(winreg, "DeleteKey"), \
                    mock.patch("tempfile.gettempdir", lambda: raiz), \
                    mock.patch.object(instalacao.subprocess, "Popen") as popen:
                instalacao.uninstall_windows(False)
            subprocess.run(popen.call_args[0][0], creationflags=instalacao.NO_WINDOW, cwd=raiz,
                           timeout=60, stdin=subprocess.DEVNULL)
            self.assertFalse(os.path.exists(app), nome)
            self.assertTrue(os.path.exists(fora))


if __name__ == "__main__":
    unittest.main()
