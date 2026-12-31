"""Importa modpacks do Modrinth (.mrpack) como uma instância nova e separada.

Formato: https://support.modrinth.com/en/articles/8802351-modrinth-modpack-format-mrpack
Um .mrpack é um .zip com modrinth.index.json (lista de arquivos para baixar) e as pastas
overrides/ e client-overrides/ (copiadas para a pasta do jogo)."""
import hashlib
import json
import os
import re
import shutil
import urllib.parse
import zipfile

from . import fabric, instances, util

# Só estes sites são aceitos pela especificação: um pack não pode mandar baixar de qualquer lugar.
HOSTS = {"cdn.modrinth.com", "github.com", "raw.githubusercontent.com", "gitlab.com"}
LOADERS = {"fabric-loader": "Fabric", "quilt-loader": "Quilt", "forge": "Forge",
           "neoforge": "NeoForge"}
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)


class PackError(Exception):
    """Pack inválido, inseguro ou que o launcher ainda não sabe instalar."""


def _safe_join(root, rel):
    """Junta root + rel recusando caminhos que saem da pasta (../, C:\\, /etc, a:stream)."""
    parts = str(rel).replace("\\", "/").split("/")
    if not rel or any(p in ("", ".", "..") or ":" in p or "\0" in p or p != p.rstrip(" .") or
                      _RESERVED.match(p) for p in parts):
        raise PackError(f"O modpack tem um caminho de arquivo inseguro: {rel}")
    return os.path.join(root, *parts)


def read_info(path):
    """{name, version, summary, mc_version, loader, loader_version, files} do .mrpack."""
    try:
        with zipfile.ZipFile(path) as z:
            idx = json.loads(z.read("modrinth.index.json").decode("utf-8-sig"))
        if idx.get("formatVersion") != 1 or idx.get("game") != "minecraft":
            raise PackError("Este tipo de modpack não é suportado.")
        deps = idx.get("dependencies") or {}
        mc = deps["minecraft"]
        files = idx.get("files") or []
    except (zipfile.BadZipFile, KeyError, ValueError, AttributeError):
        raise PackError("Este arquivo não é um modpack .mrpack válido.") from None
    found = next((k for k in LOADERS if k in deps), None)
    return {"name": idx.get("name") or os.path.splitext(os.path.basename(path))[0],
            "version": idx.get("versionId", ""), "summary": idx.get("summary") or "",
            "mc_version": mc, "loader": LOADERS[found] if found else "Vanilla",
            "loader_version": deps.get(found) if found else None, "files": files}


def _jobs(info, gd):
    """[(url, destino, sha1, tamanho)] e {destino: sha512} dos arquivos do cliente."""
    jobs, sha512 = [], {}
    for f in info["files"]:
        if (f.get("env") or {}).get("client") == "unsupported":
            continue
        dst = _safe_join(gd, f.get("path"))
        url = next((u for u in f.get("downloads") or []
                    if urllib.parse.urlsplit(u).scheme == "https" and
                    urllib.parse.urlsplit(u).hostname in HOSTS), None)
        hashes = f.get("hashes") or {}
        if not url:
            raise PackError(f"O modpack baixa um arquivo de um site não permitido: {f.get('path')}")
        if not hashes.get("sha1") or not hashes.get("sha512"):
            raise PackError(f"O modpack não traz a verificação deste arquivo: {f.get('path')}")
        jobs.append((url, dst, hashes["sha1"], f.get("fileSize")))
        sha512[dst] = hashes["sha512"].lower()
    return jobs, sha512


def _copy_overrides(z, gd):
    for folder in ("overrides/", "client-overrides/"):      # a segunda vence a primeira
        for zi in z.infolist():
            name = zi.filename.replace("\\", "/")
            if zi.is_dir() or not name.startswith(folder):
                continue
            dst = _safe_join(gd, name[len(folder):])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with z.open(zi) as src, open(dst, "wb") as out:
                shutil.copyfileobj(src, out)


def install(path, progress, name=None, ram_mb=None):
    """Cria a instância do modpack e devolve a configuração dela. Se algo falhar no meio, a
    instância incompleta é removida (ela é nova: não há nada do jogador dentro)."""
    info = read_info(path)
    if info["loader"] not in ("Fabric", "Vanilla"):
        raise PackError(f"Este modpack usa {info['loader']}, e por enquanto o launcher só importa "
                        "modpacks de Fabric.")
    _jobs(info, "x")                                         # recusa antes de criar qualquer coisa
    vid = None
    if info["loader"] == "Fabric":
        vid = fabric.install(info["mc_version"], progress, info["loader_version"])
    cfg = instances.create(name or info["name"], info["mc_version"], info["loader"].lower(),
                           ram_mb, version_id=vid)
    try:
        gd = instances.game_dir(cfg["name"])
        jobs, sha512 = _jobs(info, gd)
        util.download_many(jobs, progress, "Baixando o modpack")
        for dst, want in sha512.items():
            with open(dst, "rb") as f:
                if hashlib.file_digest(f, "sha512").hexdigest() != want:
                    raise PackError(f"Arquivo corrompido: {os.path.basename(dst)}")
        progress("Copiando as configurações do modpack...", None)
        with zipfile.ZipFile(path) as z:
            _copy_overrides(z, gd)
        cfg["modpack"] = {"name": info["name"], "version": info["version"]}
        instances.save(cfg)
    except BaseException:
        instances.delete(cfg["name"])
        raise
    return cfg
