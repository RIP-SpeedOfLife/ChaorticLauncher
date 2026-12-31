"""Gera ChaorticLauncher-linux.tar.gz (código + imagens + instalar.sh), com finais de linha
Unix e permissão de execução. Uso: py -3 tools/empacotar_linux.py"""
import io
import os
import tarfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "installers", "linux", "ChaorticLauncher-linux.tar.gz")
TOP = "ChaorticLauncher"

files = [("main.py", "main.py"), ("requirements.txt", "requirements.txt"),
         ("installers/linux/instalar.sh", "instalar.sh"),
         ("installers/linux/LEIA-ME-LINUX.txt", "LEIA-ME-LINUX.txt")]
for pkg in ("core", "ui"):
    files += [(f"{pkg}/{f}", f"{pkg}/{f}") for f in sorted(os.listdir(os.path.join(ROOT, pkg)))
              if f.endswith(".py")]
files += [(f"core/lang/{f}", f"core/lang/{f}")
          for f in sorted(os.listdir(os.path.join(ROOT, "core", "lang"))) if f.endswith(".txt")]
files += [(f"assets/{f}", f"assets/{f}") for f in sorted(os.listdir(os.path.join(ROOT, "assets")))
          if f.endswith((".png", ".jar"))]
files += [(f"assets/modding/{f}", f"assets/modding/{f}")
          for f in sorted(os.listdir(os.path.join(ROOT, "assets", "modding")))]

with tarfile.open(OUT, "w:gz") as tar:
    for src, dst in files:
        with open(os.path.join(ROOT, src), "rb") as f:
            data = f.read()
        if not dst.endswith((".png", ".icns", ".jar", ".bat")):
            data = data.replace(b"\r\n", b"\n")
        ti = tarfile.TarInfo(f"{TOP}/{dst}")
        ti.size, ti.mtime = len(data), int(time.time())
        ti.mode = 0o755 if dst.endswith(".sh") else 0o644
        tar.addfile(ti, io.BytesIO(data))
print(OUT, f"{os.path.getsize(OUT) // 1024} KB,", len(files), "arquivos")
