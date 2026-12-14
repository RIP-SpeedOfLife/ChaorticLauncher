"""Instalação do Fabric Loader (o loader mais leve — base dos mods de FPS como Sodium)."""
import os

from . import util
from .util import VERSIONS

META = "https://meta.fabricmc.net/v2"


def game_versions(include_unstable=False):
    return [v["version"] for v in util.cached_json(f"{META}/versions/game", "fabric_game.json")
            if include_unstable or v.get("stable")]


def loader_versions(mc_version):
    data = util.get_json(f"{META}/versions/loader/{mc_version}")
    return [d["loader"]["version"] for d in data]


def install(mc_version, progress, loader_version=None):
    """Cria versions/<fabric-id>/<fabric-id>.json e devolve o id."""
    if not loader_version:
        lv = [l for l in util.get_json(f"{META}/versions/loader/{mc_version}")
              if l["loader"].get("stable", True)]
        if not lv:
            raise RuntimeError(f"O Fabric ainda não suporta o Minecraft {mc_version}.")
        loader_version = lv[0]["loader"]["version"]
    progress(f"Instalando Fabric {loader_version}...", None)
    profile = util.get_json(f"{META}/versions/loader/{mc_version}/{loader_version}/profile/json")
    vid = profile["id"]
    util.write_json(os.path.join(VERSIONS, vid, f"{vid}.json"), profile)
    return vid
