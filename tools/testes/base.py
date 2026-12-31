"""Base dos testes de regressão: dados temporários, .minecraft falsa e rede desligada.
Rodar todos: py -3 -m unittest discover -s tools/testes -p "teste_*.py"
Em outro idioma: IDIOMA=en (ou es) no ambiente. """
import atexit
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="chaortic-teste-", dir=os.environ.get("CHAORTIC_DATA"))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
for var, sub in (("CHAORTIC_DATA", "dados"), ("APPDATA", "roaming"), ("LOCALAPPDATA", "local"),
                 ("HOME", "casa"), ("USERPROFILE", "casa")):
    os.environ[var] = os.path.join(TMP, sub)
    os.makedirs(os.environ[var], exist_ok=True)
MC = os.path.join(TMP, "minecraft_falsa")
for sub in ("saves", "mods", "versions"):
    os.makedirs(os.path.join(MC, sub))
with open(os.path.join(TMP, "dados", "settings.json"), "w", encoding="utf-8") as f:
    json.dump({"minecraft_dir": MC, "language": os.environ.get("IDIOMA", "pt"), "auto_gpu": False,
               "native_frame": True}, f)

from core import util  # noqa: E402

assert util.DATA.startswith(TMP)


def sem_rede(url, *a, **k):
    raise util.urllib.error.URLError("rede desligada no teste")


util._request = util.get_bytes = sem_rede
NADA = lambda *a, **k: None  # noqa: E731


def copia(modulo):
    """O módulo carregado de novo, só para o teste: telas.py desliga funções do original."""
    spec = importlib.util.spec_from_file_location(modulo.__name__ + "_copia", modulo.__file__)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pasta(nome):
    d = os.path.join(TMP, "t", nome)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    return d


def escrever(path, texto, encoding="utf-8"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding=encoding, newline="") as f:
        f.write(texto)
    return path


def ler(path, encoding="utf-8"):
    with open(path, encoding=encoding, newline="") as f:
        return f.read()


def jar(path, id, versao="1.0", **k):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("fabric.mod.json", json.dumps(
            {"schemaVersion": 1, "id": id, "version": versao, "name": id, **k}))
    return path


def jars(d):
    return sorted(f for f in os.listdir(d) if f.endswith((".jar", ".disabled")))


def na_lixeira():
    out = []
    for _r, _d, fs in os.walk(os.path.join(util.DATA, "lixeira")):
        out += fs
    return sorted(out)
