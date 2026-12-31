"""Liberar espaço: só o que o launcher sabe refazer ou que já está na lixeira dele.
Mundos, mods e a .minecraft nunca entram na lista."""
import os
import shutil

from . import instances, server, util


def _size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    n = 0
    for r, _d, fs in os.walk(p):
        for f in fs:
            try:
                n += os.lstat(os.path.join(r, f)).st_size
            except OSError:
                pass
    return n


def _used_versions():
    todo = [v for c in instances.list_instances() for v in (c.get("version_id"), c.get("mc_version"))
            if v]
    out = set()
    while todo:
        v = todo.pop()
        if v in out:
            continue
        out.add(v)
        d = util.read_dict(os.path.join(util.VERSIONS, v, f"{v}.json"))
        todo += [x for x in (d.get("inheritsFrom"), d.get("jar")) if x]
    return out


def _logs():
    out = []
    dirs = [instances.game_dir(c["name"]) for c in instances.list_instances()
            if not c.get("game_dir")] + [server.server_dir(c["name"]) for c in server.list_servers()]
    for d in dirs:
        for sub, keep in (("logs", ("latest.log", "debug.log")), ("crash-reports", ())):
            p = os.path.join(d, sub)
            if os.path.isdir(p) and not os.path.islink(p):
                out += [os.path.join(p, f) for f in os.listdir(p)
                        if f not in keep and f.endswith((".gz", ".log", ".txt"))]
    return out


def _inside(folder):
    return [os.path.join(folder, f) for f in os.listdir(folder)] if os.path.isdir(folder) else []


def scan():
    """[{key, title, desc, paths, size}] do que dá para apagar."""
    used = _used_versions()
    items = [("maps", "Desenhos dos mapas dos mundos", "São refeitos quando você abre o mapa.",
              _inside(os.path.join(util.CACHE, "mapas"))),
             ("logs", "Registros e relatórios de erro antigos", "Das instâncias e dos servidores.",
              _logs()),
             ("versions", "Versões do Minecraft sem uso", "Nenhuma instância usa. O launcher baixa "
              "de novo se precisar.",
              [p for p in _inside(util.VERSIONS) if os.path.isdir(p) and
               os.path.basename(p) not in used]),
             ("trash", "Lixeira do launcher", "Mods, servidores e mundos que você excluiu. Depois "
              "disso não dá para recuperar.", _inside(os.path.join(util.DATA, "lixeira")))]
    out = [{"key": k, "title": t, "desc": d, "paths": p, "size": sum(map(_size, p))}
           for k, t, d, p in items]
    return [i for i in out if i["size"]]


def clean(keys):
    """Procura de novo (algo pode ter entrado em uso) e apaga. Devolve (bytes, falhas)."""
    freed = failed = 0
    root = os.path.normcase(os.path.realpath(util.DATA)) + os.sep
    for i in scan():
        if i["key"] not in keys:
            continue
        for p in i["paths"]:
            if os.path.islink(p) or not os.path.normcase(os.path.realpath(p)).startswith(root):
                continue
            n = _size(p)
            try:
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
                freed += n
            except OSError:
                failed += 1
    return freed, failed
