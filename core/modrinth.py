"""Busca e instalação de mods pelo Modrinth (com dependências obrigatórias automáticas)."""
import json
import os
import urllib.parse

from . import util

API = "https://api.modrinth.com/v2"

# Pacote de desempenho (todos para Fabric). Os que não existirem para a versão são pulados.
FPS_PACK = [
    ("sodium", "Sodium — motor de renderização muito mais rápido"),
    ("lithium", "Lithium — otimiza física, IA e lógica do mundo"),
    ("ferrite-core", "FerriteCore — reduz o uso de memória RAM"),
    ("entityculling", "EntityCulling — não desenha entidades escondidas"),
    ("immediatelyfast", "ImmediatelyFast — acelera HUD, textos e itens"),
    ("modernfix", "ModernFix — carrega mais rápido e usa menos RAM"),
    ("dynamic-fps", "Dynamic FPS — reduz o FPS quando o jogo está minimizado"),
    ("krypton", "Krypton — otimiza a parte de rede"),
    ("moreculling", "More Culling — esconde faces de blocos que não aparecem"),
    ("c2me-fabric", "C2ME — gera e carrega chunks usando todos os núcleos"),
]
EXTRA_SHADERS = ("iris", "Iris — shaders compatíveis com o Sodium")
EXTRA_HORIZONS = ("distanthorizons", "Distant Horizons — enxerga muito longe com LOD, sem matar o FPS")


def _q(v):
    return urllib.parse.quote(json.dumps(v, separators=(",", ":")))


def _loaders(loader):
    """O Paper também roda os plugins feitos para Spigot e Bukkit."""
    return ["paper", "spigot", "bukkit"] if loader == "paper" else [loader]


def search(query, mc_version=None, loader="fabric", project_type="mod", limit=30, index="relevance",
           category=None, offset=0):
    facets = [[f"project_type:{project_type}"]]
    if category:
        facets.append([f"categories:{category}"])
    if mc_version:
        facets.append([f"versions:{mc_version}"])
    if loader and project_type == "mod":
        facets.append([f"categories:{loader}"])
    elif loader and project_type == "plugin":
        facets.append([f"categories:{x}" for x in _loaders(loader)])
    url = (f"{API}/search?query={urllib.parse.quote(query or '')}&limit={limit}"
           f"&offset={offset}&index={index}&facets={_q(facets)}")
    return util.get_json(url)["hits"]


def project_versions(project, mc_version, loader="fabric"):
    params = f"game_versions={_q([mc_version])}"
    if loader:
        params += f"&loaders={_q(_loaders(loader))}"
    return util.get_json(f"{API}/project/{urllib.parse.quote(project)}/version?{params}")


def best_version(project, mc_version, loader="fabric"):
    vs = project_versions(project, mc_version, loader)
    if not vs:
        return None
    # preferir release > beta > alpha, depois a mais nova
    rank = {"release": 0, "beta": 1, "alpha": 2}
    vs.sort(key=lambda v: (rank.get(v.get("version_type"), 3), v["date_published"]), reverse=False)
    best_type = rank.get(vs[0].get("version_type"), 3)
    same = [v for v in vs if rank.get(v.get("version_type"), 3) == best_type]
    return max(same, key=lambda v: v["date_published"])


def _primary_file(version):
    files = version.get("files", [])
    return next((f for f in files if f.get("primary")), files[0] if files else None)


def installed_index(mods_dir):
    path = os.path.join(mods_dir, ".modrinth.json")
    return {k: v for k, v in util.read_dict(path).items() if isinstance(v, dict)}, path


def install(project, mc_version, loader, mods_dir, progress, _seen=None, skip_if_present=None,
            _is_dep=False):
    """Instala um mod e as dependências obrigatórias. Retorna lista de nomes instalados.
    O jar novo é baixado e conferido antes de os antigos (versão velha, cópia desligada, outro
    arquivo do mesmo mod) irem para dados/lixeira/mods.
    skip_if_present(projeto) -> True pula uma DEPENDÊNCIA que já está na pasta."""
    _seen = _seen if _seen is not None else set()
    if project in _seen:
        return []
    _seen.add(project)
    v = best_version(project, mc_version, loader)
    if v is None:
        raise LookupError(f"'{project}' não tem versão para {loader} {mc_version}.")
    pid = v["project_id"]
    if pid in _seen and pid != project:
        return []
    _seen.add(pid)
    index, ipath = installed_index(mods_dir)
    if _is_dep:
        old = index.get(pid)
        if old and old.get("file") and any(os.path.exists(os.path.join(mods_dir, n))
                       for n in (old["file"], old["file"] + ".disabled")):
            if os.path.exists(os.path.join(mods_dir, old["file"] + ".disabled")) and \
                    not os.path.exists(os.path.join(mods_dir, old["file"])):
                os.rename(os.path.join(mods_dir, old["file"] + ".disabled"),
                          os.path.join(mods_dir, old["file"]))
            return []                       # já instalada pelo launcher
        if skip_if_present:
            try:
                proj = util.get_json(f"{API}/project/{pid}")
            except Exception:
                proj = {}
            if proj and skip_if_present(proj):
                return []
    installed = []
    f = _primary_file(v)
    if f is None:
        return []
    from . import modmanager
    progress(f"Baixando {f['filename']}...", None)
    final = os.path.join(mods_dir, f["filename"])
    sha1 = f.get("hashes", {}).get("sha1")
    if not (sha1 and util.file_ok(final, sha1)):
        tmp = final + ".baixando"
        try:
            util.download_file(f["url"], tmp, sha1)
            modmanager.put_jar(tmp, final, also=[(index.get(pid) or {}).get("file")])
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    else:
        modmanager.put_jar(final, final, also=[(index.get(pid) or {}).get("file")])
    index, ipath = installed_index(mods_dir)
    index[pid] = {"file": f["filename"], "version": v["version_number"], "slug": project}
    util.write_json(ipath, index)
    installed.append(f["filename"])
    for dep in v.get("dependencies", []):
        if dep.get("dependency_type") != "required":
            continue
        dep_pid = dep.get("project_id")
        if not dep_pid and dep.get("version_id"):      # alguns mods apontam só a versão
            try:
                dep_pid = util.get_json(f"{API}/version/{dep['version_id']}")["project_id"]
            except Exception:
                dep_pid = None
        if dep_pid:
            try:
                installed += install(dep_pid, mc_version, loader, mods_dir, progress, _seen,
                                     skip_if_present, _is_dep=True)
            except LookupError:
                pass    # quem chamou confere o jar depois e avisa o que faltou
    return installed


def install_fps_pack(mc_version, mods_dir, progress, shaders=False, horizons=False):
    pack = list(FPS_PACK) + ([EXTRA_SHADERS] if shaders else []) + ([EXTRA_HORIZONS] if horizons else [])
    ok, skipped = [], []
    seen = set()
    for i, (slug, desc) in enumerate(pack):
        progress(f"Pacote FPS: {desc.split(' — ')[0]}", i / len(pack))
        try:
            install(slug, mc_version, "fabric", mods_dir, progress, seen)
            ok.append(slug)
        except LookupError:                 # não existe para esta versão; erro de rede sobe
            skipped.append(slug)
    progress("Pacote FPS instalado", 1.0)
    return ok, skipped


def install_resource(project, mc_version, dest_dir, progress, loader=None):
    """Resource packs / shader packs / data packs (loader="datapack")."""
    os.makedirs(dest_dir, exist_ok=True)
    v = best_version(project, mc_version, loader=loader)
    if v is None:
        raise LookupError("Sem versão compatível.")
    f = _primary_file(v)
    progress(f"Baixando {f['filename']}...", None)
    util.download_file(f["url"], os.path.join(dest_dir, f["filename"]), f.get("hashes", {}).get("sha1"))
    return f["filename"]
