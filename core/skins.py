"""Cabeça da skin da conta (para o cartão da conta) — perfil público da Mojang, sem login."""
import base64
import json
import os
import time

from . import util

CACHE = os.path.join(util.CACHE, "skins")


def head(uuid, size=64):
    """Caminho de um PNG com o rosto (com a camada do chapéu) da skin, ou None."""
    uid = uuid.replace("-", "")
    out = os.path.join(CACHE, f"{uid}_{size}.png")
    if os.path.isfile(out) and time.time() - os.path.getmtime(out) < 86400:
        return out
    try:
        prof = util.get_json(f"https://sessionserver.mojang.com/session/minecraft/profile/{uid}")
        prop = next(p for p in prof.get("properties", []) if p.get("name") == "textures")
        tex = json.loads(base64.b64decode(prop["value"]))
        url = tex["textures"]["SKIN"]["url"]
        if not url.startswith("https://textures.minecraft.net/") and \
                not url.startswith("http://textures.minecraft.net/"):
            return None
        # um arquivo por textura: o nome já é o hash, então uma skin nova é outro arquivo
        raw = os.path.join(CACHE, util.safe_name(url.rsplit("/", 1)[1]) + ".png")
        os.makedirs(CACHE, exist_ok=True)
        util.download_file(url.replace("http://", "https://"), raw)
        from PIL import Image
        skin = Image.open(raw).convert("RGBA")
        face = skin.crop((8, 8, 16, 16))
        hat = skin.crop((40, 8, 48, 16))
        face.alpha_composite(hat)
        face.resize((size, size), Image.NEAREST).save(out)
        return out
    except Exception:
        return out if os.path.isfile(out) else None
