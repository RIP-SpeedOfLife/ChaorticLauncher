"""Gera installers/mac/ChaorticLauncher-mac.zip (código + imagens + instalar.command), com
finais de linha Unix e permissão de execução. Uso: py -3 tools/empacotar_mac.py"""
import os
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "installers", "mac", "ChaorticLauncher-mac.zip")
TOP = "Chaortic Launcher (Mac)"

files = [("main.py", "main.py"), ("requirements.txt", "requirements.txt"),
         ("installers/mac/instalar.command", "instalar.command"),
         ("installers/mac/LEIA-ME-MAC.txt", "LEIA-ME-MAC.txt")]
for pkg in ("core", "ui"):
    files += [(f"{pkg}/{f}", f"{pkg}/{f}") for f in sorted(os.listdir(os.path.join(ROOT, pkg)))
              if f.endswith(".py")]
files += [(f"core/lang/{f}", f"core/lang/{f}")
          for f in sorted(os.listdir(os.path.join(ROOT, "core", "lang"))) if f.endswith(".txt")]
files += [(f"assets/{f}", f"assets/{f}") for f in sorted(os.listdir(os.path.join(ROOT, "assets")))
          if f.endswith((".png", ".icns", ".jar"))]
files += [(f"assets/modding/{f}", f"assets/modding/{f}")
          for f in sorted(os.listdir(os.path.join(ROOT, "assets", "modding")))]

stamp = time.localtime()[:6]
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for src, dst in files:
        with open(os.path.join(ROOT, src), "rb") as f:
            data = f.read()
        if dst.endswith((".py", ".txt", ".command", "/gradlew")):
            data = data.replace(b"\r\n", b"\n")
        zi = zipfile.ZipInfo(f"{TOP}/{dst}", stamp)
        zi.create_system = 3                       # Unix: o Mac respeita a permissão abaixo
        mode = 0o755 if dst.endswith(".command") else 0o644
        zi.external_attr = (0o100000 | mode) << 16
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, data)
print(OUT, f"{os.path.getsize(OUT) // 1024} KB,", len(files), "arquivos")
