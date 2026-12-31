"""Verificador e autocompletar de .mcfunction, usando a árvore de comandos real da versão
(commands.json gerado pelo próprio Minecraft — o mesmo formato do Brigadier)."""
import difflib
import re

SELECTORS = ("@a", "@p", "@r", "@s", "@e", "@n")
NUM = re.compile(r"-?(\d+\.?\d*|\.\d+)")
ID_RE = re.compile(r"^#?([a-z0-9_.\-]+:)?[a-z0-9_.\-/]+$")
SEL_ARGS = ("type=", "tag=", "name=", "distance=", "limit=", "sort=", "scores={", "nbt=",
            "level=", "gamemode=", "team=", "x=", "y=", "z=", "dx=", "dy=", "dz=",
            "x_rotation=", "y_rotation=", "advancements={", "predicate=")

# parser → registro (para checar ids e sugerir)
PARSER_REG = {
    "minecraft:item_stack": "minecraft:item", "minecraft:item_predicate": "minecraft:item",
    "minecraft:block_state": "minecraft:block", "minecraft:block_predicate": "minecraft:block",
    "minecraft:particle": "minecraft:particle_type", "minecraft:dimension": "minecraft:dimension",
    "minecraft:function": "function", "minecraft:loot_table": "minecraft:loot_table",
    "minecraft:loot_predicate": "minecraft:predicate",
    "minecraft:loot_modifier": "minecraft:item_modifier",
    "minecraft:dialog": "minecraft:dialog",
}
# registros cujos ids o pack pode criar (não acusar "não existe" fora de minecraft:)
DATA_DRIVEN = {"function", "minecraft:loot_table", "minecraft:predicate",
               "minecraft:item_modifier", "minecraft:advancement", "minecraft:recipe",
               "minecraft:dimension", "minecraft:dialog", "minecraft:enchantment",
               "minecraft:damage_type", "minecraft:worldgen/structure",
               "minecraft:worldgen/template_pool", "minecraft:worldgen/biome",
               "minecraft:timeline", "minecraft:test_instance", "minecraft:jukebox_song",
               "minecraft:painting_variant", "minecraft:trim_material",
               "minecraft:trim_pattern", "minecraft:banner_pattern", "minecraft:instrument"}

PT = {
    "brigadier:integer": "número inteiro", "brigadier:float": "número", "brigadier:double":
    "número", "brigadier:bool": "true/false", "brigadier:string": "texto",
    "minecraft:entity": "entidade (@a, @p, @s, @e, nome)", "minecraft:block_pos":
    "posição x y z", "minecraft:vec3": "posição x y z", "minecraft:vec2": "x z",
    "minecraft:item_stack": "item", "minecraft:block_state": "bloco", "minecraft:component":
    "texto JSON/SNBT", "minecraft:message": "mensagem", "minecraft:objective": "placar",
    "minecraft:score_holder": "quem tem pontos", "minecraft:nbt_path": "caminho NBT",
    "minecraft:function": "função (ns:nome)", "minecraft:resource_location": "id (ns:nome)",
    "minecraft:time": "tempo (20t, 1s, 1d)", "minecraft:rotation": "rotação",
    "minecraft:game_profile": "jogador", "minecraft:block_predicate": "bloco ou #tag",
    "minecraft:item_predicate": "item ou #tag", "minecraft:int_range": "faixa (1..5)",
    "minecraft:gamemode": "modo de jogo", "minecraft:resource": "id",
}


ENUMS = {
    "minecraft:gamemode": ["survival", "creative", "adventure", "spectator"],
    "minecraft:entity_anchor": ["eyes", "feet"],
    "minecraft:operation": ["=", "+=", "-=", "*=", "/=", "%=", "<", ">", "><"],
    "minecraft:template_mirror": ["none", "front_back", "left_right"],
    "minecraft:template_rotation": ["none", "clockwise_90", "counterclockwise_90", "180"],
    "minecraft:heightmap": ["world_surface", "motion_blocking", "motion_blocking_no_leaves",
                            "ocean_floor"],
    "minecraft:team_color": ["black", "dark_blue", "dark_green", "dark_aqua", "dark_red",
                             "dark_purple", "gold", "gray", "dark_gray", "blue", "green",
                             "aqua", "red", "light_purple", "yellow", "white", "reset"],
}
REG_LABEL = {"minecraft:entity_type": "entidade", "minecraft:mob_effect": "efeito",
             "minecraft:enchantment": "encantamento", "minecraft:attribute": "atributo",
             "minecraft:damage_type": "tipo de dano", "minecraft:particle_type": "partícula",
             "minecraft:advancement": "conquista", "minecraft:recipe": "receita",
             "minecraft:loot_table": "loot table", "minecraft:predicate": "predicado",
             "minecraft:worldgen/biome": "bioma", "minecraft:worldgen/structure": "estrutura",
             "minecraft:dimension": "dimensão", "minecraft:sound_event": "som"}


class Err:
    __slots__ = ("a", "b", "msg", "sev")

    def __init__(self, a, b, msg, sev="error"):
        self.a, self.b, self.msg, self.sev = a, b, msg, sev


# ------------------------------------------------------------------ leitura básica
def _end_word(s, i):
    j = i
    while j < len(s) and s[j] != " ":
        j += 1
    return j


def _balanced(s, i):
    """De s[i] ({, [, (, " ou ') até o fecho correspondente. Retorna fim ou -1."""
    pairs = {"{": "}", "[": "]", "(": ")"}
    stack, j = [], i
    while j < len(s):
        c = s[j]
        if c in "\"'":
            q = c
            j += 1
            while j < len(s) and s[j] != q:
                if s[j] == "\\":
                    j += 1
                j += 1
            if j >= len(s):
                return -1
        elif c in pairs:
            stack.append(pairs[c])
        elif c in "}])":
            if not stack or stack.pop() != c:
                return -1
            if not stack:
                return j + 1
        elif not stack:
            return j
        j += 1
    return -1 if stack else j


def _chunk(s, i):
    """Lê até o próximo espaço fora de chaves/colchetes/aspas."""
    j = i
    while j < len(s) and s[j] != " ":
        if s[j] in "{[(\"'":
            k = _balanced(s, j)
            if k < 0:
                return -1
            j = k
        else:
            j += 1
    return j


# ------------------------------------------------------------------ argumentos
def _coord(tok, caret_ok=True):
    if tok.startswith(("~", "^")):
        if tok[0] == "^" and not caret_ok:
            return False
        rest = tok[1:]
        return rest == "" or bool(NUM.fullmatch(rest))
    return bool(NUM.fullmatch(tok))


def _coords(s, i, n, caret_ok=True):
    j, toks = i, []
    for k in range(n):
        if k:
            if j >= len(s) or s[j] != " ":
                return j, f"Faltam coordenadas (precisa de {n})."
            j += 1
        e = _end_word(s, j)
        tok = s[j:e]
        if not tok or not _coord(tok, caret_ok):
            return j, f"Coordenada inválida: '{tok}'" if tok else f"Faltam coordenadas " \
                                                                  f"(precisa de {n})."
        toks.append(tok)
        j = e
    carets = sum(t.startswith("^") for t in toks)
    if carets and carets != len(toks):
        return j, Err(i, j, "Não dá para misturar ^ com ~ ou números nas coordenadas.")
    return j, None


def _selector(s, i, props, allow_star=False, profile=False):
    if s.startswith("@", i):
        if i + 1 >= len(s) or s[i + 1] not in "parsen":
            return _end_word(s, i), f"Seletor inválido: {s[i:_end_word(s, i)]} " \
                                    f"(use {', '.join(SELECTORS)})"
        j = i + 2
        sel = s[i:j]
        args = ""
        if j < len(s) and s[j] == "[":
            k = _balanced(s, j)
            if k < 0:
                return len(s), "Falta fechar o ] do seletor."
            args = s[j + 1:k - 1]
            j = k
            for part in _split_top(args):
                key = part.split("=", 1)[0].strip()
                if part.strip() and "=" not in part:
                    return j, f"Argumento de seletor sem '=': {part.strip()}"
                if key and not any(a.startswith(key + "=") or a.startswith(key + "={")
                                   for a in SEL_ARGS):
                    return j, f"Argumento de seletor desconhecido: {key}"
        if j < len(s) and s[j] != " ":
            return j, "Espaço esperado depois do seletor."
        if props.get("amount") == "single" and sel in ("@a", "@e") and \
                not re.search(r"limit\s*=\s*1(?!\d)", args):
            return j, f"Aqui só pode UMA entidade: use @s/@p/@n/@r ou {sel}[limit=1]."
        if props.get("type") == "players" and sel in ("@e", "@n") and \
                "type=minecraft:player" not in args.replace(" ", "") and \
                "type=player" not in args.replace(" ", ""):
            return j, f"Aqui só pode jogador: use @a/@p/@s/@r ou {sel}[type=player]."
        return j, None
    e = _end_word(s, i)
    tok = s[i:e]
    if allow_star and tok == "*":
        return e, None
    if not tok:
        return i, "Falta o alvo."
    if re.fullmatch(r"[0-9a-fA-F]{1,8}-[0-9a-fA-F]{1,4}-[0-9a-fA-F]{1,4}-[0-9a-fA-F]{1,4}-"
                    r"[0-9a-fA-F]{1,12}", tok):
        return e, None
    if not allow_star and not re.fullmatch(r"[A-Za-z0-9_]{1,16}", tok) and not profile:
        return e, Err(i, e, f"Nome de jogador inválido: '{tok}'", "weak")
    return e, None


def _split_top(args):
    out, depth, cur, q = [], 0, "", None
    for c in args:
        if q:
            cur += c
            if c == q:
                q = None
            continue
        if c in "\"'":
            q = c
        elif c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
        if c == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
    out.append(cur)
    return out


class Ctx:
    """O que o verificador precisa saber da versão e do pack."""

    def __init__(self, vd=None, resolve=None):
        self.vd = vd                      # core.datapack.VersionData
        self.resolve = resolve            # (registry, id) -> bool  (existe no pack?)

    def ids(self, reg):
        if not self.vd:
            return set()
        if reg == "function":
            return set()
        return self.vd.ids(reg)

    def exists(self, reg, rid, tag=False):
        """True / False / None (não sei)."""
        full = rid if ":" in rid else "minecraft:" + rid
        if self.resolve and self.resolve(("tags/" if tag else "") + reg, full):
            return True
        if tag:
            if not self.vd:
                return None
            name = full.split(":", 1)[1]
            folder = reg.split(":", 1)[-1]
            if full.startswith("minecraft:") and (
                    name in self.vd.vanilla_ids("tags/" + folder) or
                    name in self.vd.vanilla_ids("tags/" + folder + "s")):
                return True
            return None if not full.startswith("minecraft:") else False
        if reg in DATA_DRIVEN and not full.startswith("minecraft:"):
            return False if self.resolve else None
        known = self.ids(reg)
        if not known:
            return None
        return full in known


def _id_arg(s, i, ctx, reg, tag_ok=False, label="id"):
    """Lê um id (ns:caminho, opcionalmente #tag) e confere se existe."""
    e = _end_word(s, i)
    for stop in "[{":
        k = s.find(stop, i, e)
        if k >= 0:
            e = k
    tok = s[i:e]
    if not tok:
        return e, f"Falta o {label}.", None
    is_tag = tok.startswith("#")
    if is_tag and not tag_ok:
        return e, f"Aqui não aceita #tag, só um {label}.", None
    if not ID_RE.fullmatch(tok):
        bad = "maiúsculas" if tok.lower() != tok else "caracteres inválidos"
        return e, f"Id inválido '{tok}' ({bad}; use a-z, 0-9, _ - . /).", None
    if label == "id":
        label = REG_LABEL.get(reg, "id")
    if reg:
        ok = ctx.exists(reg, tok.lstrip("#"), tag=is_tag)
        if ok is False:
            name = tok.lstrip("#")
            full = name if ":" in name else "minecraft:" + name
            sug = ""
            pool = ctx.ids(reg)
            if pool and not is_tag:
                m = difflib.get_close_matches(full, pool, 1, 0.7)
                if m:
                    sug = f" Você quis dizer {m[0]}?"
            what = "tag" if is_tag else label
            sev = "warning" if (reg in DATA_DRIVEN or is_tag) else "error"
            return e, Err(i, e, f"{what.capitalize()} '{tok}' não existe.{sug}", sev), \
                (reg, tok)
    return e, None, (reg, tok)


def _block(s, i, ctx, predicate):
    e, err, ref = _id_arg(s, i, ctx, "minecraft:block", tag_ok=predicate, label="bloco")
    if isinstance(err, str):
        return e, err
    j = e
    if j < len(s) and s[j] == "[":
        k = _balanced(s, j)
        if k < 0:
            return len(s), "Falta fechar o ] das propriedades do bloco."
        if ctx.vd and ref and not ref[1].startswith("#") and err is None:
            full = ref[1] if ":" in ref[1] else "minecraft:" + ref[1]
            props = ctx.vd.blocks.get(full)
            if props is not None:
                for part in _split_top(s[j + 1:k - 1]):
                    if not part.strip():
                        continue
                    key, _, val = part.partition("=")
                    key, val = key.strip(), val.strip()
                    if key not in props:
                        return k, Err(j, k, f"O bloco {full} não tem a propriedade '{key}'"
                                            + (f" (tem: {', '.join(props)})" if props else
                                               " (não tem propriedades)"))
                    if val not in props[key]:
                        return k, Err(j, k, f"'{key}' não aceita '{val}' (aceita: "
                                            f"{', '.join(props[key])})")
        j = k
    if j < len(s) and s[j] == "{":
        k = _balanced(s, j)
        if k < 0:
            return len(s), "Falta fechar o } do NBT."
        j = k
    return j, err


def _item(s, i, ctx, predicate):
    if predicate and s.startswith("*", i):
        e = i + 1
    else:
        e, err, _ = _id_arg(s, i, ctx, "minecraft:item", tag_ok=predicate, label="item")
        if isinstance(err, str):
            return e, err
        if err:
            return _chunk(s, e) if _chunk(s, e) > 0 else e, err
    for op in "[{":
        if e < len(s) and s[e] == op:
            k = _balanced(s, e)
            if k < 0:
                return len(s), f"Falta fechar o {']' if op == '[' else '}'}."
            e = k
    return e, None


def consume(node, s, i, ctx):
    """Consome um argumento. Retorna (fim, erro|None). erro pode ser str ou Err."""
    p = node.get("parser", "")
    props = node.get("properties") or {}
    if p in ("brigadier:integer", "brigadier:long"):
        e = _end_word(s, i)
        tok = s[i:e]
        if not re.fullmatch(r"-?\d+", tok):
            return e, f"Esperava um número inteiro, veio '{tok}'."
        v = int(tok)
        if "min" in props and v < props["min"] or "max" in props and v > props["max"]:
            return e, f"{v} fora do limite ({props.get('min', '…')} a {props.get('max', '…')})."
        return e, None
    if p in ("brigadier:float", "brigadier:double"):
        e = _end_word(s, i)
        tok = s[i:e]
        if not NUM.fullmatch(tok):
            return e, f"Esperava um número, veio '{tok}'."
        v = float(tok)
        if "min" in props and v < props["min"] or "max" in props and v > props["max"]:
            return e, f"{tok} fora do limite ({props.get('min', '…')} a {props.get('max', '…')})."
        return e, None
    if p == "brigadier:bool":
        e = _end_word(s, i)
        return e, None if s[i:e] in ("true", "false") else f"Esperava true ou false, " \
                                                           f"veio '{s[i:e]}'."
    if p == "brigadier:string":
        t = props.get("type")
        if t == "greedy":
            return len(s), None
        if t == "phrase" and s.startswith(('"', "'"), i):
            k = _balanced(s, i)
            return (len(s), "Falta fechar as aspas.") if k < 0 else (k, None)
        e = _end_word(s, i)
        return e, None if e > i else "Falta o texto."
    if p == "minecraft:message":
        return len(s), None
    if p in ("minecraft:entity",):
        return _selector(s, i, props)
    if p == "minecraft:score_holder":
        return _selector(s, i, props, allow_star=True)
    if p == "minecraft:game_profile":
        return _selector(s, i, props, profile=True)
    if p == "minecraft:block_pos":
        return _coords(s, i, 3)
    if p == "minecraft:vec3":
        return _coords(s, i, 3)
    if p in ("minecraft:vec2", "minecraft:column_pos"):
        return _coords(s, i, 2)
    if p == "minecraft:rotation":
        return _coords(s, i, 2, caret_ok=False)
    if p in ("minecraft:block_state", "minecraft:block_predicate"):
        return _block(s, i, ctx, p == "minecraft:block_predicate")
    if p in ("minecraft:item_stack", "minecraft:item_predicate"):
        return _item(s, i, ctx, p == "minecraft:item_predicate")
    if p == "minecraft:time":
        e = _end_word(s, i)
        return e, None if re.fullmatch(r"\d*\.?\d+[dst]?", s[i:e]) else \
            f"Tempo inválido '{s[i:e]}' (ex.: 20, 20t, 5s, 1d)."
    if p in ("minecraft:resource", "minecraft:resource_key", "minecraft:resource_or_tag",
             "minecraft:resource_or_tag_key", "minecraft:function", "minecraft:dimension",
             "minecraft:particle", "minecraft:loot_table", "minecraft:loot_predicate",
             "minecraft:loot_modifier", "minecraft:dialog", "minecraft:resource_location"):
        if s.startswith(("{", "["), i):              # loot table/predicado inline
            k = _balanced(s, i)
            return (len(s), "Falta fechar o }.") if k < 0 else (k, None)
        reg = props.get("registry") or PARSER_REG.get(p)
        tag_ok = p in ("minecraft:resource_or_tag", "minecraft:resource_or_tag_key",
                       "minecraft:function")
        e, err, _ = _id_arg(s, i, ctx, reg, tag_ok=tag_ok,
                            label="função" if p == "minecraft:function" else "id")
        if p == "minecraft:particle" and not err:
            k = _chunk(s, e)
            e = k if k > 0 else e
        return e, err
    if p in ("minecraft:nbt_compound_tag",):
        if not s.startswith("{", i):
            return _end_word(s, i), "Esperava um NBT começando com {."
        k = _balanced(s, i)
        return (len(s), "Falta fechar o } do NBT.") if k < 0 else (k, None)
    if p in ("minecraft:component", "minecraft:style"):
        if s.startswith(("{", "[", '"', "'"), i):
            k = _balanced(s, i)
            if k < 0:
                return len(s), "Texto JSON sem fechar ({, [ ou aspas)."
            return k, None
        e = _end_word(s, i)
        return e, None
    enum = ENUMS.get(p)
    if enum:
        e = _end_word(s, i)
        if s[i:e] not in enum:
            m = difflib.get_close_matches(s[i:e], enum, 1, 0.5)
            return e, f"'{s[i:e]}' não vale: use {', '.join(enum)}" + (
                f" (quis dizer {m[0]}?)" if m else "")
        return e, None
    if p == "minecraft:swizzle":
        e = _end_word(s, i)
        t = s[i:e]
        ok = t and set(t) <= set("xyz") and len(set(t)) == len(t)
        return e, None if ok else "Use uma combinação de x, y, z (ex.: xz)."
    k = _chunk(s, i)                                  # nbt_path, nbt_tag, ranges, etc.
    if k < 0:
        return len(s), "Falta fechar {, [ ou aspas."
    return (k, None) if k > i else (i, "Falta um argumento.")


# ------------------------------------------------------------------ caminhada na árvore
def _target(root, node):
    r = node.get("redirect")
    if r:
        n = root
        for k in r:
            n = n["children"][k]
        return n
    if not node.get("children") and not node.get("executable") and node.get("type") == "literal":
        return root                                   # execute … run → volta à raiz
    return None


def _children(root, node):
    t = _target(root, node)
    return (t or node).get("children") or {}


def check_line(line, ctx):
    """Erros de uma linha de comando (sem a / inicial). Lista de Err."""
    tree = ctx.vd.commands if ctx.vd else None
    s = line.rstrip()
    lead = len(s) - len(s.lstrip())
    s0 = s.lstrip()
    if not s0 or s0.startswith("#"):
        return []
    if s0.startswith("$"):
        return []                                     # linha de macro: só no jogo
    if s0.startswith("/"):
        return [Err(lead, lead + 1, "Em .mcfunction os comandos vão sem a barra /.")]
    if not tree:
        return []
    best = [None]

    def fail(pos, msg, end=None, sev="error"):
        e = msg if isinstance(msg, Err) else Err(pos, end if end is not None else max(
            pos + 1, _end_word(s0, pos)), msg, sev)
        if best[0] is None or e.a > best[0].a or (
                e.a == best[0].a and best[0].sev == "weak" and e.sev != "weak"):
            best[0] = e

    warns = []
    seen = set()

    def walk(node, i, executable):
        key = (id(node), i)
        if key in seen:
            return False
        seen.add(key)
        if i >= len(s0):
            if executable:
                return True
            fail(i, "Comando incompleto: falta " + _expect(_children(tree, node)), end=i + 1)
            return False
        if s0[i] != " ":
            fail(i, "Espaço esperado.")
            return False
        j = i + 1
        if j >= len(s0) or s0[j] == " ":
            fail(j, "Espaço a mais." if j < len(s0) else "Espaço sobrando no fim.",
                 end=j + 1, sev="error")
            return False
        return step(_children(tree, node), j)

    def step(children, j):
        e = _end_word(s0, j)
        word = s0[j:e]
        lit = children.get(word)
        if lit is not None and lit.get("type") == "literal":
            if walk(lit, e, lit.get("executable", False) or bool(lit.get("redirect"))
                    and _target(tree, lit).get("executable", False)):
                return True
        for name, ch in children.items():
            if ch.get("type") != "argument":
                continue
            end, err = consume(ch, s0, j, ctx)
            if isinstance(err, Err) and err.sev == "warning" and not err.msg.startswith(
                    "Nome"):
                warns.append(err)
                err = None
            if err:
                fail(j, err, end=max(end, j + 1))
                continue
            if walk(ch, end, ch.get("executable", False)):
                return True
        lits = [k for k, v in children.items() if v.get("type") == "literal"]
        if lits and not any(v.get("type") == "argument" for v in children.values()):
            m = difflib.get_close_matches(word, lits, 1, 0.6)
            fail(j, f"'{word}' não vale aqui. Opções: {', '.join(lits[:12])}" +
                 ("…" if len(lits) > 12 else "") + (f" — quis dizer {m[0]}?" if m else ""),
                 end=e)
        return False

    first_end = _end_word(s0, 0)
    cmd = s0[:first_end]
    if cmd not in tree["children"]:
        m = difflib.get_close_matches(cmd, list(tree["children"]), 1, 0.6)
        return [Err(lead, lead + first_end, f"Comando desconhecido: '{cmd}'" +
                    (f" — quis dizer {m[0]}?" if m else ""))]
    ok = step(tree["children"], 0)
    out = []
    if not ok and best[0]:
        e = best[0]
        out.append(Err(e.a + lead, e.b + lead, e.msg, "error" if e.sev == "weak" else e.sev))
    uniq = {}
    for w in warns:
        uniq[(w.a, w.msg)] = Err(w.a + lead, w.b + lead, w.msg, w.sev)
    return out + list(uniq.values())


def _expect(children):
    lits = [k for k, v in children.items() if v.get("type") == "literal"]
    args = [f"<{k}>" for k, v in children.items() if v.get("type") == "argument"]
    opts = (args + lits)[:6]
    return " ou ".join(opts) if opts else "mais coisa"


def logical_lines(text):
    """Junta linhas terminadas em \\ (continuação, 1.20.2+). → [(nº da linha, texto)]"""
    out, buf, start = [], None, 0
    for n, line in enumerate(text.split("\n")):
        line = line.rstrip("\r")
        if buf is not None:
            buf += line.lstrip()
        else:
            buf, start = line, n
        if buf.rstrip().endswith("\\") and not buf.lstrip().startswith("#"):
            buf = buf.rstrip()[:-1]
            continue
        out.append((start, buf))
        buf = None
    if buf is not None:
        out.append((start, buf))
    return out


def check_text(text, ctx):
    """[(linha, col_ini, col_fim, msg, sev)] de um arquivo .mcfunction inteiro."""
    res = []
    for n, line in logical_lines(text):
        try:
            errs = check_line(line, ctx)
        except Exception as e:                        # nunca derrubar o editor
            errs = [Err(0, 1, f"(verificador) {e}", "warning")]
        for e in errs:
            res.append((n, e.a, e.b, e.msg, e.sev))
    return res


def refs(text):
    """Referências a funções (function ns:x / schedule function ns:x)."""
    out = []
    for n, line in logical_lines(text):
        if line.lstrip().startswith("#"):
            continue
        say = re.search(r"(?:^\s*\$?|\srun\s+)(?:say|me|msg|tell|w|teammsg|tm)\s", line)
        line = line[:say.start()] if say else line        # dali em diante é conversa
        for m in re.finditer(r"(?:^|\s)function\s+(#?[a-z0-9_.\-]+:[a-z0-9_.\-/]+)", line):
            out.append((n, m.start(1), m.end(1), m.group(1)))
    return out


# ------------------------------------------------------------------ autocompletar
def suggest(prefix, ctx, limit=60):
    """Sugestões para o fim de 'prefix' (texto da linha até o cursor).
    → (início_da_palavra, [(texto, dica)], dica_de_uso)"""
    tree = ctx.vd.commands if ctx.vd else None
    s = prefix.lstrip()
    lead = len(prefix) - len(s)
    if not tree or s.startswith(("#", "$")):
        return len(prefix), [], ""
    word_start = s.rfind(" ") + 1
    partial = s[word_start:]
    found, seen = [], set()
    loose = Ctx(ctx.vd)              # sem checar se ids do pack existem

    def go(children, j):
        key = (id(children), j)
        if key in seen:
            return
        seen.add(key)
        if j == word_start:
            found.append(children)
            return
        if j > word_start:
            return
        e = _end_word(s, j)
        lit = children.get(s[j:e])
        if lit is not None and lit.get("type") == "literal" and s[e:e + 1] == " ":
            go(_children(tree, lit), e + 1)
        for ch in children.values():
            if ch.get("type") != "argument":
                continue
            end, err = consume(ch, s, j, loose)
            if (not err or isinstance(err, Err)) and s[end:end + 1] == " ":
                go(_children(tree, ch), end + 1)

    go(tree["children"], 0)
    out, usage, seen_t = [], [], set()
    bare = partial.lstrip("#")

    def add(t, hint):
        if t in seen_t:
            return
        tt = t.lstrip("#")
        if tt.startswith(bare) or (":" not in bare and tt.startswith("minecraft:" + bare)):
            seen_t.add(t)
            out.append((t, hint))

    for children in found:
        for name, ch in children.items():
            if ch.get("type") == "literal":
                add(name, "")
            else:
                p = ch.get("parser", "")
                reg = (ch.get("properties") or {}).get("registry")
                what = REG_LABEL.get(reg) or PT.get(p, p.split(":")[-1])
                usage.append(f"<{name}: {what}>")
                for t, h in _arg_suggestions(ch, partial, ctx):
                    add(t, h)
    out.sort(key=lambda x: (not x[0].lstrip("#").startswith(bare), x[1] != "do pack", x[0]))
    return lead + word_start, out[:limit], "  ".join(dict.fromkeys(usage))


def _arg_suggestions(node, partial, ctx):
    p = node.get("parser", "")
    props = node.get("properties") or {}
    if p in ("minecraft:entity", "minecraft:score_holder", "minecraft:game_profile"):
        hints = {"@a": "todos os jogadores", "@p": "jogador mais perto", "@s": "quem roda",
                 "@r": "jogador aleatório", "@e": "todas as entidades",
                 "@n": "entidade mais perto"}
        return [(k, v) for k, v in hints.items()]
    if p in ("minecraft:block_pos", "minecraft:vec3"):
        return [("~ ~ ~", "aqui"), ("^ ^ ^1", "1 bloco à frente")]
    if p in ("minecraft:vec2", "minecraft:column_pos", "minecraft:rotation"):
        return [("~ ~", "aqui")]
    if p == "brigadier:bool":
        return [("true", ""), ("false", "")]
    if p == "minecraft:time":
        return [("20t", "1 segundo"), ("1s", ""), ("1d", "1 dia do jogo")]
    if p in ENUMS:
        return [(x, "") for x in ENUMS[p]]
    reg = props.get("registry") or PARSER_REG.get(p)
    if not reg or not ctx.vd:
        return []
    out = []
    if ctx.resolve and hasattr(ctx.resolve, "all"):
        out += [(x, "do pack") for x in ctx.resolve.all(reg)]
    ids = sorted(ctx.ids(reg))
    out += [(x, "") for x in ids]
    if partial.startswith("#") and ctx.vd:
        folder = reg.split(":", 1)[-1]
        out = [("#minecraft:" + t, "tag") for t in ctx.vd.vanilla_ids("tags/" + folder)]
    return out
