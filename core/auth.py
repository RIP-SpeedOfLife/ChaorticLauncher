"""Contas: modo offline (singleplayer/LAN/servidores offline) e conta Microsoft original."""
import hashlib
import os
import time
import uuid

from . import util
from .util import DATA

ACCOUNTS = os.path.join(DATA, "accounts.json")
SETTINGS = os.path.join(DATA, "settings.json")


def load():
    return util.read_json(ACCOUNTS, {"selected": None, "accounts": []})


def save(data):
    util.write_json(ACCOUNTS, data)


def settings():
    s = util.read_json(SETTINGS, {})
    s.setdefault("ms_client_id", "")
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
    if not (3 <= len(name) <= 16) or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError("O nome precisa ter de 3 a 16 caracteres (letras, números ou _).")
    data = load()
    acc = {"type": "offline", "name": name, "uuid": offline_uuid(name), "token": "0"}
    data["accounts"] = [a for a in data["accounts"] if not (a["type"] == "offline" and a["name"] == name)]
    data["accounts"].append(acc)
    data["selected"] = acc["uuid"]
    save(data)
    return acc


def remove(acc_uuid):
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
# Para logar com conta original é preciso um "Client ID" de um app registrado no Azure
# (portal.azure.com) e aprovado pela Mojang. Ele é colocado nas Configurações do launcher.
MS_SCOPE = "XboxLive.signin offline_access"
MS_DEVICE = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
MS_TOKEN = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"


def ms_start(client_id):
    """Inicia o login por código. Retorna dict com user_code, verification_uri, device_code..."""
    return util.post_form(MS_DEVICE, {"client_id": client_id, "scope": MS_SCOPE})


def ms_poll(client_id, flow, should_stop=lambda: False):
    interval = flow.get("interval", 5)
    deadline = time.time() + flow.get("expires_in", 900)
    while time.time() < deadline:
        if should_stop():
            raise RuntimeError("Login cancelado.")
        time.sleep(interval)
        try:
            tok = util.post_form(MS_TOKEN, {
                "client_id": client_id, "device_code": flow["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            return tok
        except util.urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")
            if "authorization_pending" in body:
                continue
            if "slow_down" in body:
                interval += 5
                continue
            raise RuntimeError(f"Falha no login Microsoft: {body[:200]}")
    raise RuntimeError("O código expirou. Tente de novo.")


def _minecraft_from_ms(ms_access):
    xbl = util.post_json("https://user.auth.xboxlive.com/user/authenticate", {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                       "RpsTicket": f"d={ms_access}"},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    uhs = xbl["DisplayClaims"]["xui"][0]["uhs"]
    try:
        xsts = util.post_json("https://xsts.auth.xboxlive.com/xsts/authorize", {
            "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl["Token"]]},
            "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    except util.urllib.error.HTTPError as e:
        raise RuntimeError("A conta não tem perfil Xbox (ou é de menor sem permissão). "
                           "Entre uma vez em minecraft.net e tente de novo.") from e
    mc = util.post_json("https://api.minecraftservices.com/authentication/login_with_xbox",
                        {"identityToken": f"XBL3.0 x={uhs};{xsts['Token']}"})
    token = mc["access_token"]
    try:
        prof = util.get_json("https://api.minecraftservices.com/minecraft/profile",
                             {"Authorization": f"Bearer {token}"})
    except util.urllib.error.HTTPError as e:
        raise RuntimeError("Essa conta Microsoft não tem o Minecraft Java comprado.") from e
    xuid = xsts.get("DisplayClaims", {}).get("xui", [{}])[0].get("xid", "")
    return token, prof, xuid, mc.get("expires_in", 86400)


def ms_finish(tok):
    token, prof, xuid, exp = _minecraft_from_ms(tok["access_token"])
    u = str(uuid.UUID(prof["id"]))
    acc = {"type": "microsoft", "name": prof["name"], "uuid": u, "token": token, "xuid": xuid,
           "refresh": tok.get("refresh_token"), "expires": time.time() + exp - 300}
    data = load()
    data["accounts"] = [a for a in data["accounts"] if a["uuid"] != u]
    data["accounts"].append(acc)
    data["selected"] = u
    save(data)
    return acc


def import_horizon_accounts():
    """Traz as contas Microsoft do Horizon. Só nome e UUID são salvos: o token é pedido ao
    Horizon a cada vez que o jogo abre."""
    from . import horizon
    data = load()
    added = []
    for h in horizon.accounts():
        u = str(uuid.UUID(h["uuid"]))
        data["accounts"] = [a for a in data["accounts"] if a["uuid"] != u]
        acc = {"type": "horizon", "name": h["name"], "uuid": u}
        data["accounts"].append(acc)
        added.append(acc)
    if added:
        data["selected"] = added[0]["uuid"]
    save(data)
    return added


def is_premium(acc):
    return bool(acc) and acc.get("type") in ("microsoft", "horizon")


def ensure_valid(acc, client_id):
    """Conta pronta para jogar. Horizon: pede uma sessão nova (token só na memória).
    Microsoft própria: renova o token se estiver vencido."""
    if acc["type"] == "horizon":
        from . import horizon
        s = horizon.session(acc["uuid"].replace("-", ""))
        return {"type": "microsoft", "name": s["name"] or acc["name"], "uuid": acc["uuid"],
                "token": s["token"], "xuid": s["xuid"], "_runtime": True}
    if acc["type"] != "microsoft" or time.time() < acc.get("expires", 0):
        return acc
    if not acc.get("refresh") or not client_id:
        raise RuntimeError("Sessão Microsoft expirou. Entre na conta novamente.")
    tok = util.post_form(MS_TOKEN, {"client_id": client_id, "refresh_token": acc["refresh"],
                                    "grant_type": "refresh_token", "scope": MS_SCOPE})
    return ms_finish(tok)
