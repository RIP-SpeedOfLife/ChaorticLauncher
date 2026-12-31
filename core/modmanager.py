"""Gerenciador de mods da instância: ligar/desligar, dependências, atualizações, perfis,
trocar a versão do jogo e achar o mod que quebra o jogo.

Um mod ligado é "nome.jar"; desligado é "nome.jar.disabled" (o Minecraft ignora). Nada é
apagado: "desinstalar" move para dados/lixeira/mods.

Observação honesta: o Minecraft não carrega nem descarrega mods com o jogo aberto. As mudanças
valem quando o jogo abrir de novo (o launcher pode reabrir sozinho quando você fechar)."""
import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile

from . import modrinth, util

API = modrinth.API
BUILTIN = {"minecraft", "java", "fabricloader", "fabric-loader", "quilt_loader", "forge",
           "neoforge", "fml", "javafml", "lowcodefml", "mcp"}
PROFILES = ".chaortic_profiles.json"
META_CACHE = ".chaortic_meta.json"
BISECT = ".chaortic_bisect.json"      # estado original enquanto se procura o mod quebrado


# ------------------------------------------------------------------ ler jars
def _read_toml_mods(text):
    """Leitor mínimo de mods.toml (Forge/NeoForge): [[mods]] e [[dependencies.<id>]]."""
    mods, deps, cur, section = [], {}, None, None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip() if not raw.strip().startswith('"') else raw.strip()
        if not line:
            continue
        m = re.match(r"^\[\[(.+?)\]\]$", line)
        if m:
            section = m.group(1).strip()
            cur = {}
            if section == "mods":
                mods.append(cur)
            elif section.startswith("dependencies."):
                deps.setdefault(section.split(".", 1)[1].strip().strip('"'), []).append(cur)
            continue
        if re.match(r"^\[.+\]$", line):
            section, cur = None, None
            continue
        kv = re.match(r'^([A-Za-z0-9_]+)\s*=\s*(.+)$', line)
        if kv and cur is not None:
            v = kv.group(2).strip()
            if v.startswith(('"', "'")):
                v = v[1:].split(v[0], 1)[0]
            cur[kv.group(1)] = v
    return mods, deps


def _toml_dep_kind(d):
    """required / optional / incompatible / discouraged.
    NeoForge usa type=; o Forge antigo usa mandatory=true|false."""
    if "type" in d:
        return d["type"].strip().lower()
    if "mandatory" in d:
        return "required" if d["mandatory"].strip().lower() == "true" else "optional"
    return "required"


def _jarjar_ids(z, names, depth=0):
    """[(modId, é_neoforge)] dos jars em META-INF/jarjar (e dentro deles)."""
    out = []
    for n in sorted(names):
        if not (n.startswith("META-INF/jarjar/") and n.endswith(".jar")):
            continue
        try:
            iz = zipfile.ZipFile(io.BytesIO(z.read(n)))
            inames = set(iz.namelist())
            t = next((x for x in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml")
                      if x in inames), None)
            if t:
                mods, _ = _read_toml_mods(iz.read(t).decode("utf-8", "replace"))
                out += [(m.get("modId"), "neoforge" in t) for m in mods if m.get("modId")]
            elif "fabric.mod.json" in inames:
                meta = json.loads(iz.read("fabric.mod.json").decode("utf-8", "replace"),
                                  strict=False)
                out += [(i, False) for i in [meta.get("id")] + _list(meta.get("provides")) if i]
            if depth < 2:
                out += _jarjar_ids(iz, inames, depth + 1)
        except Exception:
            pass
    return out


def _list(v):
    return [v] if isinstance(v, str) else list(v or [])


def _fabric_info(data, z, out):
    out["loader"] = "fabric"
    out["id"] = data.get("id")
    out["name"] = data.get("name") or data.get("id")
    out["version"] = str(data.get("version", ""))
    out["description"] = data.get("description") or ""
    env = data.get("environment", "*")
    out["env"] = {"client": "client", "server": "server"}.get(env, "both")
    out["provides"] = _list(data.get("provides"))
    out["depends"] = {k: v for k, v in (data.get("depends") or {}).items()}
    out["breaks"] = {k: v for k, v in (data.get("breaks") or {}).items()}
    icon = data.get("icon")
    if isinstance(icon, dict) and icon:
        icon = icon[sorted(icon, key=lambda k: int(k) if str(k).isdigit() else 0)[-1]]
    out["icon_path"] = icon if isinstance(icon, str) else None
    # jar-in-jar: mods que vêm dentro deste (contam como instalados)
    for j in data.get("jars", []) or []:
        try:
            inner = zipfile.ZipFile(io.BytesIO(z.read(j["file"])))
            meta = json.loads(inner.read("fabric.mod.json").decode("utf-8", "replace"),
                              strict=False)
            out["provides"].append(meta.get("id"))
            out["provides"] += _list(meta.get("provides"))
        except Exception:
            pass


def read_jar(path):
    out = {"file": os.path.basename(path), "path": path, "id": None, "name": None,
           "version": "", "loader": None, "env": "both", "depends": {}, "breaks": {},
           "provides": [], "icon_path": None, "description": ""}
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                _fabric_info(json.loads(z.read("fabric.mod.json").decode("utf-8", "replace"),
                                        strict=False), z, out)
            elif "quilt.mod.json" in names:
                q = json.loads(z.read("quilt.mod.json").decode("utf-8", "replace"))
                ql = q.get("quilt_loader") or {}
                md = ql.get("metadata") or {}
                out.update(loader="quilt", id=ql.get("id"), name=md.get("name") or ql.get("id"),
                           version=str(ql.get("version", "")),
                           description=md.get("description") or "")
                for d in ql.get("depends") or []:
                    did = d if isinstance(d, str) else d.get("id")
                    if did and not (isinstance(d, dict) and d.get("optional")):
                        out["depends"][did] = "*"
                ic = md.get("icon")
                out["icon_path"] = ic if isinstance(ic, str) else None
            else:
                toml = next((n for n in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml")
                             if n in names), None)
                if toml:
                    mods, deps = _read_toml_mods(z.read(toml).decode("utf-8", "replace"))
                    if mods:
                        m = mods[0]
                        out.update(loader="neoforge" if "neoforge" in toml else "forge",
                                   id=m.get("modId"), name=m.get("displayName") or m.get("modId"),
                                   version=m.get("version", ""),
                                   description=m.get("description", "").strip())
                        out["icon_path"] = m.get("logoFile")
                        out["provides"] = [x.get("modId") for x in mods[1:]]
                        for d in deps.get(out["id"], []):
                            kind = _toml_dep_kind(d)
                            side = d.get("side", "BOTH").upper()
                            if not d.get("modId") or side == "SERVER":
                                continue
                            if kind == "required":
                                out["depends"][d["modId"]] = d.get("versionRange", "*")
                            elif kind == "incompatible":
                                out["breaks"][d["modId"]] = d.get("versionRange", "*")
                # jar-in-jar do Forge/NeoForge (ex.: Flywheel e Ponder dentro do Create)
                inner = _jarjar_ids(z, names)
                if inner:
                    if not out["id"]:          # jar "casca" (ex.: mezz_config standalone)
                        first = inner[0]
                        out.update(loader="neoforge" if first[1] else "forge", id=first[0],
                                   shell=True, name=out["name"] or first[0])
                    out["provides"] += [i for i, _ in inner if i != out["id"]]
            if out["version"].startswith("${"):
                out["version"] = ""
    except Exception:           # jar estragado ou fora do padrão: só ele fica marcado
        out["broken"] = True
    for k in ("id", "name", "version", "description"):
        if not isinstance(out[k], str):
            out[k] = None if k in ("id", "name") else ""
    out["provides"] = [i for i in out["provides"] if isinstance(i, str)]
    out["name"] = out["name"] or os.path.splitext(out["file"].replace(".disabled", ""))[0]
    return out


def icon_bytes(mod):
    if not mod.get("icon_path"):
        return None
    try:
        with zipfile.ZipFile(mod["path"]) as z:
            return z.read(mod["icon_path"].lstrip("/"))
    except Exception:
        return None


# ------------------------------------------------------------------ lista
def is_enabled(fname):
    return not fname.endswith(".disabled")


def list_mods(mods_dir):
    """Todos os mods da pasta (ligados e desligados), com metadados do jar (com cache)."""
    if not os.path.isdir(mods_dir):
        return []
    cache_p = os.path.join(mods_dir, META_CACHE)
    cache = util.read_dict(cache_p)
    out, new_cache = [], {}
    for f in sorted(os.listdir(mods_dir), key=str.lower):
        if not (f.endswith(".jar") or f.endswith(".jar.disabled")):
            continue
        p = os.path.join(mods_dir, f)
        st = os.stat(p)
        key = f.replace(".disabled", "")
        stamp = f"v3-{st.st_size}-{int(st.st_mtime)}"   # v3: jar fora do padrão vira "broken"
        c = cache.get(key)
        if c and c.get("_stamp") == stamp:
            m = dict(c)
        else:
            m = read_jar(p)
            m["_stamp"] = stamp
        m["file"], m["path"] = f, p
        m["enabled"], m["size"], m["mtime"] = is_enabled(f), st.st_size, st.st_mtime
        new_cache[key] = {k: v for k, v in m.items() if k not in (
            "path", "enabled", "file", "size", "mtime")}
        out.append(m)
    if new_cache != cache:
        try:
            util.write_json(cache_p, new_cache)
        except OSError:
            pass
    return out


def _provided(mods, only_enabled=True):
    ids = {}
    for m in mods:
        if only_enabled and not m["enabled"]:
            continue
        for i in [m.get("id")] + list(m.get("provides", [])):
            if i:
                ids.setdefault(i, m)
    return ids


# ------------------------------------------------------------------ versões (estilo Fabric)
def _vparts(v):
    v = str(v).split("+", 1)[0].strip()
    core, _, pre = v.partition("-")
    nums = []
    for p in core.split("."):
        if p.isdigit():
            nums.append(int(p))
        elif p in ("x", "X", "*"):
            nums.append(None)
        else:
            raise ValueError(v)
    return nums, pre


def _cmp(a, b):
    (na, pa), (nb, pb) = _vparts(a), _vparts(b)
    n = max(len(na), len(nb))
    na, nb = na + [0] * (n - len(na)), nb + [0] * (n - len(nb))
    for x, y in zip(na, nb):
        if x is None or y is None:
            continue
        if x != y:
            return -1 if x < y else 1
    if pa == pb:
        return 0
    if not pa:
        return 1
    if not pb:
        return -1
    # pré-lançamento: "beta.10" é mais novo que "beta.9" (número compara como número)
    ka, kb = ([(0, int(x), "") if x.isdigit() else (1, 0, x) for x in p.split(".")]
              for p in (pa, pb))
    return (ka > kb) - (ka < kb)


def _one(pred, have):
    pred = pred.strip()
    if pred in ("", "*"):
        return True
    for op in (">=", "<=", ">", "<", "=", "~", "^"):
        if pred.startswith(op):
            target = pred[len(op):].strip()
            c = _cmp(have, target)
            if op == ">=":
                return c >= 0
            if op == "<=":
                return c <= 0
            if op == ">":
                return c > 0
            if op == "<":
                return c < 0
            if op == "=":
                return c == 0
            # ~1.2.3 = mesma 1.2.x ; ^1.2 = mesma 1.x
            tn, _ = _vparts(target)
            hn, _ = _vparts(have)
            keep = 2 if op == "~" else 1
            return c >= 0 and (hn + [0, 0])[:keep] == (tn + [0, 0])[:keep]
    if "x" in pred.lower() or "*" in pred:
        return _cmp(have, pred) == 0
    return _cmp(have, pred) == 0


def version_ok(predicate, have):
    """True/False se der para saber; None quando a versão/regra não é entendida."""
    try:
        preds = predicate if isinstance(predicate, list) else [predicate]
        return any(all(_one(p, have) for p in str(alt).split()) for alt in preds)
    except (ValueError, IndexError, TypeError):
        return None


def _fabric_api_alias(dep):
    return "fabric-api" if dep == "fabric" else dep


def _in_fabric_api(dep, api):
    """O id é um módulo de dentro da Fabric API? (fabric-language-kotlin e outros mods de nome
    parecido não são). Usa os módulos lidos do jar; sem eles, o padrão do nome."""
    if not api or not dep.startswith("fabric-"):
        return False
    inside = [i for i in api.get("provides", []) if i.startswith("fabric-")]
    if inside:
        return dep in inside
    return dep in ("fabric-api-base", "fabric-renderer-indigo") or \
        bool(re.search(r"-v\d+$", dep)) and dep != "fabric-permissions-api-v0"


def problems(mods, mc_version=None):
    """Lista de problemas dos mods LIGADOS: dependência faltando ou velha, duplicado,
    incompatível, mod de outra versão do Minecraft."""
    on = [m for m in mods if m["enabled"]]
    ids = _provided(on)
    out = []
    seen = {}
    for m in on:
        if m.get("broken"):
            out.append({"kind": "broken", "mod": m, "text": f"{m['file']} está corrompido."})
            continue
        if m.get("id"):
            if m["id"] in seen:
                out.append({"kind": "dup", "mod": m,
                            "text": f"{m['name']} está duas vezes ({seen[m['id']]['file']} e "
                                    f"{m['file']})."})
            seen[m["id"]] = m
        for dep, rng in m.get("depends", {}).items():
            if dep == "minecraft" and mc_version and m.get("loader") in ("fabric", "quilt") and \
                    version_ok(rng, mc_version) is False:
                out.append({"kind": "mc", "mod": m,
                            "text": f"{m['name']} é para outra versão do Minecraft ({rng})."})
                continue
            if dep in BUILTIN or _in_fabric_api(dep, ids.get("fabric-api")):
                continue
            have = ids.get(dep) or ids.get(_fabric_api_alias(dep))
            if have and m.get("loader") in ("fabric", "quilt") and have.get("id") == dep and \
                    have.get("version") and version_ok(rng, have["version"]) is False:
                out.append({"kind": "old", "mod": m, "dep": dep, "dep_mod": have,
                            "text": f"{m['name']} precisa de {have['name']} {rng} "
                                    f"(instalado: {have['version']})."})
                continue
            if dep not in ids and _fabric_api_alias(dep) not in ids:
                off = provider([x for x in mods if not x["enabled"]], dep)
                out.append({"kind": "missing", "mod": m, "dep": dep, "off": off,
                            "text": f"{m['name']} precisa de '{dep}'" +
                                    (" (está desligado)" if off else " (não instalado)")})
        for b, rng in m.get("breaks", {}).items():
            other = ids.get(b)
            # só avisa quando a regra bate com certeza; se 'b' é só um id que o outro mod
            # fornece, a versão do outro mod não diz nada sobre ele
            if other and rng not in ("*", ["*"]) and not (
                    other.get("id") == b and version_ok(rng, other.get("version")) is True):
                continue
            if other:
                out.append({"kind": "breaks", "mod": m, "dep": b,
                            "text": f"{m['name']} não funciona junto com '{other['name']}' "
                                    f"{other.get('version', '')}."})
    return out


def _has(m, dep):
    """O mod 'm' é, traz dentro dele ou fornece 'dep'?"""
    ids = [m.get("id")] + m.get("provides", [])
    return dep in ids or _fabric_api_alias(dep) in ids or \
        _in_fabric_api(dep, m if m.get("id") == "fabric-api" else None)


def _api_module(dep):
    return bool(re.fullmatch(r"fabric-(api-base|renderer-indigo|.+-v\d+)", dep)) and \
        dep != "fabric-permissions-api-v0"


def provider(mods, dep):
    """O mod certo para 'dep': o próprio mod vem antes de quem só traz uma cópia dele dentro. Um
    pedaço da Fabric API é da Fabric API, mesmo que o Meteor e outros tragam uma cópia."""
    have = [m for m in mods if _has(m, dep)]
    if _api_module(dep):
        have = [m for m in have if m.get("id") in ("fabric-api", dep)]
    return min(have, key=lambda m: (m.get("id") not in (dep, _fabric_api_alias(dep)),
                                    len(m.get("provides", []))), default=None)


def dependents(mods, target):
    """Mods ligados que ficam sem algo de que precisam se o 'target' sair. O que outro mod ligado
    (ou o próprio mod) também traz não conta."""
    return needing(mods, [target], deep=False)


def needing(mods, targets, deep=True):
    """O mesmo para vários de uma vez; com 'deep', também quem precisa desses, e assim por diante."""
    gone = {t.get("path") for t in targets}
    lost, out = list(targets), []
    while lost:
        stay = [m for m in mods if m["enabled"] and m.get("path") not in gone]
        new = [m for m in stay if any(
            dep not in BUILTIN and any(_has(t, dep) for t in lost) and not any(_has(o, dep) for o in stay)
            for dep in m.get("depends", {}))]
        out += new
        if not deep:
            break
        gone |= {m.get("path") for m in new}
        lost = new
    return out


def requirements(mods, target):
    """Mods desligados que o 'target' precisa (para ligar junto)."""
    out = []
    on = [m for m in mods if m["enabled"]] + [target]
    off = [m for m in mods if not m["enabled"] and m.get("path") != target.get("path", "")]
    for dep in target.get("depends", {}):
        if dep in BUILTIN or any(_has(m, dep) for m in on):
            continue
        m = provider(off, dep)
        if m and m not in out:
            out.append(m)
    return out


def set_enabled(mod, on):
    d = os.path.dirname(mod["path"])
    base = mod["file"].replace(".disabled", "")
    new = base if on else base + ".disabled"
    if new != mod["file"] and os.path.exists(mod["path"]):
        dst = os.path.join(d, new)
        if os.path.exists(dst):           # x.jar e x.jar.disabled juntos: a outra cópia sai
            util.to_trash(dst, "mods")
        os.rename(mod["path"], dst)
    return new


def same_mod_files(mods_dir, new_jar, final, also=()):
    """Outros arquivos da pasta que são o mesmo mod de 'new_jar' (que vai se chamar 'final'):
    mesmo id dentro do jar, mesmo nome ligado/desligado e os nomes de 'also'."""
    mine = os.path.basename(final).replace(".disabled", "")
    names = {n.lower() for n in [mine, *also] if n}
    new = read_jar(new_jar)
    mod_id = None if new.get("shell") else new.get("id")
    skip = {os.path.normcase(os.path.abspath(p)) for p in (new_jar, final)}
    out = []
    for m in list_mods(mods_dir):
        if os.path.normcase(os.path.abspath(m["path"])) in skip:
            continue
        if m["file"].replace(".disabled", "").lower() in names or \
                (mod_id and m.get("id") == mod_id and not m.get("shell")):
            out.append(m["path"])
    return out


def put_jar(new_jar, final, also=()):
    """Coloca um jar já baixado e conferido no lugar: as outras cópias do mesmo mod vão para a
    lixeira (só pode haver uma). Se algo falhar, tudo volta como estava."""
    old = same_mod_files(os.path.dirname(final), new_jar, final, also)
    if new_jar != final and os.path.exists(final):
        old.append(final)
    moved = []
    try:
        for p in old:
            moved.append((os.path.join(util.to_trash(p, "mods"), os.path.basename(p)), p))
        if new_jar != final:
            os.rename(new_jar, final)
    except OSError:
        for saved, p in reversed(moved):
            if not os.path.exists(p):
                shutil.move(saved, p)
        raise


def uninstall(mod):
    """Move o jar para dados/lixeira/mods (dá para voltar)."""
    dest = util.to_trash(mod["path"], "mods")
    idx, ipath = modrinth.installed_index(os.path.dirname(mod["path"]))
    base = mod["file"].replace(".disabled", "")
    idx = {k: v for k, v in idx.items() if v.get("file") != base}
    util.write_json(ipath, idx)
    return dest


# ------------------------------------------------------------------ Modrinth
def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _post(url, body):
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": util.USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def identify(mods):
    """Descobre no Modrinth o projeto de cada jar (pelo hash). Grava m['project'], ['slug'],
    ['title'], ['icon_url'], ['client_side'], ['server_side'], ['sha1']."""
    for m in mods:
        if "sha1" not in m:
            try:
                m["sha1"] = _sha1(m["path"])
            except OSError:
                m["sha1"] = None
    hashes = [m["sha1"] for m in mods if m.get("sha1")]
    if not hashes:
        return mods
    vers = _post(f"{API}/version_files", {"hashes": hashes, "algorithm": "sha1"})
    for m in mods:
        v = vers.get(m.get("sha1") or "")
        if v:
            m["project"] = v["project_id"]
            m["mr_version"] = v
    pids = sorted({m["project"] for m in mods if m.get("project")})
    for i in range(0, len(pids), 100):
        chunk = pids[i:i + 100]
        projs = util.get_json(f"{API}/projects?ids={modrinth._q(chunk)}")
        info = {p["id"]: p for p in projs}
        for m in mods:
            p = info.get(m.get("project"))
            if p:
                m.update(slug=p["slug"], title=p["title"], icon_url=p.get("icon_url"),
                         client_side=p.get("client_side"), server_side=p.get("server_side"))
    return mods


def check_updates(mods, mc_version, loader):
    """{sha1: versão nova} para os mods que têm atualização para esta versão do jogo."""
    hashes = [m["sha1"] for m in mods if m.get("sha1") and m.get("project")]
    if not hashes:
        return {}
    res = _post(f"{API}/version_files/update",
                {"hashes": hashes, "algorithm": "sha1", "loaders": [loader],
                 "game_versions": [mc_version]})
    out = {}
    for m in mods:
        v = res.get(m.get("sha1") or "")
        if v and v["id"] != (m.get("mr_version") or {}).get("id"):
            out[m["sha1"]] = v
    return out


def apply_update(mod, version, progress):
    """Baixa a versão nova e manda a antiga para a lixeira (mantém ligado/desligado)."""
    f = modrinth._primary_file(version)
    d = os.path.dirname(mod["path"])
    name = f["filename"] + ("" if mod["enabled"] else ".disabled")
    progress(f"Atualizando {mod.get('title') or mod['name']}...", None)
    tmp = os.path.join(d, f["filename"] + ".baixando")
    try:
        util.download_file(f["url"], tmp, f.get("hashes", {}).get("sha1"))
        put_jar(tmp, os.path.join(d, name), also=[mod["file"].replace(".disabled", "")])
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    idx, ipath = modrinth.installed_index(d)
    idx[version["project_id"]] = {"file": f["filename"], "version": version["version_number"],
                                  "slug": mod.get("slug")}
    util.write_json(ipath, idx)
    return name


# id do mod (o que o jar declara) -> slug no Modrinth, quando são diferentes
MOD_ID_SLUG = {
    "fabric": "fabric-api", "fabric-api": "fabric-api", "cloth-config2": "cloth-config",
    "cloth_config": "cloth-config", "architectury": "architectury-api",
    "yet_another_config_lib_v3": "yacl", "yet-another-config-lib": "yacl", "owo": "owo-lib",
    "kotlinforforge": "kotlin-for-forge", "fabric-language-kotlin": "fabric-language-kotlin",
    "mezz_config": "mezz-config", "jei": "jei", "sodium": "sodium", "iris": "iris",
    "playeranimator": "playeranimator", "puzzleslib": "puzzles-lib", "forgeconfigapiport":
    "forge-config-api-port", "balm": "balm", "geckolib": "geckolib", "moonlight": "moonlight",
    "collective": "collective", "lithostitched": "lithostitched", "resourcefullib":
    "resourceful-lib", "bookshelf": "bookshelf-lib", "citadel": "citadel", "terrablender":
    "terrablender", "curios": "curios", "trinkets": "trinkets", "modmenu": "modmenu",
}


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def find_project(dep_id, mc_version, loader):
    """Acha no Modrinth o projeto de um id de mod. Só aceita quando o nome bate de verdade
    (para não instalar um mod errado). Devolve o slug ou None."""
    cands = [MOD_ID_SLUG.get(dep_id), dep_id, dep_id.replace("_", "-")]
    for c in [c for c in dict.fromkeys(cands) if c]:
        try:
            if modrinth.best_version(c, mc_version, loader):
                return c
        except Exception:
            pass
    try:
        hits = modrinth.search(dep_id.replace("_", " "), mc_version, loader, limit=10)
    except Exception:
        return None
    want = _norm(dep_id)
    for h in hits:
        if want in (_norm(h.get("slug")), _norm(h.get("title"))):
            return h["slug"]
    return None


def _ids_here(mods_dir):
    return _provided(list_mods(mods_dir), only_enabled=False)


def install_missing(dep_id, mc_version, loader, mods_dir, progress):
    """Instala uma dependência que falta pelo id do mod. Se ela já está na pasta, só liga."""
    mods = list_mods(mods_dir)
    m = provider([x for x in mods if x["enabled"]], dep_id) or provider(mods, dep_id)
    if m:
        if not m["enabled"]:
            set_enabled(m, True)
        return [m["file"].replace(".disabled", "")]
    if _api_module(dep_id):
        dep_id = "fabric-api"
    slug = find_project(dep_id, mc_version, loader)
    if not slug:
        raise LookupError(dep_id)
    return modrinth.install(slug, mc_version, loader, mods_dir, progress,
                            skip_if_present=_skip_present(mods_dir))


def _skip_present(mods_dir):
    """Para modrinth.install: não baixa de novo uma dependência que já está na pasta (mesmo
    instalada à mão ou desligada); se estiver desligada, liga."""
    def check(project):
        have = _ids_here(mods_dir)
        for key in (project.get("slug"), (project.get("slug") or "").replace("-", "_"),
                    {v: k for k, v in MOD_ID_SLUG.items()}.get(project.get("slug"))):
            m = have.get(key) if key else None
            if m:
                if not m["enabled"]:
                    set_enabled(m, True)
                return True
        return False
    return check


def install_with_deps(slug, mc_version, loader, mods_dir, progress):
    """Instala um mod da loja com todas as dependências: as que o Modrinth lista e também
    as que o próprio jar pede (o Modrinth às vezes esquece alguma).
    Devolve (arquivos instalados, dependências que não achei)."""
    files = modrinth.install(slug, mc_version, loader, mods_dir, progress,
                             skip_if_present=_skip_present(mods_dir))
    missing, tried = [], set()
    for _ in range(4):                       # dependências das dependências
        mods = list_mods(mods_dir)
        need = [p["dep"] for p in problems(mods, mc_version)
                if p["kind"] == "missing" and p["dep"] not in tried]
        if not need:
            break
        for dep in dict.fromkeys(need):
            tried.add(dep)
            progress(f"Dependência: {dep}...", None)
            try:
                files += install_missing(dep, mc_version, loader, mods_dir, progress)
            except Exception:
                missing.append(dep)
    return files, missing


# ------------------------------------------------------------------ trocar versão do jogo
def version_check(mods, target_mc, loader, progress=lambda *a: None):
    """Para cada mod (ligado ou não): tem versão para target_mc? Devolve (ok, faltando,
    desconhecidos) onde ok = [(mod, versão)]. Os desligados continuam desligados."""
    on = list(mods)
    identify(on)
    ok, missing, unknown = [], [], []
    for i, m in enumerate(on):
        progress(f"Conferindo {m.get('title') or m['name']}...", i / max(1, len(on)))
        if not m.get("project"):
            unknown.append(m)
            continue
        v = modrinth.best_version(m["project"], target_mc, loader)
        (ok.append((m, v)) if v else missing.append(m))
    progress("Pronto", 1.0)
    return ok, missing, unknown


def switch_version(mods_dir, ok, target_mc, progress):
    """Guarda os mods atuais em mods_backup_<data> e troca pelas versões para target_mc. Tudo é
    baixado antes: se um download falhar, a pasta de mods continua como estava."""
    here = os.path.normcase(os.path.abspath(mods_dir))
    if any(os.path.normcase(os.path.dirname(os.path.abspath(m["path"]))) != here for m, _ in ok):
        raise ValueError("Esses mods são de outra instância. Confira de novo.")
    new = []
    try:
        for i, (m, v) in enumerate(ok):
            progress(f"{target_mc}: {m.get('title') or m['name']}", i / max(1, len(ok)))
            f = modrinth._primary_file(v)
            tmp = os.path.join(mods_dir, f["filename"] + ".baixando")
            new.append((m, v, f, tmp))
            util.download_file(f["url"], tmp, f.get("hashes", {}).get("sha1"))
        backup, i = os.path.join(os.path.dirname(mods_dir),
                                 "mods_backup_" + time.strftime("%Y%m%d-%H%M%S")), 2
        while os.path.exists(backup):
            backup, i = f"{backup}-{i}", i + 1
        shutil.copytree(mods_dir, backup, ignore=shutil.ignore_patterns("*.baixando"))
        idx, ipath = modrinth.installed_index(mods_dir)
        touched = []
        try:
            for m, v, f, tmp in new:
                final = os.path.join(mods_dir, f["filename"] + ("" if m["enabled"]
                                                                else ".disabled"))
                touched += [m["path"], final]
                if os.path.exists(m["path"]):
                    os.remove(m["path"])        # a cópia está no backup
                os.replace(tmp, final)
                idx[v["project_id"]] = {
                    "file": f["filename"], "version": v["version_number"],
                    "slug": m.get("slug") or (idx.get(v["project_id"]) or {}).get("slug")}
        except OSError:
            for p in dict.fromkeys(touched):
                saved = os.path.join(backup, os.path.basename(p))
                try:
                    if not os.path.exists(saved):
                        os.remove(p)
                    elif not os.path.exists(p) or _sha1(p) != _sha1(saved):
                        shutil.copy2(saved, p)
                except OSError:
                    pass
            raise
        util.write_json(ipath, idx)
    finally:
        for *_x, tmp in new:
            if os.path.exists(tmp):
                os.remove(tmp)
    progress("Versão trocada", 1.0)
    return backup


# ------------------------------------------------------------------ perfis
def profiles(mods_dir):
    """{nome: [{"file", "id"}]}; perfis antigos eram só uma lista de arquivos."""
    return {n: [x if isinstance(x, dict) else {"file": x} for x in v]
            for n, v in util.read_dict(os.path.join(mods_dir, PROFILES)).items()
            if isinstance(v, list)}


def save_profile(mods_dir, name, mods):
    p = profiles(mods_dir)
    p[name] = sorted(({"file": m["file"].replace(".disabled", ""), "id": m.get("id")}
                      for m in mods if m["enabled"]), key=lambda x: x["file"])
    util.write_json(os.path.join(mods_dir, PROFILES), p)


def delete_profile(mods_dir, name):
    p = profiles(mods_dir)
    p.pop(name, None)
    util.write_json(os.path.join(mods_dir, PROFILES), p)


def load_profile(mods_dir, name, mods):
    """Liga os mods do perfil e desliga os outros. Um mod atualizado (outro nome de arquivo)
    é reconhecido pelo id. Devolve os nomes dos que não deu para mudar (arquivo em uso)."""
    want = profiles(mods_dir).get(name, [])
    files = {w["file"] for w in want}
    here = {m["file"].replace(".disabled", "") for m in mods}
    ids = {w.get("id") for w in want if w.get("id") and w["file"] not in here}
    fail = []
    for m in sorted(mods, key=lambda m: not m["enabled"]):
        on = m["file"].replace(".disabled", "") in files
        if not on and m.get("id") in ids:
            on = True
            ids.discard(m["id"])          # uma cópia só
        try:
            set_enabled(m, on)
        except OSError:
            fail.append(m["name"])
    return fail


# ------------------------------------------------------------------ achar o mod quebrado
def bisect_pending(mods_dir):
    """True se uma busca pelo mod quebrado foi interrompida nesta pasta."""
    return bool(mods_dir) and os.path.isfile(os.path.join(mods_dir, BISECT))


def bisect_restore(mods_dir):
    """Volta os mods como estavam antes da busca. Se algum estiver em uso, o arquivo com o
    estado original fica guardado para tentar de novo."""
    path = os.path.join(mods_dir, BISECT)
    original = util.read_dict(path)
    fail = []
    for m in list_mods(mods_dir):
        b = m["file"].replace(".disabled", "")
        if b in original:
            try:
                set_enabled(m, bool(original[b]))
            except OSError:
                fail.append(m["name"])
    if not fail and os.path.isfile(path):
        os.remove(path)
    return fail


class Bisect:
    """Busca binária: liga só uma parte dos mods suspeitos; você abre o jogo e diz se deu
    certo. Em ~log2(N) testes acha o culpado. Dependências vão junto com quem precisa delas e
    também contam como suspeitas. No fim, o último suspeito é testado: 'suspects' vazio quer
    dizer que nenhum mod sozinho quebra o jogo."""

    def __init__(self, mods_dir):
        self.dir = mods_dir
        if bisect_pending(mods_dir):       # uma busca anterior parou no meio
            bisect_restore(mods_dir)
        mods = list_mods(mods_dir)
        self.original = {m["file"].replace(".disabled", ""): m["enabled"] for m in mods}
        self.suspects = [m["file"].replace(".disabled", "") for m in mods if m["enabled"]]
        self.testing = []
        self.step = 0
        self.confirmed = False
        self._mods = [m for m in mods if m["enabled"]]
        util.write_json(os.path.join(mods_dir, BISECT), self.original)

    def _closure(self, names):
        """'names' e tudo de que eles dependem (entre os mods que estavam ligados)."""
        need, todo = set(names), list(names)
        while todo:
            b = todo.pop()
            m = next((x for x in self._mods if x["file"].replace(".disabled", "") == b), None)
            for dep in (m or {}).get("depends", {}):
                r = None if _has(m, dep) else provider(self._mods, dep)
                k = r and r["file"].replace(".disabled", "")
                if k and k not in need:
                    need.add(k)
                    todo.append(k)
        return need

    def _apply(self, active):
        on = self._closure(active)
        sus = set(self.suspects)
        for b, was_on in self.original.items():      # inocentes que não puxam um suspeito
            if was_on and b not in sus and b not in on:
                c = self._closure([b])
                if not c & sus:
                    on |= c
        for m in list_mods(self.dir):
            set_enabled(m, m["file"].replace(".disabled", "") in on)

    def next(self):
        """Prepara o próximo teste. Devolve None quando acabou: self.suspects tem o culpado
        (ou os que só funcionam juntos), ou está vazio se nenhum foi achado."""
        if not self.suspects or self.confirmed:
            return None
        sus = set(self.suspects)
        groups = sorted((self._closure([s]) & sus for s in self.suspects), key=len)
        pick = set(groups[0])
        for g in groups:
            if len(pick | g) <= len(sus) // 2:
                pick |= g
        self.step += 1
        self.testing = [s for s in self.suspects if s in pick]
        self._apply(self.testing)
        return self.testing

    def answer(self, broke):
        """broke=True: o jogo quebrou com esta parte ligada -> o culpado está nela."""
        if broke:
            self.confirmed = len(self.testing) == 1 or len(self.testing) == len(self.suspects)
            self.suspects = self.testing
        else:
            self.suspects = [s for s in self.suspects if s not in self.testing]

    def restore(self):
        return bisect_restore(self.dir)
