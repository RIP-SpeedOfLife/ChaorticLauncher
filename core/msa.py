"""Login Microsoft do próprio launcher (código em microsoft.com/link), sem outro programa.

Precisa do "Client ID" de um app cadastrado na Microsoft e aprovado para a API do Minecraft
(passo a passo em docs/LOGIN_MICROSOFT.md). O ID é público, não é senha. Enquanto CLIENT_ID está
vazio, dá para testar com o valor "ms_client_id" das configurações.

O token do jogo fica só na memória. A chave de renovação só vai para o disco criptografada pelo
Windows (DPAPI: só este usuário, neste PC, abre). Nos outros sistemas ela também fica só na
memória, e o login vale até fechar o launcher."""
import base64
import json
import os
import re
import threading
import time
import urllib.error
import uuid

from . import util

CLIENT_ID = ""
KEYS = os.path.join(util.DATA, "msa.json")
AUTHORITY = "https://login.microsoftonline.com/consumers/oauth2/v2.0"
SCOPE = "XboxLive.signin offline_access"
XBL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC = "https://api.minecraftservices.com"
AGAIN = "Entre de novo em Contas → Entrar com Microsoft."

_lock = threading.RLock()
_refresh = {}            # uuid -> chave de renovação
_sessions = {}           # uuid -> (sessão, validade)


class NotOwned(RuntimeError):
    """A conta entrou, mas não tem o jogo."""


def client_id() -> str:
    if CLIENT_ID:
        return CLIENT_ID
    v = util.read_dict(os.path.join(util.DATA, "settings.json")).get("ms_client_id")
    return v if isinstance(v, str) and good_id(v) else ""


def good_id(v) -> bool:
    return isinstance(v, str) and bool(re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", v))


# ---------------------------------------------------------------- pedidos
def _post(send, url, body):
    """(código HTTP, resposta). Erro de rede vira uma mensagem simples; nada da resposta vai ao log."""
    try:
        return 200, send(url, body)
    except urllib.error.HTTPError as e:
        code = e.code
        try:
            d = json.loads(e.read().decode("utf-8"))
        except (OSError, ValueError):
            d = {}
        e.close()
        return code, d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        pass
    raise RuntimeError("Não consegui falar com a Microsoft. Confira a internet e tente de novo.")


def _fail(what, code):
    return RuntimeError(f"{what} não respondeu como esperado (erro {code}). Tente de novo daqui a pouco.")


def start():
    """Pede o código: {"code", "url", "device", "every", "until"}."""
    code, d = _post(util.post_form, AUTHORITY + "/devicecode", {"client_id": client_id(), "scope": SCOPE})
    if code != 200 or not d.get("device_code"):
        if d.get("error") in ("unauthorized_client", "invalid_client", "invalid_request"):
            raise RuntimeError("A Microsoft não aceitou o cadastro do launcher. Confira o Client ID e se "
                               "\"Permitir fluxos de cliente público\" está ligado.")
        raise _fail("A Microsoft", code)
    return {"code": d["user_code"], "url": d["verification_uri"], "device": d["device_code"],
            "every": max(1, int(d.get("interval", 5))), "until": time.time() + int(d.get("expires_in", 900))}


def wait(login, cancelled=lambda: False, sleep=time.sleep):
    """Espera a pessoa entrar no site. Devolve a sessão, ou None se foi cancelado."""
    every = login["every"]
    while time.time() < login["until"]:
        for _ in range(every * 2):
            if cancelled():
                return None
            sleep(0.5)
        code, d = _post(util.post_form, AUTHORITY + "/token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": client_id(), "device_code": login["device"]})
        err = d.get("error")
        if code == 200 and d.get("access_token"):
            return None if cancelled() else _open(d)
        if err == "slow_down":
            every += 5
        elif err == "authorization_declined":
            raise RuntimeError("O login foi recusado no site da Microsoft.")
        elif err == "expired_token":
            break
        elif err != "authorization_pending" and code < 500:
            raise _fail("A Microsoft", code)
    raise RuntimeError("O código venceu. Peça outro e tente de novo.")


XERR = {2148916233: "Esta conta Microsoft ainda não tem perfil do Xbox. Crie um em xbox.com e tente de novo.",
        2148916235: "O Xbox Live não funciona no país desta conta.",
        2148916236: "A Microsoft pede para confirmar a idade desta conta em xbox.com.",
        2148916237: "A Microsoft pede para confirmar a idade desta conta em xbox.com.",
        2148916238: "Conta de menor de idade: um adulto precisa adicionar ela a uma família da Microsoft "
                    "(account.microsoft.com/family)."}


def _open(tokens):
    """Tokens da Microsoft -> Xbox -> Minecraft. Guarda e devolve a sessão."""
    code, d = _post(util.post_json, XBL, {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                       "RpsTicket": "d=" + tokens["access_token"]},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    if code != 200:
        raise _fail("O Xbox Live", code)
    code, d = _post(util.post_json, XSTS, {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [d["Token"]]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    if code != 200:
        raise RuntimeError(XERR[d["XErr"]]) if d.get("XErr") in XERR else _fail("O Xbox Live", code)
    code, m = _post(util.post_json, MC + "/authentication/login_with_xbox", {
        "identityToken": f"XBL3.0 x={d['DisplayClaims']['xui'][0]['uhs']};{d['Token']}"})
    if code == 403:
        raise RuntimeError("A Microsoft ainda não aprovou o Chaortic Launcher para usar a conta do Minecraft. "
                           "Por enquanto, entre pelo Horizon.")
    if code != 200:
        raise _fail("O Minecraft", code)
    code, p = _post(lambda url, h: util.get_json(url, h), MC + "/minecraft/profile",
                    {"Authorization": "Bearer " + m["access_token"]})
    if code == 404:
        raise NotOwned("Esta conta não tem o Minecraft Java, ou ainda não escolheu o nome do jogador "
                       "em minecraft.net.")
    if code != 200:
        raise _fail("O Minecraft", code)
    s = {"name": p["name"], "uuid": str(uuid.UUID(p["id"])), "token": m["access_token"], "xuid": "0"}
    with _lock:
        _sessions[s["uuid"]] = (s, time.time() + int(m.get("expires_in", 86400)) - 600)
        if tokens.get("refresh_token"):
            _keep(s["uuid"], tokens["refresh_token"])
    return s


def session(who):
    """Sessão para jogar: a da memória, ou uma nova com a chave guardada."""
    with _lock:
        s, until = _sessions.get(who, (None, 0))
        if s and time.time() < until:
            return s
        key = _refresh.get(who) or _read(who)
        if not key or not client_id():
            raise RuntimeError("O login desta conta não está mais guardado. " + AGAIN)
        code, d = _post(util.post_form, AUTHORITY + "/token", {
            "grant_type": "refresh_token", "client_id": client_id(), "refresh_token": key, "scope": SCOPE})
        if d.get("error") in ("invalid_grant", "interaction_required"):
            forget(who)
            raise RuntimeError("O login desta conta venceu. " + AGAIN)
        if code != 200 or not d.get("access_token"):
            raise _fail("A Microsoft", code)
        if d.get("refresh_token"):       # a chave troca a cada uso: guarda antes do resto
            _keep(who, d["refresh_token"])
        s = _open(d)
        if s["uuid"] != who:
            raise RuntimeError("A Microsoft devolveu outra conta. " + AGAIN)
        return s


# ---------------------------------------------------------------- chave guardada
def _keep(who, key):
    _refresh[who] = key
    box = _dpapi(key.encode(), True)
    if box:
        d = util.read_dict(KEYS)
        d[who] = base64.b64encode(box).decode()
        util.write_json(KEYS, d)


def _read(who):
    v = util.read_dict(KEYS).get(who)
    try:
        raw = _dpapi(base64.b64decode(v), False) if isinstance(v, str) else None
        return raw.decode() if raw else None
    except ValueError:
        return None


def forget(who):
    with _lock:
        _refresh.pop(who, None)
        _sessions.pop(who, None)
        d = util.read_dict(KEYS)
        if d.pop(who, None) is not None:
            util.write_json(KEYS, d)


def _dpapi(data, lock):
    """Fecha (lock) ou abre com a chave do usuário do Windows. None = não deu."""
    if os.name != "nt" or not data:
        return None
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]
    buf = ctypes.create_string_buffer(data, len(data))
    src, dst = Blob(len(data), ctypes.addressof(buf)), Blob()
    crypt = ctypes.WinDLL("crypt32")
    f = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    f.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                  wintypes.DWORD, ctypes.POINTER(Blob)]
    if not f(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):     # 1 = sem janelas
        return None
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(dst.data)
