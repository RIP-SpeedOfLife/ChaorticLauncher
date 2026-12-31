"""Verifica um datapack inteiro: pack.mcmeta, pastas, nomes de arquivo, JSON, comandos e
referências (funções, tags, conquistas, itens das receitas…)."""
import json
import os
import re

from . import datapack as dp
from . import mcfunction as mf
from . import util

FILE_RE = re.compile(r"^[a-z0-9_.\-]+$")


class Problem(dict):
    """file, line (0-based), col, end, msg, sev ('error'|'warning'|'info'), fix (opcional)"""


def _p(file, line, col, end, msg, sev="error", fix=None):
    return Problem(file=file, line=line, col=col, end=end, msg=msg, sev=sev, fix=fix)


# ------------------------------------------------------------------ índice do pack
class Index:
    """Tudo que os packs do mundo definem: {pasta: {ns:id}} — para resolver referências."""

    def __init__(self, packs):
        self.items = {}
        for pack in packs:
            data = os.path.join(pack, "data")
            if not os.path.isdir(data):
                continue
            for root, _, files in os.walk(data):
                for f in files:
                    r = dp.id_of(pack, os.path.join(root, f))
                    if r:
                        folder, rid = r
                        folder = dp.PLURAL.get(folder, folder)
                        self.items.setdefault(folder, set()).add(rid)

    def _folder(self, reg):
        tag = reg.startswith("tags/")
        r = reg[5:] if tag else reg
        r = r.split(":", 1)[-1]
        return ("tags/" if tag else "") + r

    def __call__(self, reg, rid):
        return rid in self.items.get(self._folder(reg), ())

    def all(self, reg):
        return sorted(self.items.get(self._folder(reg), ()))


# ------------------------------------------------------------------ helpers
def _pos(text, needle):
    """(linha, col) da primeira ocorrência de needle no texto."""
    k = text.find(needle)
    if k < 0:
        return 0, 0
    line = text.count("\n", 0, k)
    col = k - (text.rfind("\n", 0, k) + 1)
    return line, col


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _ingredients(obj):
    """Itens/tags usados em receitas (formatos antigos e novos)."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, list):
        for v in obj:
            yield from _ingredients(v)
    elif isinstance(obj, dict):
        if "item" in obj:
            yield obj["item"]
        if isinstance(obj.get("tag"), str):
            yield "#" + obj["tag"]
        if "items" in obj:
            yield from _ingredients(obj["items"])


def _walk_loot(obj, out):
    if isinstance(obj, dict):
        if obj.get("type") in ("minecraft:item", "item") and isinstance(obj.get("name"), str):
            out.append(obj["name"])
        for v in obj.values():
            _walk_loot(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _walk_loot(v, out)


# ------------------------------------------------------------------ verificação
def check_pack(pack, mc, siblings=(), only=None):
    """Lista de Problem. only = caminho de um arquivo (verifica só ele, mais rápido)."""
    vi = dp.info(mc)
    fmt = vi["format"]
    vd = dp.VersionData.get(mc)
    vd = vd if vd and vd.ok() else None
    idx = Index([pack, *siblings])
    ctx = mf.Ctx(vd, idx)
    probs = []
    meta = os.path.join(pack, "pack.mcmeta")
    if only is None or os.path.normcase(only) == os.path.normcase(meta):
        probs += _check_meta(meta, fmt, vi["minor"], mc)
    data = os.path.join(pack, "data")
    if not os.path.isdir(data):
        if only is None:
            probs.append(_p(meta, 0, 0, 1, "Falta a pasta data/ — o pack não faz nada.",
                            "warning"))
        return probs
    valid = vd.folders() if vd else None
    files = []
    if only:
        files = [only]
    else:
        for root, dirs, fs in os.walk(data):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            files += [os.path.join(root, f) for f in fs]
        probs += _check_folders(pack, fmt, valid)
    for f in files:
        rel = os.path.relpath(f, data).replace("\\", "/")
        parts = rel.split("/")
        name = parts[-1]
        stem = os.path.splitext(name)[0]
        if not FILE_RE.match(stem) or any(not FILE_RE.match(x) for x in parts[:-1]):
            probs.append(_p(f, 0, 0, 1, f"Nome inválido '{rel}': o jogo só aceita "
                                        "minúsculas, números, _ - . (sem espaço/acento). "
                                        "Esse arquivo é ignorado!", "error", fix="lowercase"))
        try:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
        except UnicodeDecodeError:
            if name.endswith((".json", ".mcfunction")):
                probs.append(_p(f, 0, 0, 1, "O arquivo não está em UTF-8.", "error"))
            continue
        except OSError:
            continue
        r = dp.id_of(pack, f)
        folder = dp.PLURAL.get(r[0], r[0]) if r else ""
        if name.endswith(".mcfunction"):
            if folder not in ("function",):
                probs.append(_p(f, 0, 0, 1, "Arquivo .mcfunction fora da pasta "
                                            f"{'function' if dp.singular(fmt) else 'functions'}/"
                                            " — o jogo ignora.", "warning"))
            probs += _check_function(f, text, ctx, idx, vd)
        elif name.endswith(".json"):
            probs += _check_json(f, text, folder, ctx, idx, vd, fmt)
    probs.sort(key=lambda p: ({"error": 0, "warning": 1}.get(p["sev"], 2), p["file"],
                              p["line"]))
    return probs


def _check_meta(meta, fmt, minor, mc):
    if not os.path.isfile(meta):
        return [_p(meta, 0, 0, 1, "Falta o pack.mcmeta — sem ele o Minecraft não vê o pack.",
                   fix="mcmeta")]
    try:
        text = open(meta, encoding="utf-8-sig").read()
        j = json.loads(text)
    except json.JSONDecodeError as e:
        return [_p(meta, e.lineno - 1, e.colno - 1, e.colno, f"JSON inválido: {_pt(e.msg)}")]
    except UnicodeDecodeError:
        return [_p(meta, 0, 0, 1, "O arquivo não está em UTF-8.", "error")]
    except OSError:
        return []
    pk = j.get("pack") if isinstance(j, dict) else None
    if not isinstance(pk, dict):
        return [_p(meta, 0, 0, 1, "O pack.mcmeta precisa ter um objeto \"pack\".", fix="mcmeta")]
    out = []
    if "description" not in pk:
        out.append(_p(meta, 0, 0, 1, "Falta \"description\" no pack.mcmeta.", "warning"))

    def num(v):
        return v[0] if isinstance(v, list) and v else v

    lo, hi = num(pk.get("min_format")), num(pk.get("max_format"))
    pf = pk.get("pack_format")
    sf = pk.get("supported_formats")
    if lo is None and pf is None:
        line, col = _pos(text, '"pack"')
        out.append(_p(meta, line, col, col + 6, "Falta o formato do pack (pack_format ou "
                                                "min_format/max_format).", fix="mcmeta"))
        return out
    if fmt >= 82 and lo is None:
        line, col = _pos(text, '"pack_format"')
        out.append(_p(meta, line, col, col + 13,
                      f"No {mc} o pack.mcmeta usa min_format/max_format ({fmt}). Com só "
                      "pack_format o jogo pode recusar.", "error", fix="mcmeta"))
        return out
    if lo is None:
        lo = hi = pf
        if isinstance(sf, list) and len(sf) == 2:
            lo, hi = sf
        elif isinstance(sf, dict):
            lo, hi = sf.get("min_inclusive", pf), sf.get("max_inclusive", pf)
        elif isinstance(sf, int):
            lo = hi = sf
    hi = hi if hi is not None else lo
    try:
        if not (int(lo) <= fmt <= int(hi)):
            line, col = _pos(text, '"min_format"' if "min_format" in pk else '"pack_format"')
            out.append(_p(meta, line, col, col + 12,
                          f"O pack é para o formato {lo}" + (f"–{hi}" if hi != lo else "") +
                          f", mas o {mc} usa o {fmt}. O jogo avisa que é incompatível e "
                          "algumas coisas podem quebrar.", "warning", fix="mcmeta"))
    except (TypeError, ValueError):
        out.append(_p(meta, 0, 0, 1, "Formato do pack inválido.", fix="mcmeta"))
    return out


def _check_folders(pack, fmt, valid):
    out = []
    data = os.path.join(pack, "data")
    for ns in os.listdir(data):
        nsp = os.path.join(data, ns)
        if not os.path.isdir(nsp):
            continue
        if not re.match(r"^[a-z0-9_.\-]+$", ns):
            out.append(_p(nsp, 0, 0, 1, f"Namespace inválido '{ns}' (só minúsculas, números, "
                                        "_ - .).", fix="lowercase"))
        for top in os.listdir(nsp):
            tp = os.path.join(nsp, top)
            if not os.path.isdir(tp):
                continue
            names = [top]
            if top in ("tags", "worldgen"):
                names = [f"{top}/{x}" for x in os.listdir(tp) if os.path.isdir(
                    os.path.join(tp, x))]
            for n in names:
                full = os.path.join(nsp, *n.split("/"))
                if dp.singular(fmt) and n in dp.PLURAL:
                    out.append(_p(full, 0, 0, 1, f"Desde o 1.21 a pasta '{n}' se chama "
                                                 f"'{dp.PLURAL[n]}' (sem o s). Do jeito que "
                                                 "está, o jogo ignora tudo aí dentro!",
                                  fix="plural"))
                elif not dp.singular(fmt) and n in dp.PLURAL.values():
                    inv = {v: k for k, v in dp.PLURAL.items()}
                    out.append(_p(full, 0, 0, 1, f"Nesta versão a pasta '{n}' se chama "
                                                 f"'{inv[n]}' (com s).", fix="plural"))
                elif valid and n not in valid and n not in dp.PLURAL:
                    out.append(_p(full, 0, 0, 1, f"Pasta '{n}' não é usada pelo Minecraft "
                                                 "nesta versão (o jogo ignora).", "warning"))
    return out


def _pt(msg):
    return {"Expecting ',' delimiter": "falta uma vírgula",
            "Expecting ':' delimiter": "falta os dois-pontos (:)",
            "Expecting value": "valor esperado (sobrou vírgula ou falta algo?)",
            "Expecting property name enclosed in double quotes":
                "nome entre aspas duplas esperado (vírgula sobrando antes do }?)",
            "Unterminated string starting at": "texto sem fechar aspas",
            "Extra data": "tem coisa depois do fim do JSON",
            "Illegal trailing comma before end of object": "vírgula sobrando antes do }",
            "Illegal trailing comma before end of array": "vírgula sobrando antes do ]",
            "Invalid control character at": "caractere inválido (quebra de linha no texto?)"
            }.get(msg, msg)


def _check_function(f, text, ctx, idx, vd):
    out = []
    if vd is None:
        return out
    for line, a, b, msg, sev in mf.check_text(text, ctx):
        out.append(_p(f, line, a, b, msg, sev))
    flagged = {(p["line"], p["col"]) for p in out}
    for line, a, b, rid in mf.refs(text):
        if (line, a) in flagged:
            continue
        tag = rid.startswith("#")
        name = rid.lstrip("#")
        if name.startswith("minecraft:") and not tag:
            continue
        if not idx(("tags/" if tag else "") + "function", name):
            if tag and name in ("minecraft:load", "minecraft:tick"):
                continue
            out.append(_p(f, line, a, b, f"A função '{rid}' não existe neste mundo.", "warning",
                          fix=None if tag else "create_fn:" + name))
    return out


def _check_json(f, text, folder, ctx, idx, vd, fmt):
    try:
        j = json.loads(text)
    except json.JSONDecodeError as e:
        line = e.lineno - 1
        return [_p(f, line, e.colno - 1, e.colno, f"JSON inválido: {_pt(e.msg)}")]
    out = []
    try:
        _check_data(j, out, f, text, folder, ctx, idx, vd, fmt)
    except (TypeError, AttributeError, ValueError, KeyError, IndexError, RecursionError):
        out.append(_p(f, 0, 0, 1, "Estrutura inesperada: algum valor não é do tipo que o jogo "
                                  "espera aqui.", "warning"))
    return out


def _check_data(j, out, f, text, folder, ctx, idx, vd, fmt):
    def bad(needle, msg, sev="error", fix=None):
        line, col = _pos(text, needle)
        out.append(_p(f, line, col, col + len(needle), msg, sev, fix))

    def item_ok(it):
        if not vd or not isinstance(it, str):
            return
        tag = it.startswith("#")
        if ctx.exists("minecraft:item", it.lstrip("#"), tag=tag) is False:
            bad(f'"{it}"', f"{'Tag' if tag else 'Item'} '{it}' não existe.",
                "warning" if tag else "error")

    if folder.startswith("tags/"):
        vals = j.get("values") if isinstance(j, dict) else None
        if not isinstance(vals, list):
            bad("{", "Uma tag precisa de \"values\": [ ... ].")
            return
        kind = folder[5:]
        reg = {"function": "function", "block": "minecraft:block", "item": "minecraft:item",
               "entity_type": "minecraft:entity_type", "fluid": "minecraft:fluid",
               "game_event": "minecraft:game_event"}.get(kind)
        for v in vals:
            rid = v.get("id") if isinstance(v, dict) else v
            req = v.get("required", True) if isinstance(v, dict) else True
            if not isinstance(rid, str) or not reg:
                continue
            tag = rid.startswith("#")
            name = rid.lstrip("#")
            name = name if ":" in name else "minecraft:" + name
            if reg == "function" and not tag:
                if not idx("function", name) and not name.startswith("minecraft:"):
                    bad(f'"{rid}"', f"A função '{rid}' não existe neste mundo.",
                        "error" if req else "warning", fix="create_fn:" + name)
            elif vd:
                ok = ctx.exists(reg if not tag else reg, name, tag=tag)
                if ok is False:
                    bad(f'"{rid}"', f"'{rid}' não existe — a tag inteira falha ao carregar!"
                        if req else f"'{rid}' não existe.", "error" if req and not tag
                        else "warning")
    elif folder == "advancement":
        if isinstance(j, dict):
            fn = (j.get("rewards") or {}).get("function")
            if isinstance(fn, str) and not idx("function", fn if ":" in fn else
                                               "minecraft:" + fn):
                bad(f'"{fn}"', f"A função de recompensa '{fn}' não existe.", "warning",
                    fix="create_fn:" + fn)
            par = j.get("parent")
            if isinstance(par, str) and vd:
                full = par if ":" in par else "minecraft:" + par
                if not idx("advancement", full) and not (
                        full.startswith("minecraft:") and
                        full.split(":", 1)[1] in vd.vanilla_ids("advancement" if dp.singular(
                            fmt) else "advancements")):
                    bad(f'"{par}"', f"A conquista pai '{par}' não existe.", "warning")
            if "criteria" not in j:
                bad("{", "A conquista precisa de \"criteria\".")
            disp = j.get("display")
            if isinstance(disp, dict):
                ic = disp.get("icon")
                if isinstance(ic, dict):
                    item_ok(ic.get("id") or ic.get("item"))
    elif folder == "recipe":
        if isinstance(j, dict):
            res = j.get("result")
            rid = res.get("id") or res.get("item") if isinstance(res, dict) else res
            item_ok(rid)
            for k in ("key", "ingredient", "ingredients", "base", "addition", "template"):
                if k in j:
                    obj = j[k].values() if k == "key" and isinstance(j[k], dict) else j[k]
                    for it in _ingredients(list(obj) if not isinstance(obj, (str, dict))
                                           else obj):
                        item_ok(it)
            pat = j.get("pattern")
            if isinstance(pat, list) and isinstance(j.get("key"), dict):
                used = set("".join(x for x in pat if isinstance(x, str))) - {" "}
                for ch in used - set(j["key"]):
                    bad(f'"{pat[0]}"', f"O símbolo '{ch}' do pattern não está no \"key\".")
                if len({len(x) for x in pat if isinstance(x, str)}) > 1:
                    bad('"pattern"', "As linhas do pattern precisam ter o mesmo tamanho.")
    elif folder == "loot_table":
        items = []
        _walk_loot(j, items)
        for it in items:
            item_ok(it)


# ------------------------------------------------------------------ correções rápidas
def apply_fix(pack, prob, mc):
    """Executa a correção sugerida. Retorna o caminho afetado (ou None). O que mudou de lugar
    fica em prob["moved"]: [(antes, depois)]."""
    fix = prob.get("fix") or ""
    f = prob["file"]
    if fix == "plural":
        parent, name = os.path.split(f)
        rel = os.path.relpath(f, os.path.join(pack, "data")).replace("\\", "/")
        sub = "/".join(rel.split("/")[1:])
        if sub in dp.PLURAL:
            new = dp.PLURAL[sub]
        else:
            new = {v: k for k, v in dp.PLURAL.items()}[sub]
        dst = os.path.join(pack, "data", rel.split("/")[0], *new.split("/"))
        if os.path.exists(dst):
            _merge(f, dst)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.rename(f, dst)
        prob["moved"] = [(f, dst)]
        return dst
    if fix == "lowercase":
        # do arquivo para cima: a pasta também pode ser a culpada
        data = os.path.join(pack, "data")
        moves = []
        while os.path.dirname(f) != f and os.path.normcase(f) != os.path.normcase(data):
            parent, name = os.path.split(f)
            dst = os.path.join(parent, re.sub(r"[^a-z0-9_.\-]", "_",
                                              name.lower().replace(" ", "_")))
            if dst != f:
                if other_file(f, dst):
                    raise FileExistsError(f"Já existe '{os.path.basename(dst)}' nessa pasta. "
                                          "Renomeie um dos dois.")
                moves.append((f, dst))
            f = parent
        new = prob["file"]
        for src, dst in moves:
            os.rename(src, dst)
            new = dst + new[len(src):]
        prob["moved"] = moves
        return new
    if fix == "mcmeta":
        vi = dp.info(mc)
        cur = {}
        try:
            with open(f, encoding="utf-8-sig") as fh:
                cur = json.load(fh)
        except FileNotFoundError:
            pass
        except ValueError:          # gravar por cima jogaria fora o que a pessoa escreveu
            raise ValueError("O pack.mcmeta não é um JSON válido. Arrume o erro (ou exclua o "
                             "arquivo) e tente de novo.") from None
        cur = cur if isinstance(cur, dict) else {}
        old = cur.get("pack") if isinstance(cur.get("pack"), dict) else {}
        new = dp.pack_mcmeta(vi["format"], vi["minor"],
                             old.get("description") or os.path.basename(pack))["pack"]
        _keep_range(old, new, vi)
        for k, v in old.items():
            if k not in new and k not in ("pack_format", "supported_formats", "min_format",
                                          "max_format"):
                new[k] = v
        dp.backup(f, again=True)
        util.write_json(f, {**cur, "pack": new})
        return f
    if fix.startswith("create_fn:"):
        rid = fix.split(":", 1)[1]
        ns, path = rid.split(":", 1) if ":" in rid else ("minecraft", rid)
        fmt = dp.info(mc)["format"]
        p = dp.resource_path(pack, ns, "function" if dp.singular(fmt) else "functions", path,
                             ".mcfunction")
        if not os.path.exists(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(f"# {rid}\n")
        return p
    return None


def other_file(src, dst):
    """dst já existe e não é o próprio src (no Windows e no Mac 'A' e 'a' são o mesmo)."""
    return os.path.lexists(dst) and not (os.path.exists(dst) and os.path.samefile(src, dst))


def _keep_range(old, new, vi):
    """O pack que já servia para várias versões continua servindo: a faixa só cresce."""
    fmt = vi["format"]
    if fmt < 82:
        sf = old.get("supported_formats")
        lo, hi = (sf.get("min_inclusive"), sf.get("max_inclusive")) if isinstance(sf, dict) \
            else sf if isinstance(sf, list) and len(sf) == 2 else (None, None)
        if type(lo) is int and type(hi) is int and lo <= hi:
            new["supported_formats"] = [min(lo, fmt), max(hi, fmt)]
        return
    lo, hi = ((v if isinstance(v, list) else [v]) for v in (old.get("min_format"),
                                                            old.get("max_format")))
    if not all(1 <= len(v) <= 2 and all(type(x) is int for x in v) for v in (lo, hi)) or \
            not 82 <= lo[0] <= hi[0]:
        return                              # faixa antiga (antes do 82) usa outros campos
    if lo[0] < fmt:
        new["min_format"] = old["min_format"]
    if hi[0] > fmt or (hi[0] == fmt and len(hi) == 2 and hi[1] > vi["minor"]):
        new["max_format"] = old["max_format"]


def _merge(src, dst):
    for root, _, files in os.walk(src):
        for fn in files:
            a = os.path.join(root, fn)
            b = os.path.join(dst, os.path.relpath(a, src))
            if not os.path.exists(b):
                os.makedirs(os.path.dirname(b), exist_ok=True)
                os.rename(a, b)
    dp.to_trash(src)
