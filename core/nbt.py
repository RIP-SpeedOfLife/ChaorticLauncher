"""Leitor/gravador de NBT (o formato dos arquivos .dat do Minecraft: player data, level.dat...).

Cada valor vira um Tag(tipo, valor). Compound -> dict (ordem preservada), List -> Tag com
.elem (tipo dos itens) e valor = lista de Tag. Lê e grava gzip, zlib ou sem compressão,
mantendo a mesma compressão do arquivo original."""
import gzip
import io
import os
import shutil
import struct
import time
import zlib

END, BYTE, SHORT, INT, LONG, FLOAT, DOUBLE, BYTE_ARRAY, STRING, LIST, COMPOUND, INT_ARRAY, \
    LONG_ARRAY = range(13)
NAMES = {END: "End", BYTE: "Byte", SHORT: "Short", INT: "Int", LONG: "Long", FLOAT: "Float",
         DOUBLE: "Double", BYTE_ARRAY: "Byte[]", STRING: "String", LIST: "List",
         COMPOUND: "Compound", INT_ARRAY: "Int[]", LONG_ARRAY: "Long[]"}
_NUM = {BYTE: ">b", SHORT: ">h", INT: ">i", LONG: ">q", FLOAT: ">f", DOUBLE: ">d"}
_ARR = {BYTE_ARRAY: ">b", INT_ARRAY: ">i", LONG_ARRAY: ">q"}
RANGES = {BYTE: (-2 ** 7, 2 ** 7 - 1), SHORT: (-2 ** 15, 2 ** 15 - 1),
          INT: (-2 ** 31, 2 ** 31 - 1), LONG: (-2 ** 63, 2 ** 63 - 1)}


class Tag:
    __slots__ = ("type", "value", "elem")

    def __init__(self, type_, value, elem=END):
        self.type, self.value, self.elem = type_, value, elem

    def __repr__(self):
        return f"Tag({NAMES[self.type]}, {self.value!r})"

    # atalhos para ler compound/list
    def __getitem__(self, k):
        return self.value[k]

    def get(self, k, default=None):
        if self.type == COMPOUND:
            return self.value.get(k, default)
        return default

    def py(self):
        """Valor Python simples (para mostrar)."""
        if self.type == COMPOUND:
            return {k: v.py() for k, v in self.value.items()}
        if self.type == LIST:
            return [v.py() for v in self.value]
        return self.value


# ---------------------------------------------------------------- strings (UTF-8 modificado)
def _dec_str(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        # Java: nulo como C0 80 e caracteres fora do BMP como pares de surrogates (CESU-8)
        return b.replace(b"\xc0\x80", b"\x00").decode("utf-8", "surrogatepass").encode(
            "utf-16", "surrogatepass").decode("utf-16")


def _enc_str(s):
    out = bytearray()
    for ch in s:
        o = ord(ch)
        if o == 0:
            out += b"\xc0\x80"
        elif o > 0xFFFF:
            for u in struct.unpack("<2H", ch.encode("utf-16-le")):
                out += chr(u).encode("utf-8", "surrogatepass")
        else:
            out += ch.encode("utf-8", "surrogatepass")
    return bytes(out)


# ---------------------------------------------------------------- leitura
class _Reader:
    def __init__(self, data):
        self.b = data
        self.i = 0

    def take(self, n):
        if self.i + n > len(self.b):
            raise ValueError("Arquivo NBT cortado/corrompido.")
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def num(self, fmt):
        size = struct.calcsize(fmt)
        return struct.unpack(fmt, self.take(size))[0]

    def string(self):
        return _dec_str(self.take(self.num(">H")))

    def payload(self, t, depth=0):
        if depth > 512:
            raise ValueError("NBT aninhado demais.")
        if t in _NUM:
            return Tag(t, self.num(_NUM[t]))
        if t in _ARR:
            n = self.num(">i")
            fmt = _ARR[t]
            size = struct.calcsize(fmt)
            return Tag(t, list(struct.unpack(f">{n}{fmt[1]}", self.take(n * size))))
        if t == STRING:
            return Tag(t, self.string())
        if t == LIST:
            elem = self.num(">b")
            n = self.num(">i")
            return Tag(t, [self.payload(elem, depth + 1) for _ in range(max(0, n))], elem)
        if t == COMPOUND:
            d = {}
            while True:
                ct = self.num(">b")
                if ct == END:
                    break
                name = self.string()
                d[name] = self.payload(ct, depth + 1)
            return Tag(t, d)
        raise ValueError(f"Tipo NBT desconhecido: {t}")


def loads(data):
    """bytes (já descomprimidos) -> (nome da raiz, Tag)."""
    r = _Reader(data)
    t = r.num(">b")
    if t != COMPOUND:
        raise ValueError("Isso não parece um arquivo NBT.")
    name = r.string()
    return name, r.payload(t)


def _decompress(raw):
    if raw[:2] == b"\x1f\x8b":
        return gzip.decompress(raw), "gzip"
    if raw[:1] == b"\x78":
        try:
            return zlib.decompress(raw), "zlib"
        except zlib.error:
            pass
    return raw, "none"


def load(path):
    """Retorna (raiz Tag, info) — info guarda nome e compressão para gravar igual."""
    with open(path, "rb") as f:
        raw = f.read()
    data, comp = _decompress(raw)
    name, root = loads(data)
    return root, {"name": name, "compression": comp, "path": path}


# ---------------------------------------------------------------- escrita
def _w_payload(out, tag):
    t = tag.type
    if t in _NUM:
        out.write(struct.pack(_NUM[t], tag.value))
    elif t in _ARR:
        fmt = _ARR[t]
        out.write(struct.pack(">i", len(tag.value)))
        out.write(struct.pack(f">{len(tag.value)}{fmt[1]}", *tag.value))
    elif t == STRING:
        b = _enc_str(tag.value)
        out.write(struct.pack(">H", len(b)))
        out.write(b)
    elif t == LIST:
        elem = tag.elem if tag.value or tag.elem else END
        if tag.value:
            elem = tag.value[0].type
        out.write(struct.pack(">bi", elem, len(tag.value)))
        for v in tag.value:
            _w_payload(out, v)
    elif t == COMPOUND:
        for k, v in tag.value.items():
            out.write(struct.pack(">b", v.type))
            kb = _enc_str(k)
            out.write(struct.pack(">H", len(kb)))
            out.write(kb)
            _w_payload(out, v)
        out.write(b"\x00")
    else:
        raise ValueError(f"Tipo NBT desconhecido: {t}")


def dumps(root, name=""):
    out = io.BytesIO()
    out.write(b"\x0a")
    nb = _enc_str(name)
    out.write(struct.pack(">H", len(nb)))
    out.write(nb)
    _w_payload(out, root)
    return out.getvalue()


def save(root, info, path=None, backup=True):
    """Grava com a mesma compressão. Antes, copia o original para <arquivo>.<data>.bak."""
    path = path or info["path"]
    data = dumps(root, info.get("name", ""))
    comp = info.get("compression", "gzip")
    if comp == "gzip":
        data = gzip.compress(data, mtime=0)
    elif comp == "zlib":
        data = zlib.compress(data)
    loads(_decompress(data)[0])          # confere se dá para ler de volta antes de gravar
    bak = None
    if backup and os.path.isfile(path):
        bak = f"{path}.{time.strftime('%Y%m%d-%H%M%S')}.bak"
        shutil.copy2(path, bak)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return bak


# ---------------------------------------------------------------- edição de valores
def parse_value(t, text):
    """Texto digitado -> valor do tipo t (erro amigável se não servir)."""
    if t != STRING:                      # num texto os espaços das pontas fazem parte dele
        text = text.strip()
    if t in RANGES:
        try:
            v = int(text)
        except ValueError:
            raise ValueError("Digite um número inteiro.")
        lo, hi = RANGES[t]
        if not lo <= v <= hi:
            raise ValueError(f"Para {NAMES[t]} o valor vai de {lo} a {hi}.")
        return v
    if t in (FLOAT, DOUBLE):
        try:
            v = float(text.replace(",", "."))
            struct.pack(_NUM[t], v)
            return v
        except ValueError:
            raise ValueError("Digite um número (ex.: 20.5).")
        except OverflowError:
            raise ValueError("Esse número é grande demais para o tipo Float.")
    if t == STRING:
        if len(_enc_str(text)) > 65535:
            raise ValueError("Esse texto é longo demais: o limite é 65535 bytes.")
        return text
    if t in _ARR:
        try:
            vals = [int(x) for x in text.replace(";", ",").replace("[", "").replace("]", "")
                    .split(",") if x.strip()]
        except ValueError:
            raise ValueError("Digite números separados por vírgula.")
        lo, hi = RANGES[{BYTE_ARRAY: BYTE, INT_ARRAY: INT, LONG_ARRAY: LONG}[t]]
        if any(not lo <= v <= hi for v in vals):
            raise ValueError(f"Cada número precisa ficar entre {lo} e {hi}.")
        return vals
    raise ValueError("Esse tipo não se edita direto (é uma pasta de valores).")


def short(tag, limit=60):
    """Texto curto do valor, para a árvore."""
    t = tag.type
    if t == COMPOUND:
        return f"{len(tag.value)} itens"
    if t == LIST:
        return f"{len(tag.value)} × {NAMES.get(tag.elem if not tag.value else tag.value[0].type)}"
    if t in _ARR:
        s = ", ".join(map(str, tag.value[:8]))
        return f"[{s}{', …' if len(tag.value) > 8 else ''}] ({len(tag.value)})"
    if t == FLOAT or t == DOUBLE:
        return f"{tag.value:.4g}" if abs(tag.value) < 1e6 else f"{tag.value:.6g}"
    s = str(tag.value)
    return s if len(s) <= limit else s[:limit] + "…"
