"""Configurações do Paper: modo "vanilla puro" e "redefinir para o padrão do Paper".

Modo vanilla: liga de volta as mecânicas que o Paper muda por padrão (TNT/trilho/tapete duper,
quebrar bedrock/portal com pistão, fio duper, farms que dependem de mobs longe, hoppers, TNT sem
limite por tick, cristal do End...). Redstone fica no motor VANILLA e a geração de mundo é a do
vanilla. Alcance de ativação, limite de TNT e hoppers ficam no spigot.yml (o Paper lê de lá).
Antes de mudar qualquer arquivo é feita uma cópia em config/backup-<data>/.

Editor de YAML linha a linha (sem bibliotecas): troca só os valores e mantém os comentários."""
import os
import re
import shutil
import time

BIG = 2147483647

VANILLA_GLOBAL = {
    "unsupported-settings.allow-headless-pistons": "true",
    "unsupported-settings.allow-permanent-block-break-exploits": "true",
    "unsupported-settings.allow-piston-duplication": "true",
    "unsupported-settings.allow-unsafe-end-portal-teleportation": "true",
    "unsupported-settings.skip-tripwire-hook-placement-validation": "true",
}

VANILLA_WORLD = {
    # entidades longe dos jogadores continuam vivas (0 = sem "activation range")
    "entities.activation-range.animals": "0",
    "entities.activation-range.flying-monsters": "0",
    "entities.activation-range.misc": "0",
    "entities.activation-range.monsters": "0",
    "entities.activation-range.raiders": "0",
    "entities.activation-range.villagers": "0",
    "entities.activation-range.tick-inactive-villagers": "true",
    "entities.spawning.filter-bad-tile-entity-nbt-from-falling-blocks": "false",
    "entities.spawning.all-chunks-are-slime-chunks": "false",
    "collisions.max-entity-collisions": str(BIG),
    "fixes.max-tnt-per-tick": str(BIG),
    "unsupported-settings.fix-invulnerable-end-crystal-exploit": "false",
    "fixes.disable-unloaded-chunk-enderpearl-exploit": "false",
    "fixes.falling-block-height-nerf": "disabled",
    "fixes.tnt-entity-height-nerf": "disabled",
    "fixes.fix-items-merging-through-walls": "false",
    "hopper.cooldown-when-full": "false",
    "hopper.amount": "1",
    "hopper.ignore-occluding-blocks": "false",
    "misc.redstone-implementation": "VANILLA",
    "misc.update-pathfinding-on-block-update": "true",
    "environment.optimize-explosions": "false",
    "environment.disable-explosion-knockback": "false",
    "tick-rates.hopper-check": "1",
    "tick-rates.hopper-transfer": "8",
}

# Só o ramo de desenvolvimento do Paper lê estas do paper-world-defaults.yml; nas versões
# lançadas elas não existem. São trocadas só quando o arquivo já as tem.
WORLD_IF_PRESENT = {k for k in VANILLA_WORLD if k.startswith(
    ("entities.activation-range.", "tick-rates.hopper-")) or k in ("fixes.max-tnt-per-tick",
                                                                  "hopper.amount")}

SPIGOT = "world-settings.default."
VANILLA_SPIGOT = {
    SPIGOT + "entity-activation-range.animals": "0",
    SPIGOT + "entity-activation-range.monsters": "0",
    SPIGOT + "entity-activation-range.raiders": "0",
    SPIGOT + "entity-activation-range.misc": "0",
    SPIGOT + "entity-activation-range.water": "0",
    SPIGOT + "entity-activation-range.villagers": "0",
    SPIGOT + "entity-activation-range.flying-monsters": "0",
    SPIGOT + "entity-activation-range.tick-inactive-villagers": "true",
    SPIGOT + "max-tnt-per-tick": str(BIG),
    SPIGOT + "hopper-amount": "1",
    SPIGOT + "ticks-per.hopper-transfer": "8",
    SPIGOT + "ticks-per.hopper-check": "1",
}

FILES = ("paper-global.yml", "paper-world-defaults.yml")


# ------------------------------------------------------------------ YAML simples
_LINE = re.compile(r"^(\s*)([A-Za-z0-9_.\-]+):(\s*)(.*)$")


def _paths(lines):
    """[(índice, caminho, indent, tem_valor)] para cada chave do arquivo."""
    out, stack = [], []
    for i, ln in enumerate(lines):
        if not ln.strip() or ln.lstrip().startswith(("#", "-")):
            continue
        m = _LINE.match(ln)
        if not m:
            continue
        ind = len(m.group(1))
        while stack and stack[-1][0] >= ind:
            stack.pop()
        path = ".".join([k for _, k in stack] + [m.group(2)])
        has_val = bool(m.group(4).strip()) and not m.group(4).strip().startswith("#")
        out.append((i, path, ind, has_val))
        stack.append((ind, m.group(2)))
    return out


def get_values(path, keys):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    found = {}
    for i, p, _ind, has_val in _paths(lines):
        if p in keys and has_val:
            found[p] = _LINE.match(lines[i]).group(4).strip()
    return found


def set_values(path, values):
    """Troca/cria as chaves (caminho com pontos) mantendo o resto do arquivo. Devolve quantas
    mudaram."""
    lines = []
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    changed = 0
    for key, val in values.items():
        idx = {p: (i, ind, hv) for i, p, ind, hv in _paths(lines)}
        if key in idx:
            i, ind, _hv = idx[key]
            m = _LINE.match(lines[i])
            new = f"{m.group(1)}{m.group(2)}: {val}"
            if lines[i] != new:
                lines[i] = new
                changed += 1
            continue
        # cria dentro do pai mais fundo que já existe
        parts = key.split(".")
        depth = 0
        for d in range(len(parts) - 1, 0, -1):
            if ".".join(parts[:d]) in idx:
                depth = d
                break
        if depth:
            pi, pind, _ = idx[".".join(parts[:depth])]
            ins = pi + 1
            while ins < len(lines) and (not lines[ins].strip() or
                                        len(lines[ins]) - len(lines[ins].lstrip()) > pind):
                ins += 1
            while ins > pi + 1 and not lines[ins - 1].strip():
                ins -= 1
            child_ind = pind + 2
        else:
            ins, child_ind = len(lines), 0
        block = []
        for d, part in enumerate(parts[depth:]):
            last = depth + d == len(parts) - 1
            block.append(" " * (child_ind + 2 * d) + part + (f": {val}" if last else ":"))
        lines[ins:ins] = block
        changed += 1
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return changed


# ------------------------------------------------------------------ modos
def config_dir(server_root):
    return os.path.join(server_root, "config")


def generated(server_root):
    return all(os.path.isfile(os.path.join(config_dir(server_root), f)) for f in FILES)


def _world_files(server_root):
    out = []
    for d in os.listdir(server_root):
        p = os.path.join(server_root, d, "paper-world.yml")
        if os.path.isfile(p):
            out.append(p)
    return out


def _spigot_file(server_root):
    p = os.path.join(server_root, "spigot.yml")
    return p if os.path.isfile(p) else None


def _world_values(path):
    """VANILLA_WORLD sem as chaves que esta versão do Paper não tem."""
    have = get_values(path, WORLD_IF_PRESENT)
    return {k: v for k, v in VANILLA_WORLD.items() if k not in WORLD_IF_PRESENT or k in have}


def _spigot_overrides(path):
    """Chaves de VANILLA_SPIGOT repetidas num mundo específico (valem mais que o padrão)."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    ends = tuple(k[len(SPIGOT) - 1:] for k in VANILLA_SPIGOT)
    return {p for _i, p, _ind, hv in _paths(lines) if hv and p.startswith("world-settings.") and
            not p.startswith(SPIGOT) and p.endswith(ends)}


def backup(server_root):
    """Copia os .yml do Paper e o spigot.yml para config/backup-<data>/ e devolve a pasta."""
    dest = os.path.join(config_dir(server_root), "backup-" + time.strftime("%Y%m%d-%H%M%S"))
    base, i = dest, 2
    while os.path.exists(dest):
        dest, i = f"{base}-{i}", i + 1
    os.makedirs(dest)
    for f in FILES:
        p = os.path.join(config_dir(server_root), f)
        if os.path.isfile(p):
            shutil.copy2(p, dest)
    if _spigot_file(server_root):
        shutil.copy2(_spigot_file(server_root), dest)
    for p in _world_files(server_root):
        shutil.copy2(p, os.path.join(dest, os.path.basename(os.path.dirname(p)) +
                                     "__paper-world.yml"))
    return dest


def apply_vanilla(server_root):
    """Só funciona depois que o Paper gerou os arquivos (servidor ligado 1 vez)."""
    if not generated(server_root):
        return None
    if is_vanilla(server_root):
        return 0                          # nada a mudar: sem um backup novo a cada partida
    backup(server_root)
    cd = config_dir(server_root)
    n = set_values(os.path.join(cd, "paper-global.yml"), VANILLA_GLOBAL)
    world = os.path.join(cd, "paper-world-defaults.yml")
    n += set_values(world, _world_values(world))
    sp = _spigot_file(server_root)
    if sp:
        _drop_keys(sp, _spigot_overrides(sp))
        n += set_values(sp, VANILLA_SPIGOT)
    # arquivos por mundo podem sobrescrever o padrão: remove as mesmas chaves deles
    for p in _world_files(server_root):
        _drop_keys(p, VANILLA_WORLD)
    return n


def _drop_keys(path, keys):
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    kill = {i for i, p, _ind, hv in _paths(lines) if p in keys and hv}
    if kill:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(l for i, l in enumerate(lines) if i not in kill) + "\n")


def is_vanilla(server_root):
    if not generated(server_root):
        return False
    cd = config_dir(server_root)
    g = get_values(os.path.join(cd, "paper-global.yml"), VANILLA_GLOBAL)
    world = os.path.join(cd, "paper-world-defaults.yml")
    w = get_values(world, VANILLA_WORLD)
    sp = _spigot_file(server_root)
    s = get_values(sp, VANILLA_SPIGOT) if sp else VANILLA_SPIGOT
    return all(g.get(k) == v for k, v in VANILLA_GLOBAL.items()) and \
        all(w.get(k) == v for k, v in _world_values(world).items()) and \
        all(s.get(k) == v for k, v in VANILLA_SPIGOT.items()) and \
        not (sp and _spigot_overrides(sp)) and \
        not any(get_values(p, VANILLA_WORLD) for p in _world_files(server_root))


def reset_defaults(server_root):
    """Tira os .yml do Paper (vão para o backup); o Paper recria tudo no padrão ao ligar. Do
    spigot.yml saem só as chaves do modo vanilla: o resto é do usuário."""
    dest = backup(server_root)
    for f in FILES:
        p = os.path.join(config_dir(server_root), f)
        if os.path.isfile(p):
            os.remove(p)
    for p in _world_files(server_root):
        os.remove(p)
    if _spigot_file(server_root):
        _drop_keys(_spigot_file(server_root), VANILLA_SPIGOT)
    return dest
