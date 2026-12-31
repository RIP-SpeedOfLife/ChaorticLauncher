"""Utilidades: pastas, HTTP, downloads paralelos com verificação SHA1, coordenadas Maven."""
import errno
import hashlib
import json
import os
import platform
import re
import shutil
import ssl
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

APP_NAME = "ChaorticLauncher"
APP_TITLE = "Chaortic Launcher"
APP_VERSION = "2.2.6"
USER_AGENT = f"{APP_NAME}/{APP_VERSION} (launcher pessoal)"


def base_dir() -> str:
    """Pasta onde o launcher está (funciona também quando vira .exe com PyInstaller)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource(*parts) -> str:
    """Arquivos embutidos (imagens): dentro do .exe ficam em sys._MEIPASS."""
    root = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))
    return os.path.join(root, *parts)


def _data_dir() -> str:
    """Modo portátil: uma pasta "dados" ao lado do programa (ou rodando pelo código).
    Instalado (sem "dados" ao lado): na pasta do usuário, que sempre pode ser escrita."""
    if os.environ.get("CHAORTIC_DATA"):           # versão Linux instalada define isto
        return os.environ["CHAORTIC_DATA"]
    portable = os.path.join(base_dir(), "dados")
    if not getattr(sys, "frozen", False) or os.path.isdir(portable):
        return portable
    if platform.system().lower().startswith("win"):
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(root, "Chaortic Launcher", "dados")
    if platform.system().lower() == "darwin":
        return os.path.expanduser("~/Library/Application Support/Chaortic Launcher/dados")
    root = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(root, "chaortic-launcher")


DATA = _data_dir()
VERSIONS = os.path.join(DATA, "versions")
LIBRARIES = os.path.join(DATA, "libraries")
ASSETS = os.path.join(DATA, "assets")
RUNTIMES = os.path.join(DATA, "runtime")
INSTANCES = os.path.join(DATA, "instances")
CACHE = os.path.join(DATA, "cache")

for _d in (DATA, VERSIONS, LIBRARIES, ASSETS, RUNTIMES, INSTANCES, CACHE):
    os.makedirs(_d, exist_ok=True)


def default_minecraft_dir() -> str:
    """A pasta .minecraft padrão (launcher oficial, Microsoft Store e TLauncher)."""
    if platform.system().lower().startswith("win"):
        return os.path.join(os.environ.get("APPDATA", ""), ".minecraft")
    if platform.system().lower() == "darwin":
        return os.path.expanduser("~/Library/Application Support/minecraft")
    return os.path.expanduser("~/.minecraft")


def minecraft_dir() -> str:
    """Pasta .minecraft em uso (pode ser trocada em Configurações)."""
    p = read_dict(os.path.join(DATA, "settings.json")).get("minecraft_dir")
    p = p.strip() if isinstance(p, str) else ""
    return p if p and os.path.isdir(p) else default_minecraft_dir()


# ---------------------------------------------------------------- sistema
def os_name() -> str:
    s = platform.system().lower()
    if s.startswith("win"):
        return "windows"
    if s == "darwin":
        return "osx"
    return "linux"


def os_arch() -> str:
    m = platform.machine().lower()
    if m in ("amd64", "x86_64"):
        return "x64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    return "x86"


def total_ram_mb() -> int:
    try:
        if os_name() == "windows":
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEM()
            st.dwLength = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return int(st.ullTotalPhys / 1024 / 1024)
        if os_name() == "osx":
            import subprocess
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True)
            return int(int(out.stdout.strip()) / 1024 / 1024)
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 / 1024)
    except Exception:
        return 8192


# ---------------------------------------------------------------- JSON
_write_lock = threading.Lock()


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def read_dict(path) -> dict:
    """Como read_json, para arquivos que têm de ser um objeto: outra coisa vira {} (e fica uma
    cópia do que estava lá)."""
    d = read_json(path)
    if isinstance(d, dict):
        return d
    if os.path.isfile(path):
        keep_corrupt(path)
    return {}


def keep_corrupt(path):
    """Guarda uma cópia (<arquivo>.corrompido) de um arquivo do usuário que não dá para ler,
    antes que o launcher grave outro por cima. Só na pasta de dados, fora dos caches; tokens de
    versões antigas não são copiados."""
    ap = os.path.abspath(path)
    if not ap.startswith(os.path.abspath(DATA) + os.sep) or ap.startswith(tuple(
            os.path.abspath(d) + os.sep for d in (CACHE, VERSIONS, ASSETS, LIBRARIES, RUNTIMES))):
        return
    try:
        with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            text = scrub(f.read())
        dst, i = path + ".corrompido", 2
        while os.path.exists(dst):
            with open(dst, encoding="utf-8", errors="surrogateescape", newline="") as f:
                if f.read() == text:
                    return
            dst, i = f"{path}.corrompido{i}", i + 1
        with open(dst, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(text)
    except OSError:
        pass


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        with _write_lock:
            for left in range(20, -1, -1):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:       # Windows: alguém está lendo neste instante
                    if not left:
                        raise
                    time.sleep(0.02)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ---------------------------------------------------------------- registro de erros
_SECRETS = re.compile(
    r"""(["']?(?:access_?token|refresh_?token|token|refresh|identityToken)["']?\s*[:=]\s*["']?)"""
    r"""[^\s"',}]{9,}|(Bearer\s+|XBL3\.0\s+x=|--accessToken["',\s]+)[^\s"',]+"""
    r"""|eyJ[\w-]{10,}(?:\.[\w-]*)*""", re.I)


def scrub(text) -> str:
    """Tira tokens de um texto que vai para o disco."""
    return _SECRETS.sub(lambda m: (m.group(1) or m.group(2) or "") + "********", text)


def log_error(*exc):
    """Acrescenta o erro atual (ou o passado: tipo, valor, traceback) em dados/erro.txt."""
    if not exc:
        exc = sys.exc_info()
    text = "".join(traceback.format_exception(*exc))
    print(text, file=sys.stderr)
    path = os.path.join(DATA, "erro.txt")
    try:
        if os.path.isfile(path) and os.path.getsize(path) > 1 << 19:
            os.replace(path, path + ".antigo")
        with open(path, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"==== {time.strftime('%Y-%m-%d %H:%M:%S')}  {APP_TITLE} {APP_VERSION}\n"
                    f"{scrub(text)}\n")
    except OSError:
        pass


# ---------------------------------------------------------------- HTTP
def ssl_context():
    """Certificados do sistema mais os da Mozilla (certifi). O Windows só baixa um certificado
    raiz quando um programa dele precisa; num PC novo ele falta e o Python recusava o site."""
    ctx = ssl.create_default_context()
    ctx.set_alpn_protocols(["http/1.1"])
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass                              # fica só com os do sistema
    return ctx


# vale para todo urlopen do launcher
urllib.request.install_opener(urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=ssl_context())))


def _request(url, data=None, headers=None, method=None, timeout=30):
    h = {"User-Agent": USER_AGENT}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def get_bytes(url, headers=None, retries=3) -> bytes:
    last = None
    for i in range(retries):
        try:
            with _request(url, headers=headers) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                raise
            last = e
        except Exception as e:  # rede instável
            last = e
        time.sleep(1 + i)
    raise last


def get_json(url, headers=None):
    return json.loads(get_bytes(url, headers).decode("utf-8"))


def post_json(url, payload, headers=None):
    h = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        h.update(headers)
    with _request(url, data=json.dumps(payload).encode(), headers=h, method="POST") as r:
        return json.loads(r.read().decode("utf-8"))


def post_form(url, fields: dict):
    data = urllib.parse.urlencode(fields).encode()
    h = {"Content-Type": "application/x-www-form-urlencoded"}
    with _request(url, data=data, headers=h, method="POST") as r:
        return json.loads(r.read().decode("utf-8"))


def cached_json(url, name, max_age=3600):
    """Baixa um JSON e guarda em cache; se estiver offline usa a cópia antiga."""
    path = os.path.join(CACHE, name)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age:
        d = read_json(path)
        if d is not None:
            return d
    try:
        d = get_json(url)
        write_json(path, d)
        return d
    except Exception:
        d = read_json(path)
        if d is None:
            raise
        return d


# ---------------------------------------------------------------- arquivos
SMALL_FILE = 1 << 20      # até aqui, conferir o sha1 a cada abertura é rápido


def sha1_file(path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_ok(path, sha1=None, size=None) -> bool:
    if not os.path.isfile(path):
        return False
    if size is not None and os.path.getsize(path) != size:
        return False
    if sha1:
        return sha1_file(path) == sha1.lower()
    return True


def to_trash(path, *sub):
    """Move um arquivo ou pasta para dados/lixeira/<sub>/<data e hora>. Nunca escreve por cima
    do que já está lá. Devolve a pasta de destino."""
    stamp = os.path.join(DATA, "lixeira", *sub, time.strftime("%Y%m%d-%H%M%S"))
    name, dest, i = os.path.basename(path.rstrip("\\/")), stamp, 2
    while os.path.lexists(os.path.join(dest, name)):
        dest, i = f"{stamp}-{i}", i + 1
    os.makedirs(dest, exist_ok=True)
    try:
        move_whole(path, os.path.join(dest, name))
    except OSError:
        try:
            os.rmdir(dest)                # só sai se estiver vazia
        except OSError:
            pass
        raise
    return dest


def move_whole(src, dst):
    """Move de uma vez só. Com algum arquivo em uso dá erro e nada muda (shutil.move copiaria e
    apagaria a origem pela metade). Só copia quando o destino é outro disco."""
    try:
        os.rename(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        shutil.move(src, dst)


def _local_twin(path):
    """Mesmo arquivo dentro da .minecraft (bibliotecas, assets e jars são idênticos)."""
    ap = os.path.abspath(path)
    for sub in ("libraries", "assets", "versions"):
        base = os.path.join(DATA, sub) + os.sep
        if ap.startswith(base):
            return os.path.join(minecraft_dir(), sub, ap[len(base):])
    return None


def _reuse_local(path, sha1, size):
    twin = _local_twin(path)
    if not twin or not (sha1 or size) or not file_ok(twin, sha1, size):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
        os.link(twin, tmp)  # hardlink: não ocupa espaço extra
    except OSError:
        shutil.copyfile(twin, tmp)
    os.replace(tmp, path)
    return True


def download_file(url, path, sha1=None, size=None):
    if file_ok(path, sha1, size):
        return False
    # o arquivo antigo só sai quando o novo já está completo e conferido (os.replace)
    if _reuse_local(path, sha1, size):
        return True
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get_bytes(url)
    if sha1 and hashlib.sha1(data).hexdigest() != sha1.lower():
        data = get_bytes(url)  # uma segunda tentativa
        if hashlib.sha1(data).hexdigest() != sha1.lower():
            raise IOError(f"SHA1 não confere: {url}")
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return True


class Progress:
    """Callback simples: progress(texto, fração 0..1)."""

    def __init__(self, cb=None):
        self.cb = cb or (lambda text, frac: None)

    def __call__(self, text, frac=None):
        try:
            self.cb(text, frac)
        except Exception:
            pass


def download_many(jobs, progress: Progress, label="Baixando", workers=16):
    """jobs = [(url, path, sha1, size), ...] — baixa em paralelo."""
    uniq = {}
    for j in jobs:  # o mesmo arquivo pode aparecer várias vezes (assets com nomes diferentes)
        uniq.setdefault(os.path.normcase(os.path.abspath(j[1])), j)
    # se o tamanho bate, ainda verificamos o sha1 somente dos arquivos pequenos (rápido)
    todo = [j for j in uniq.values() if not file_ok(
        j[1], j[2] if len(j) > 3 and (j[3] or SMALL_FILE) < SMALL_FILE else None,
        j[3] if len(j) > 3 else None)]
    total = len(todo)
    if total == 0:
        return
    done = 0
    lock = threading.Lock()
    errors = []

    def work(j):
        url, path = j[0], j[1]
        sha1 = j[2] if len(j) > 2 else None
        size = j[3] if len(j) > 3 else None
        download_file(url, path, sha1, size)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, j): j for j in todo}
        for fut in as_completed(futs):
            try:
                fut.result()
            except Exception as e:
                j = futs[fut]
                # sem internet, um arquivo do tamanho certo continua sendo usado
                if not (len(j) > 3 and j[3] and file_ok(j[1], None, j[3])):
                    errors.append(f"{j[0]}: {e}")
            with lock:
                done += 1
                progress(f"{label} ({done}/{total})", done / total)
    if errors:
        raise IOError(f"{len(errors)} arquivo(s) falharam. Primeiro erro: {errors[0]}")


# ---------------------------------------------------------------- Maven
def maven_path(name: str) -> str:
    """'g.r.p:artifact:ver[:classifier][@ext]' -> 'g/r/p/artifact/ver/artifact-ver[-classifier].ext'"""
    ext = "jar"
    if "@" in name:
        name, ext = name.split("@", 1)
    parts = name.split(":")
    group, art, ver = parts[0], parts[1], parts[2]
    cls = parts[3] if len(parts) > 3 else None
    fname = f"{art}-{ver}" + (f"-{cls}" if cls else "") + f".{ext}"
    return "/".join(group.split(".") + [art, ver, fname])


def lib_key(name: str) -> str:
    """Chave para remover bibliotecas duplicadas (grupo:artefato[:classifier])."""
    base = name.split("@")[0].split(":")
    return ":".join(base[:2] + base[3:])


def safe_name(s: str) -> str:
    bad = '<>:"/\\|?*'
    # no Windows o Java não abre numa pasta com emoji no nome
    top = 0xFFFF if os_name() == "windows" else 0x10FFFF
    s = "".join("_" if c in bad or not 32 <= ord(c) <= top else c for c in s)
    # o Windows ignora ponto e espaço no fim do nome; 60 letras cabem no limite dos caminhos
    return s.strip(" .")[:60].strip(" .") or "instancia"


# ---------------------------------------------------------------- argumentos do Java
def split_args(text):
    """Separa os argumentos digitados pelo usuário; aspas juntam o que tem espaço."""
    return [a.replace('"', "") for a in re.findall(r'(?:"[^"]*"|[^\s"])+', text or "")]


def java_flags(xmx, xms, tuned, extra):
    """Memória + flags do launcher + as do usuário, que têm a preferência: com outro coletor de
    lixo as do G1 saem (o Java não abre com dois), e -Xmx/-Xms dele valem."""
    extra = split_args(extra)
    mem = [] if any(a.startswith("-Xmx") for a in extra) else [f"-Xmx{xmx}M"]
    if mem and not any(a.startswith("-Xms") for a in extra):
        mem.append(f"-Xms{xms}M")
    if any(re.fullmatch(r"-XX:\+Use\w*GC", a) and a not in tuned or a == "-XX:-UseG1GC"
           for a in extra):
        tuned = [a for a in tuned if not re.match(r"-XX:(\+Use(G1|Z)GC$|G1)", a)]
    return mem + list(tuned) + extra
