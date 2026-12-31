"""Apoio dos testes de tela: o App de verdade, escondido, com os diálogos e o sistema trocados."""
import os
import time
import tkinter
import unittest
import webbrowser
from tkinter import messagebox

import base  # noqa: F401  (dados temporários antes de qualquer import do launcher)
from core import horizon, mojang, network, winopt

avisos = []          # (tipo, título, texto) de cada diálogo
respostas = {}       # título -> resposta de askyesno (padrão: True)
_app = None


def _dialogo(tipo):
    def f(titulo=None, texto=None, **k):
        avisos.append((tipo, titulo, texto))
        return respostas.get(titulo, True) if tipo.startswith("ask") else "ok"
    return f


for _n in ("showinfo", "showwarning", "showerror", "askyesno", "askyesnocancel", "askokcancel"):
    setattr(messagebox, _n, _dialogo(_n))
webbrowser.open = base.NADA
os.startfile = base.NADA
winopt.status, winopt.heavy_processes = (lambda: {}), (lambda *a: [])
for _n in ("apply", "restore", "enable_hags", "ensure_gpu_for", "set_max_power"):
    setattr(winopt, _n, base.NADA)
horizon.find_exe = lambda: None
network.Playit.start = network.upnp_open = network.upnp_close = base.NADA
mojang.ensure_java = lambda *a: "java"


def app():
    global _app
    if _app is None:
        import main
        try:
            _app = main.App()
        except tkinter.TclError as e:
            raise unittest.SkipTest(f"sem tela: {e}")
        _app.withdraw()
    avisos.clear()
    respostas.clear()
    return _app


def roda(ate, limite=10):
    """Processa a janela até ate() ser verdade."""
    fim = time.time() + limite
    while time.time() < fim:
        _app.update()
        if ate():
            return True
        time.sleep(.01)
    raise AssertionError("demorou demais")


def espera(s):
    fim = time.time() + s
    while time.time() < fim:
        _app.update()
        time.sleep(.01)


def textos(w):
    out = []
    for c in w.winfo_children():
        try:
            out.append(c.cget("text"))
        except (tkinter.TclError, ValueError):
            pass
        out += textos(c)
    return out
