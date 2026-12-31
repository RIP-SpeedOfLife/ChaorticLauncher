"""Rede dos servidores e mundos.

Modos de um servidor do launcher (cfg["net_mode"]):
  * "tunnel": IP escondido. O servidor só escuta em 127.0.0.1 (a porta NÃO fica aberta para
    a internet nem para a rede) e o agente oficial do playit.gg leva os amigos até ele.
  * "lan":    só a rede de casa (Wi-Fi/cabo). Nada é aberto no roteador.
  * "open":   aberto na internet pelo seu IP: o launcher pede ao roteador (UPnP) para abrir a
    porta enquanto o servidor estiver ligado e fecha quando desliga. Mostra o seu IP.

Para os amigos que usam o Chaortic: um "código de convite" (CHAOS-...) guarda o nome e o
endereço. Quem cola o código pode (1) colocar o servidor na lista de Multijogador da instância
e/ou (2) ver o servidor em "Jogos em LAN", como se estivesse na mesma casa (ponte LAN).

Mundos singleplayer: o mod e4mc transforma "Abrir para LAN" num endereço público."""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import threading
import time
import urllib.request
from xml.etree import ElementTree

from . import util

TOOLS = os.path.join(util.DATA, "tools", "playit")
PLAYIT_REPO = "https://api.github.com/repos/playit-cloud/playit-agent/releases/latest"
PLAYIT_SIGNER = "Developed Methods LLC"
NO_WINDOW = 0x08000000
LAN_GROUP, LAN_PORT = "224.0.2.60", 4445
UPNP_LEASE = 3600        # segundos; renovado enquanto o servidor estiver ligado
# api.playit.gg, www.playit.gg etc. são do próprio serviço, não endereços de túnel
ADDR_RE = re.compile(r"(?<![\w.-])((?!(?:api|www|ping|control|login|support|blog|status)\.)"
                     r"[a-z0-9.-]+\.(?:joinmc\.link|ply\.gg|playit\.gg|playit\.plus)"
                     r"(?::\d{2,5})?)\b", re.I)
CLAIM_RE = re.compile(r"https://playit\.gg/claim/[A-Za-z0-9_-]+")


# ------------------------------------------------------------------ código de convite
def make_code(name, address):
    raw = json.dumps({"n": name, "a": address}, separators=(",", ":")).encode()
    return "CHAOS-" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def format_address(info):
    """Endereço como se digita no Minecraft (a porta padrão não aparece)."""
    host = f"[{info['host']}]" if ":" in info["host"] else info["host"]
    return host if info["port"] == 25565 else f"{host}:{info['port']}"


def parse_code(text):
    """Aceita CHAOS-..., ou um endereço puro (host, host:porta). Devolve {name, host, port}.
    Qualquer coisa inválida (ou vazia) vira ValueError."""
    t = (text or "").strip()
    if t.upper().startswith("CHAOS-"):
        b = t[6:]
        b += "=" * (-len(b) % 4)
        try:
            d = json.loads(base64.urlsafe_b64decode(b.encode()).decode())
        except ValueError:
            d = None
        if not isinstance(d, dict) or not isinstance(d.get("a"), str) or \
                not isinstance(d.get("n") or "", str):
            raise ValueError("Código ou endereço inválido.")
        name, addr = d.get("n") or "Servidor de amigo", d["a"]
    else:
        name, addr = "Servidor de amigo", t
    addr = addr.strip().replace("minecraft://", "")
    if not re.match(r"^[A-Za-z0-9.\-\[\]:]+$", addr) or not re.search(r"[A-Za-z0-9]", addr):
        raise ValueError("Código ou endereço inválido.")
    host, port = addr, 25565
    v6 = re.match(r"^\[([0-9A-Fa-f:.]+)\](?::(\d+))?$", addr)
    if v6:
        host, port = v6.group(1), int(v6.group(2) or 25565)
    elif addr.count(":") == 1:
        host, p = addr.split(":")
        if not p.isdigit():
            raise ValueError("Porta inválida.")
        port = int(p)
    if not host.strip(".-"):
        raise ValueError("Código ou endereço inválido.")
    if not (0 < port < 65536):
        raise ValueError("Porta inválida.")
    return {"name": name[:40], "host": host, "port": port}


# ------------------------------------------------------------------ playit.gg (túnel)
def playit_exe():
    name = "playit.exe" if util.os_name() == "windows" else "playit"
    return os.path.join(TOOLS, name)


def _signature_ok(path):
    """Windows: confere a assinatura digital do playit (empresa que faz o playit.gg)."""
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath $env:CHAORTIC_SIG_FILE; "
          "\"$($s.Status)|$($s.SignerCertificate.Subject)\"")
    env = dict(os.environ, CHAORTIC_SIG_FILE=path)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                       text=True, env=env, creationflags=NO_WINDOW, timeout=60)
    status, _, subject = r.stdout.strip().partition("|")
    return status == "Valid" and PLAYIT_SIGNER in subject


def ensure_playit(progress):
    """Baixa o agente oficial (GitHub do playit) se ainda não tiver. Só Windows/Linux x64."""
    exe = playit_exe()
    if os.path.isfile(exe):
        return exe
    os_ = util.os_name()
    want = {"windows": "playit-windows-x86_64-signed.exe",
            "linux": "playit-linux-amd64"}.get(os_)
    if not want:
        raise RuntimeError("Túnel automático só no Windows e Linux x64.")
    rel = util.get_json(PLAYIT_REPO)
    asset = next((a for a in rel.get("assets", []) if a["name"] == want), None)
    if not asset:
        raise RuntimeError("Não achei o programa do playit.gg para este sistema.")
    os.makedirs(TOOLS, exist_ok=True)
    tmp = exe + ".baixando"
    progress(f"Baixando o playit.gg {rel.get('tag_name', '')}...", None)
    util.download_file(asset["browser_download_url"], tmp)
    if os_ == "windows" and not _signature_ok(tmp):
        os.remove(tmp)
        raise RuntimeError("O arquivo do playit.gg não tem a assinatura oficial. Não vou usar.")
    if os_ != "windows":
        os.chmod(tmp, 0o755)
    os.replace(tmp, exe)
    return exe


class Playit:
    """Agente do playit.gg rodando junto com o launcher (modo portátil: nada é instalado no
    Windows e o túnel fica online só enquanto o launcher estiver aberto)."""

    def __init__(self):
        self.proc = None
        self.lines = []
        self.claim_url = None
        self.addresses = []
        self.listeners = []
        self._starting = threading.Lock()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, progress=lambda *a: None):
        with self._starting:              # dois servidores ligando juntos: um agente só
            self._start(progress)

    def _start(self, progress):
        if self.alive():
            return
        exe = ensure_playit(progress)
        self.lines, self.claim_url, self.addresses = [], None, []
        self.proc = subprocess.Popen([exe, "--stdout"], cwd=TOOLS, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, encoding="utf-8", errors="replace",
                                     creationflags=NO_WINDOW if util.os_name() == "windows"
                                     else 0)
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        for line in self.proc.stdout:
            line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line)
            self.lines.append(line)
            if len(self.lines) > 2000:
                del self.lines[:500]
            m = CLAIM_RE.search(line)
            if m:
                self.claim_url = m.group(0)
            for a in ADDR_RE.findall(line):
                if a not in self.addresses:
                    self.addresses.append(a)
            for cb in list(self.listeners):
                try:
                    cb(line)
                except Exception:
                    pass
        for cb in list(self.listeners):
            try:
                cb(None)
            except Exception:
                pass

    def stop(self):
        if self.alive():
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


PLAYIT = Playit()


# ------------------------------------------------------------------ ponte LAN (para amigos)
def _local_ips():
    ips = {"127.0.0.1", "::1"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ips.add(info[4][0])
    except OSError:
        pass
    ips.add(lan_ip())
    return ips


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ------------------------------------------------------------------ DNS (registro SRV)
def _srv_windows(name):
    import ctypes

    class SRV(ctypes.Structure):
        _fields_ = [("pNext", ctypes.c_void_p), ("pName", ctypes.c_wchar_p),
                    ("wType", ctypes.c_ushort), ("wDataLength", ctypes.c_ushort),
                    ("flags", ctypes.c_ulong), ("ttl", ctypes.c_ulong),
                    ("reserved", ctypes.c_ulong), ("target", ctypes.c_wchar_p),
                    ("priority", ctypes.c_ushort), ("weight", ctypes.c_ushort),
                    ("port", ctypes.c_ushort), ("pad", ctypes.c_ushort)]
    dns = ctypes.WinDLL("dnsapi")
    first = ctypes.c_void_p()
    if dns.DnsQuery_W(ctypes.c_wchar_p(name), 33, 0, None, ctypes.byref(first), None):
        return []
    out, p = [], first.value
    try:
        while p:
            r = ctypes.cast(p, ctypes.POINTER(SRV)).contents
            if r.wType == 33:
                out.append((r.priority, -r.weight, r.target, r.port))
            p = r.pNext
    finally:
        dns.DnsRecordListFree(first, 1)
    return out


def _dns_name(data, i):
    """Nome dentro de uma resposta DNS (com ponteiros). Devolve (nome, posição depois dele)."""
    parts, end = [], None
    for _ in range(128):
        n = data[i]
        if n >= 0xC0:
            end = end or i + 2
            i = (n & 0x3F) << 8 | data[i + 1]
        elif n == 0:
            return ".".join(parts), end or i + 1
        else:
            parts.append(data[i + 1:i + 1 + n].decode("ascii", "replace"))
            i += 1 + n
    raise ValueError("resposta DNS inválida")


def _srv_answers(data, qid):
    if len(data) < 12 or struct.unpack(">H", data[:2])[0] != qid:
        return []
    qd, an = struct.unpack(">HH", data[4:8])
    i, out = 12, []
    for _ in range(qd):
        i = _dns_name(data, i)[1] + 4
    for _ in range(an):
        i = _dns_name(data, i)[1]
        typ, _cls, _ttl, size = struct.unpack(">HHIH", data[i:i + 10])
        i += 10
        if typ == 33:
            pri, weight, port = struct.unpack(">HHH", data[i:i + 6])
            out.append((pri, -weight, _dns_name(data, i + 6)[0], port))
        i += size
    return out


def _srv_resolv(name):
    """Mac/Linux: pergunta ao servidor de DNS de /etc/resolv.conf."""
    with open("/etc/resolv.conf", encoding="utf-8", errors="replace") as f:
        servers = re.findall(r"(?m)^\s*nameserver\s+([0-9.]+)\s*$", f.read())
    qid = int.from_bytes(os.urandom(2), "big")
    q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + b"".join(
        bytes([len(x)]) + x.encode("ascii") for x in name.split(".")) + b"\0\0\x21\0\1"
    for ip in servers[:2]:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(3)
            try:
                s.connect((ip, 53))
                s.send(q)
                return _srv_answers(s.recv(4096), qid)
            except socket.timeout:
                pass
    return []


def resolve_srv(host, port):
    """Como o Minecraft: na porta padrão, _minecraft._tcp.<host> pode apontar para outro
    endereço (é assim no playit.gg). Sem registro, devolve o que recebeu."""
    if port != 25565 or ":" in host or re.fullmatch(r"[0-9.]+", host) or "." not in host:
        return host, port
    try:
        found = (_srv_windows if util.os_name() == "windows" else _srv_resolv)(
            "_minecraft._tcp." + host.rstrip("."))
        if found:
            _p, _w, target, p = min(found)
            if target.strip("."):
                return target.rstrip("."), p
    except (OSError, ValueError, IndexError, struct.error, UnicodeError, AttributeError):
        pass
    return host, port


class LanBridge:
    """Faz um servidor remoto aparecer em "Jogos em LAN" deste PC.
    Proxy local -> endereço do amigo, e anúncio LAN do Minecraft (224.0.2.60:4445).
    Só aceita conexões deste próprio PC."""

    def __init__(self, name, host, port):
        self.name, self.host, self.port = name, host, port
        self.stop_ev = threading.Event()
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("0.0.0.0", 0))
        self.srv.listen(8)
        self.local_port = self.srv.getsockname()[1]
        self.allowed = _local_ips()
        self.conns = 0

    def start(self):
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._announce, daemon=True).start()
        return self

    def _announce(self):
        motd = f"{self.name} (via Chaortic)".replace("[", "(").replace("]", ")")
        msg = f"[MOTD]{motd}[/MOTD][AD]{self.local_port}[/AD]".encode("utf-8")
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 1)
        while not self.stop_ev.is_set():
            try:
                s.sendto(msg, (LAN_GROUP, LAN_PORT))
            except OSError:
                pass
            self.stop_ev.wait(1.5)
        s.close()

    def _accept(self):
        self.srv.settimeout(1.0)
        while not self.stop_ev.is_set():
            try:
                c, addr = self.srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if addr[0] not in self.allowed and not addr[0].startswith("127."):
                c.close()
                continue
            threading.Thread(target=self._pipe_pair, args=(c,), daemon=True).start()

    def _pipe_pair(self, c):
        try:
            r = socket.create_connection(resolve_srv(self.host, self.port), timeout=15)
            r.settimeout(None)
        except OSError:
            c.close()
            return
        self.conns += 1

        def pipe(a, b):
            try:
                while True:
                    data = a.recv(65536)
                    if not data:
                        break
                    b.sendall(data)
            except OSError:
                pass
            finally:
                for x in (a, b):
                    try:
                        x.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    x.close()
        threading.Thread(target=pipe, args=(c, r), daemon=True).start()
        pipe(r, c)
        self.conns -= 1

    def stop(self):
        self.stop_ev.set()
        try:
            self.srv.close()
        except OSError:
            pass


def ping(host, port, timeout=5):
    try:
        with socket.create_connection(resolve_srv(host, port), timeout=timeout):
            return True
    except OSError:
        return False


# ------------------------------------------------------------------ lista do Multijogador
def add_to_server_list(game_dir, name, address):
    """Coloca o servidor no topo de servers.dat (lista do Multijogador). Faz backup."""
    from . import nbt
    path = os.path.join(game_dir, "servers.dat")
    if os.path.isfile(path):
        try:
            root, info = nbt.load(path)
            if root.type != nbt.COMPOUND:
                raise ValueError(path)
        except Exception as e:
            raise ValueError("A lista do Multijogador desta instância (servers.dat) está "
                             "estragada. Não mexi nela: renomeie ou apague o arquivo e tente de "
                             "novo.") from e
    else:
        root = nbt.Tag(nbt.COMPOUND, {"servers": nbt.Tag(nbt.LIST, [], nbt.COMPOUND)})
        info = {"name": "", "compression": "none", "path": path}
    lst = root.value.get("servers")
    if lst is None or lst.type != nbt.LIST:
        lst = nbt.Tag(nbt.LIST, [], nbt.COMPOUND)
        root.value["servers"] = lst
    lst.elem = nbt.COMPOUND
    lst.value = [s for s in lst.value if s.get("ip") is None or s.get("ip").value != address]
    lst.value.insert(0, nbt.Tag(nbt.COMPOUND, {
        "name": nbt.Tag(nbt.STRING, name), "ip": nbt.Tag(nbt.STRING, address),
        "acceptTextures": nbt.Tag(nbt.BYTE, 1)}))
    os.makedirs(game_dir, exist_ok=True)
    nbt.save(root, info, path)
    return path


# ------------------------------------------------------------------ UPnP (modo aberto)
def _ssdp():
    msg = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\n"
           "MX: 2\r\nST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n\r\n").encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.settimeout(3)
    s.sendto(msg, ("239.255.255.250", 1900))
    try:
        while True:
            data, _ = s.recvfrom(4096)
            m = re.search(rb"(?im)^location:\s*(\S+)", data)
            if m:
                return m.group(1).decode()
    except socket.timeout:
        return None
    finally:
        s.close()


def _igd():
    loc = _ssdp()
    if not loc:
        raise RuntimeError("O roteador não respondeu ao UPnP (está desligado nele?).")
    with urllib.request.urlopen(loc, timeout=5) as r:
        xml = ElementTree.fromstring(r.read())
    ns = {"d": "urn:schemas-upnp-org:device-1-0"}
    for svc in xml.iter("{urn:schemas-upnp-org:device-1-0}service"):
        st = svc.findtext("d:serviceType", namespaces=ns) or ""
        if "WANIPConnection" in st or "WANPPPConnection" in st:
            ctrl = svc.findtext("d:controlURL", namespaces=ns)
            base = re.match(r"^(https?://[^/]+)", loc).group(1)
            return (ctrl if ctrl.startswith("http") else base + ctrl), st
    raise RuntimeError("O roteador não tem o serviço de abrir portas (UPnP).")


def _soap(action, args):
    url, st = _igd()
    body = "".join(f"<{k}>{v}</{k}>" for k, v in args)
    env = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"'
           f' s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
           f'<u:{action} xmlns:u="{st}">{body}</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(url, data=env.encode(), headers={
        "Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{st}#{action}"'})
    with urllib.request.urlopen(req, timeout=6) as r:
        return r.read().decode("utf-8", "replace")


def upnp_open(port, desc="Chaortic Launcher"):
    """Abre a porta por UPNP_LEASE segundos (quem chama renova): se o PC cair, ela fecha
    sozinha. Alguns roteadores só aceitam sem prazo (0)."""
    def ask(lease):
        _soap("AddPortMapping", [("NewRemoteHost", ""), ("NewExternalPort", port),
                                 ("NewProtocol", "TCP"), ("NewInternalPort", port),
                                 ("NewInternalClient", lan_ip()), ("NewEnabled", 1),
                                 ("NewPortMappingDescription", desc),
                                 ("NewLeaseDuration", lease)])
    try:
        ask(UPNP_LEASE)
    except util.urllib.error.HTTPError:
        ask(0)
    return public_ip()


def upnp_close(port):
    try:
        _soap("DeletePortMapping", [("NewRemoteHost", ""), ("NewExternalPort", port),
                                    ("NewProtocol", "TCP")])
        return True
    except Exception:
        return False


def public_ip():
    """IP público pelo próprio roteador (sem sites de terceiros)."""
    try:
        r = _soap("GetExternalIPAddress", [])
        m = re.search(r"<NewExternalIPAddress>([^<]+)<", r)
        return m.group(1) if m else None
    except Exception:
        return None
