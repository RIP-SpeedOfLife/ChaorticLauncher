"""Contas: modo offline (singleplayer/LAN/servidores offline) e conta Microsoft original."""
import hashlib
import os
import re
import uuid

from . import msa, util
from .util import DATA

ACCOUNTS = os.path.join(DATA, "accounts.json")
SETTINGS = os.path.join(DATA, "settings.json")


def load():
    raw = util.read_dict(ACCOUNTS)
    lst = raw.get("accounts")
    if raw and not isinstance(lst, list):
        util.keep_corrupt(ACCOUNTS)
    accs = [a for a in (lst if isinstance(lst, list) else []) if isinstance(a, dict) and
            all(isinstance(a.get(k), str) for k in ("type", "name", "uuid"))]
    data = {"selected": raw.get("selected"), "accounts": accs}
    old = [a for a in accs if a["type"] != "offline" and ("token" in a or "refresh" in a)]
    if old:                               # versões antigas gravavam o token: sai do disco já
        for a in old:
            for k in ("token", "refresh", "expires", "xuid"):
                a.pop(k, None)
        save(data)
    return data


def save(data):
    util.write_json(ACCOUNTS, data)


def settings():
    s = util.read_dict(SETTINGS)
    s.setdefault("close_on_launch", True)
    s.setdefault("high_priority", True)
    s.setdefault("auto_gpu", True)
    s.setdefault("horizon_path", "")
    return s


def save_settings(s):
    util.write_json(SETTINGS, s)


def offline_uuid(name):
    # igual ao UUID.nameUUIDFromBytes("OfflinePlayer:" + nome) do Java
    h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(h)))


def add_offline(name):
    name = name.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", name):
        raise ValueError("O nome precisa ter de 3 a 16 caracteres (letras, números ou _).")
    data = load()
    acc = {"type": "offline", "name": name, "uuid": offline_uuid(name), "token": "0"}
    data["accounts"] = [a for a in data["accounts"] if not (a["type"] == "offline" and a["name"] == name)]
    data["accounts"].append(acc)
    data["selected"] = acc["uuid"]
    save(data)
    return acc


def remove(acc_uuid):
    msa.forget(acc_uuid)
    data = load()
    data["accounts"] = [a for a in data["accounts"] if a["uuid"] != acc_uuid]
    if data["selected"] == acc_uuid:
        data["selected"] = data["accounts"][0]["uuid"] if data["accounts"] else None
    save(data)


def select(acc_uuid):
    data = load()
    data["selected"] = acc_uuid
    save(data)


def selected():
    data = load()
    return next((a for a in data["accounts"] if a["uuid"] == data["selected"]), None)


# ---------------------------------------------------------------- Microsoft
# Dois caminhos (ui/login.py): direto (core/msa.py, tipo "msa") ou pelo Horizon (tipo "horizon").
# O token só existe na memória, na hora de abrir o jogo: nunca vai para accounts.json nem os logs.
def add_msa(s):
    data = load()
    acc = {"type": "msa", "name": s["name"], "uuid": s["uuid"]}
    data["accounts"] = [a for a in data["accounts"] if a["uuid"] != acc["uuid"]] + [acc]
    data["selected"] = acc["uuid"]
    save(data)
    return acc


def import_horizon_accounts():
    """Traz as contas Microsoft do Horizon e escolhe a que está ativa lá (vem primeiro na
    lista). Só nome e UUID são salvos: o token é pedido ao Horizon a cada vez que o jogo abre."""
    from . import horizon
    data = load()
    added = []
    for h in sorted(horizon.accounts(), key=lambda h: not h.get("selected")):
        u = str(uuid.UUID(h["uuid"]))
        data["accounts"] = [a for a in data["accounts"] if a["uuid"] != u]
        msa.forget(u)
        acc = {"type": "horizon", "name": h["name"], "uuid": u}
        data["accounts"].append(acc)
        added.append(acc)
    if added:
        data["selected"] = added[0]["uuid"]
    save(data)
    return added


def is_premium(acc):
    return bool(acc) and acc.get("type") in ("microsoft", "horizon", "msa")


class AuthFailed(RuntimeError):
    """Não deu para autenticar agora (sem internet, login vencido...): dá para jogar offline."""


def for_game(acc, offline=False):
    """A conta para abrir o jogo. offline: sem autenticar, com o mesmo nick e UUID (o jogador dos
    mundos continua o mesmo); só serve para um jogador, LAN e servidores offline."""
    if offline:
        return {"type": "offline", "name": acc["name"], "uuid": acc["uuid"], "token": "0"}
    from . import horizon
    try:
        return ensure_valid(acc)
    except (horizon.NoSession, msa.NotOwned):
        raise
    except Exception as e:
        if not is_premium(acc):
            raise
        raise AuthFailed(str(e) or type(e).__name__) from e


def ensure_valid(acc):
    """Conta pronta para jogar. Horizon: pede uma sessão nova (token só na memória)."""
    if acc["type"] == "horizon":
        from . import horizon
        s = horizon.session(acc["uuid"].replace("-", ""))
        return {"type": "microsoft", "name": s["name"] or acc["name"], "uuid": acc["uuid"],
                "token": s["token"], "xuid": s["xuid"], "_runtime": True}
    if acc["type"] == "msa":
        s = msa.session(acc["uuid"])
        return {"type": "microsoft", "name": s["name"], "uuid": acc["uuid"], "token": s["token"],
                "xuid": s["xuid"], "_runtime": True}
    if acc["type"] == "microsoft":        # login direto de versões antigas do launcher
        raise RuntimeError("Esta conta foi salva por uma versão antiga do launcher. Entre de "
                           "novo em Contas → Entrar com Microsoft.")
    return dict(acc, token="0")
