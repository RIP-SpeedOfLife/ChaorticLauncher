"""Teste rápido de fumaça (usado no GitHub Actions em Mac/Linux/Windows):
importa tudo e, se houver tela, abre o launcher por alguns segundos e fecha.
Uso: python tools/smoke.py [--sem-janela]"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("CHAORTIC_DATA", os.path.join(tempfile.mkdtemp(), "dados"))

from core import datapack, dplint, extras, instalacao, launch, mcfunction, mojang, util  # noqa
import tkinter

print("sistema:", util.os_name(), util.os_arch(), "| Tk", tkinter.TkVersion)
print("dados:", util.DATA)
print(".minecraft:", util.default_minecraft_dir())
print("java da Mojang:", mojang._java_platform())
print("RAM:", util.total_ram_mb(), "MB")
print("instala em:", instalacao.install_dir())
assert util.total_ram_mb() > 512

if "--sem-janela" not in sys.argv:
    import main
    app = main.App()
    erros = []
    app.report_callback_exception = lambda *a: erros.append(a)
    names = list(app.pages.classes) + list(app.NESTED)
    for i, name in enumerate(names):          # passa por todas as telas
        app.after(600 + i * 250, lambda n=name: app.show(n) if hasattr(app, "show") else None)
    app.after(600 + len(names) * 250 + 1500, app.destroy)
    app.mainloop()
    if erros:
        import traceback
        for e in erros:
            traceback.print_exception(*e)
        sys.exit(1)
    print("janela abriu e fechou sem erros")
print("OK")
