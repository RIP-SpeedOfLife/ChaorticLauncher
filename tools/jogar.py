"""Joga de verdade (usado no GitHub Actions): cria instâncias, baixa, abre o Minecraft, espera o
menu, tira uma foto e fecha. Uso: python tools/jogar.py <pasta das fotos> 1.20.1 1.21.4:fabric:fps"""
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CHAORTIC_DATA", os.path.join(tempfile.mkdtemp(), "dados"))
from core import auth, boost, instances, launch, mojang, util  # noqa

fotos = sys.argv[1]
os.makedirs(fotos, exist_ok=True)
auth.add_offline("Teste")
falhas = []
ultimo = [""]


def progresso(msg, _f=None):
    parte = str(msg).split("(")[0][:40]
    if parte != ultimo[0]:
        ultimo[0] = parte
        print("  ", msg, flush=True)


for alvo in sys.argv[2:]:
    versao, loader, extra = (alvo.split(":") + ["vanilla", ""])[:3] if ":" in alvo else (alvo, "vanilla", "")
    if versao == "latest":
        versao = next(v["id"] for v in mojang.version_list() if v.get("type", "release") == "release")
    nome, linhas, fim, t0 = f"{versao} {loader}{extra}", [], [], time.time()
    print("==", nome, flush=True)
    try:
        cfg = instances.create(nome, versao, loader, ram_mb=2048)
        nome = cfg["name"]
        if extra:
            print("  mods:", boost.fps_pack(nome, progresso))
        proc = launch.launch(cfg, progresso, lambda c, _p: fim.append(c), linhas.append)
        abriu = False
        while time.time() - t0 < 600 and not fim:
            if any("Sound engine started" in x or "Starting up SoundSystem" in x for x in linhas):
                abriu = True
                break
            time.sleep(1)
        time.sleep(20)
        if util.os_name() in ("osx", "macos", "mac"):
            subprocess.run(["screencapture", "-x", os.path.join(fotos, nome + ".png")])
        vivo = not fim
        if vivo:
            proc.terminate()
            time.sleep(5)
            if proc.poll() is None:
                proc.kill()
        ok = abriu and vivo
        print(f"{nome}: {'ABRIU' if ok else 'FALHOU'} abriu={abriu} vivo={vivo} em {time.time()-t0:.0f}s", flush=True)
    except Exception as e:
        import traceback
        traceback.print_exc()
        ok = False
    with open(os.path.join(fotos, nome + ".txt"), "w", encoding="utf-8") as f:
        f.writelines(linhas)
    if not ok:
        falhas.append(nome)
        print("".join(linhas[-60:]))
print("FALHAS:", falhas or "nenhuma")
sys.exit(bool(falhas))
