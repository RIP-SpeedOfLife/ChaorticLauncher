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
                out += [(i, False) for i in [meta.get("id")] + list(meta.get("provides", [])) if i]
            if depth < 2:
                out += _jarjar_ids(iz, inames, depth + 1)
        except Exception:
            pass
    return out


def _fabric_info(data, z, out):
    out["loader"] = "fabric"
    out["id"] = data.get("id")
    out["name"] = data.get("name") or data.get("id")
    out["version"] = str(data.get("version", ""))
    out["description"] = data.get("description", "")
    env = data.get("environment", "*")
    out["env"] = {"client": "client", "server": "server"}.get(env, "both")
    out["provides"] = list(data.get("provides", []))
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
            out["provides"] += meta.get("provides", [])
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
                ql = q.get("quilt_loader", {})
                md = ql.get("metadata", {})
                out.update(loader="quilt", id=ql.get("id"), name=md.get("name") or ql.get("id"),
                           version=str(ql.get("version", "")),
                           description=md.get("description", ""))
                for d in ql.get("depends", []):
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
                                   name=out["name"] or first[0])
                    out["provides"] += [i for i, _ in inner if i != out["id"]]
            if out["version"].startswith("${"):
                out["version"] = ""
    except (zipfile.BadZipFile, OSError, ValueError, KeyError):
        out["broken"] = True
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
    cache = util.read_json(cache_p, {})
    out, new_cache = [], {}
    for f in sorted(os.listdir(mods_dir), key=str.lower):
        if not (f.endswith(".jar") or f.endswith(".jar.disabled")):
            continue
        p = os.path.join(mods_dir, f)
        st = os.stat(p)
        key = f.replace(".disabled", "")
        stamp = f"v2-{st.st_size}-{int(st.st_mtime)}"   # v2: lê tipo da dependência e jarjar
        c = cache.get(key)
        if c and c.get("_stamp") == stamp:
            m = dict(c)
        else:
            m = read_jar(p)
            m["_stamp"] = stamp
        m["file"], m["path"] = f, p
        m["enabled"] = is_enabled(f)
        new_cache[key] = {k: v for k, v in m.items() if k not in ("path", "enabled", "file")}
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
    return -1 if pa < pb else 1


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
            if dep in BUILTIN or dep.startswith("fabric-") and "fabric-api" in ids:
                continue
            have = ids.get(dep) or ids.get(_fabric_api_alias(dep))
            if have and m.get("loader") in ("fabric", "quilt") and have.get("id") == dep and \
                    have.get("version") and version_ok(rng, have["version"]) is False:
                out.append({"kind": "old", "mod": m, "dep": dep, "dep_mod": have,
                            "text": f"{m['name']} precisa de {have['name']} {rng} "
                                    f"(instalado: {have['version']})."})
                continue
            if dep not in ids and _fabric_api_alias(dep) not in ids:
                off = next((x for x in mods if not x["enabled"] and
                            dep in [x.get("id")] + x.get("provides", [])), None)
                out.append({"kind": "missing", "mod": m, "dep": dep, "off": off,
                            "text": f"{m['name']} precisa de '{dep}'" +
                                    (" (está desligado)" if off else " (não instalado)")})
        for b, rng in m.get("breaks", {}).items():
            other = ids.get(b)
            if other and other.get("id") == b and other.get("version") and \
                    version_ok(rng, other["version"]) is not True:
                continue   # só avisa quando a regra bate com certeza
            if other:
                out.append({"kind": "breaks", "mod": m, "dep": b,
                            "text": f"{m['name']} não funciona junto com '{other['name']}' "
                                    f"{other.get('version', '')}."})
    return out


def dependents(mods, target):
    """Mods ligados que precisam do mod 'target'."""
    tids = {target.get("id")} | set(target.get("provides", []))
    tids.discard(None)
    out = []
    for m in mods:
        if m is target or not m["enabled"]:
            continue
        if any(d in tids or _fabric_api_alias(d) in tids or
               (d.startswith("fabric-") and "fabric-api" in tids) for d in m.get("depends", {})):
            out.append(m)
    return out


def requirements(mods, target):
    """Mods desligados que o 'target' precisa (para ligar junto)."""
    out = []
    on_ids = _provided([m for m in mods if m["enabled"]])
    for dep in target.get("depends", {}):
        if dep in BUILTIN or dep in on_ids:
            continue
        m = next((x for x in mods if not x["enabled"] and
                  dep in [x.get("id")] + x.get("provides", [])), None)
        if m and m not in out:
            out.append(m)
    return out


def set_enabled(mod, on):
    d = os.path.dirname(mod["path"])
    base = mod["file"].replace(".disabled", "")
    new = base if on else base + ".disabled"
    if new != mod["file"]:
        os.rename(mod["path"], os.path.join(d, new))
    return new


def uninstall(mod):
    """Move o jar para dados/lixeira/mods (dá para voltar)."""
    dest = os.path.join(util.DATA, "lixeira", "mods", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(dest, exist_ok=True)
    shutil.move(mod["path"], os.path.join(dest, mod["file"]))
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
    util.download_file(f["url"], tmp, f.get("hashes", {}).get("sha1"))
    uninstall(mod)
    os.replace(tmp, os.path.join(d, name))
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
    have = _ids_here(mods_dir)
    for i in (dep_id, _fabric_api_alias(dep_id)):
        m = have.get(i)
        if m:
            if not m["enabled"]:
                set_enabled(m, True)
            return [m["file"].replace(".disabled", "")]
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
    """Guarda os mods atuais em mods_backup_<data> e baixa as versões para target_mc."""
    backup = os.path.join(os.path.dirname(mods_dir),
                          "mods_backup_" + time.strftime("%Y%m%d-%H%M%S"))
    shutil.copytree(mods_dir, backup)
    for i, (m, v) in enumerate(ok):
        progress(f"{target_mc}: {m.get('title') or m['name']}", i / max(1, len(ok)))
        f = modrinth._primary_file(v)
        tmp = os.path.join(mods_dir, f["filename"] + ".baixando")
        util.download_file(f["url"], tmp, f.get("hashes", {}).get("sha1"))
        try:
            os.remove(m["path"])
        except OSError:
            pass
        os.replace(tmp, os.path.join(mods_dir, f["filename"] + ("" if m["enabled"]
                                                                else ".disabled")))
    progress("Versão trocada", 1.0)
    return backup


# ------------------------------------------------------------------ perfis
def profiles(mods_dir):
    return util.read_json(os.path.join(mods_dir, PROFILES), {})


def save_profile(mods_dir, name, mods):
    p = profiles(mods_dir)
    p[name] = sorted(m["file"].replace(".disabled", "") for m in mods if m["enabled"])
    util.write_json(os.path.join(mods_dir, PROFILES), p)


def delete_profile(mods_dir, name):
    p = profiles(mods_dir)
    p.pop(name, None)
    util.write_json(os.path.join(mods_dir, PROFILES), p)


def load_profile(mods_dir, name, mods):
    want = set(profiles(mods_dir).get(name, []))
    for m in mods:
        set_enabled(m, m["file"].replace(".disabled", "") in want)


# ------------------------------------------------------------------ achar o mod quebrado
class Bisect:
    """Busca binária: desliga metade dos mods suspeitos; você abre o jogo e diz se deu
    certo. Em ~log2(N) testes acha o culpado. Dependências vão junto com quem precisa delas."""

    def __init__(self, mods_dir):
        self.dir = mods_dir
        mods = list_mods(mods_dir)
        self.original = {m["file"].replace(".disabled", ""): m["enabled"] for m in mods}
        self.suspects = [m["file"].replace(".disabled", "") for m in mods if m["enabled"]]
        self.testing = []
        self.step = 0

    def _apply(self, active):
        mods = list_mods(self.dir)
        need = set(active)
        # liga também as dependências dos que estão sendo testados
        changed = True
        while changed:
            changed = False
            on = [m for m in mods if m["file"].replace(".disabled", "") in need]
            for m in on:
                for r in requirements([dict(x, enabled=x["file"].replace(".disabled", "") in need)
                                       for x in mods], m):
                    b = r["file"].replace(".disabled", "")
                    if b not in need:
                        need.add(b)
                        changed = True
        base_on = {k for k, v in self.original.items() if v} - set(self.suspects)
        for m in mods:
            b = m["file"].replace(".disabled", "")
            set_enabled(m, b in need or b in base_on)

    def next(self):
        """Prepara o próximo teste. Devolve None quando achou (self.suspects[0])."""
        if len(self.suspects) <= 1:
            return None
        self.step += 1
        self.testing = self.suspects[:len(self.suspects) // 2]
        self._apply(self.testing)
        return self.testing

    def answer(self, broke):
        """broke=True: o jogo quebrou com a metade ligada -> o culpado está nela."""
        if broke:
            self.suspects = self.testing
        else:
            self.suspects = [s for s in self.suspects if s not in self.testing]

    def restore(self):
        for m in list_mods(self.dir):
            b = m["file"].replace(".disabled", "")
            if b in self.original:
                set_enabled(m, self.original[b])
