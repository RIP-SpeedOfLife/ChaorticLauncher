"""Laboratório: lê o que o jogo fez e gastou em cada tick e aponta o que parece desperdício.

Entende as gravações do mod Chaortic Lab (chaortic-lab/*.lab.gz: tudo, na ordem) e os relatórios
que o Minecraft já faz sozinho (F3+L ou /perf: debug/profiling/*.zip, só os tempos)."""
import collections
import csv
import glob
import gzip
import io
import json
import os
import re
import zipfile

from . import instances, server, util

MOD_JAR = "chaortic-lab-1.0.0+26.3.jar"
MOD_MC = "26.3"
KINDS = {"update": "Update de bloco", "shape": "Update de forma", "set": "Bloco mudou",
         "schedule": "Tick agendado", "tick": "Tick de bloco", "fluid": "Tick de fluido",
         "event": "Evento de bloco (pistão...)", "blockentity": "Bloco com lógica (funil...)",
         "entity": "Entidade", "explosion": "Explosão"}


def records():
    """[{path, name, owner, kind, mtime}] de todas as instâncias e servidores, da mais nova."""
    roots = [(c["name"], instances.game_dir(c["name"])) for c in instances.list_instances()] + \
        [(c["name"], server.server_dir(c["name"])) for c in server.list_servers()]
    out, seen = [], set()
    for owner, root in roots:
        for kind, pat in (("lab", ("chaortic-lab", "*.lab.gz")),
                          ("perf", ("debug", "profiling", "*.zip")),
                          ("perf", ("debug", "profile-results-*.txt"))):
            for p in glob.glob(os.path.join(glob.escape(root), *pat)):
                k = os.path.normcase(os.path.realpath(p))
                if k not in seen:
                    seen.add(k)
                    out.append({"path": p, "name": os.path.basename(p), "owner": owner,
                                "kind": kind, "mtime": os.path.getmtime(p)})
    return sorted(out, key=lambda r: -r["mtime"])


class Record:
    """ticks: [{t, ns, tree: [nome, ns, vezes, [filhos]], n: {contador}, ev: [...], cut}]
    Eventos: [tipo, µs desde o começo do tick, dimensão, x, y, z, nome, duração ns, extra]."""

    def __init__(self, path):
        self.path, self.head, self.ticks, self.average = path, {}, [], None
        if path.endswith(".gz"):
            self._lab()
        else:
            self._vanilla()
        if not self.ticks and not self.average:
            raise ValueError("Essa gravação está vazia ou não é do Minecraft.")

    def _lab(self):
        with gzip.open(self.path, "rt", encoding="utf-8") as f:
            self.head = json.loads(f.readline())
            if not isinstance(self.head, dict) or self.head.get("lab") != 1:
                raise ValueError("Essa gravação é de outra versão do Laboratório.")
            for line in f:
                try:
                    self.ticks.append(json.loads(line))
                except ValueError:
                    break                                # cortada no fim: vale o que deu para ler

    def _vanilla(self):
        text, rows = "", []
        if zipfile.is_zipfile(self.path):
            with zipfile.ZipFile(self.path) as z:
                names = z.namelist()
                prof = next((n for n in names if n.endswith("server/profiling.txt")), None) or \
                    next((n for n in names if n.endswith("profiling.txt")), None)
                if prof:
                    text = z.read(prof).decode("utf-8", "replace")
                tick = next((n for n in names if n.endswith("server/metrics/ticking.csv")), None)
                if tick:
                    rows = list(csv.reader(io.StringIO(z.read(tick).decode("utf-8", "replace"))))
        else:
            with open(self.path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        self.average = parse_profile(text)
        if len(rows) > 1:
            col = next((i for i, h in enumerate(rows[0]) if "ticktime" in h.lower().replace(
                " ", "")), 1)
            for i, r in enumerate(rows[1:]):
                try:
                    ns = float(r[col])
                except (ValueError, IndexError):
                    continue
                self.ticks.append({"t": i, "ns": int(ns), "tree": None, "n": {}, "ev": [],
                                   "cut": 0})
        self.head = {"vanilla": True}

    # ------------------------------------------------------------ somas
    def pick(self, i=None):
        return self.ticks if i is None else [self.ticks[i]]

    def tree(self, i=None):
        """Árvore somada dos ticks escolhidos: {nome: [ns, vezes, {filhos}]}, por tick."""
        if self.average:
            return self.average
        ts = [t for t in self.pick(i) if t["tree"]]
        root = {}

        def add(into, node):
            name, ns, count, kids = node
            e = into.setdefault(name, [0, 0, {}])
            e[0] += ns
            e[1] += count
            for k in kids:
                add(e[2], k)
        for t in ts:
            add(root, t["tree"])
        n = max(1, len(ts))

        def avg(d):
            for e in d.values():
                e[0] /= n
                e[1] /= n
                avg(e[2])
        avg(root)
        return root

    def costs(self, i=None):
        """[(caminho, ns só dele, ns com os filhos, vezes)] por tick, do mais caro ao mais barato."""
        out = []

        def walk(d, path):
            for name, (ns, count, kids) in d.items():
                own = max(0, ns - sum(k[0] for k in kids.values()))
                out.append((path + [name], own, ns, count))
                walk(kids, path + [name])
        walk(self.tree(i), [])
        return sorted(out, key=lambda r: -r[1])

    def places(self, i=None):
        """Blocos e lugares com mais trabalho: [(dim, (x,y,z), nome, {tipo: vezes}, ns)]."""
        got = {}
        for t in self.pick(i):
            for e in t["ev"]:
                if e[0] == "entity":
                    continue
                k = (tuple(e[3:6]))
                g = got.setdefault(k, [e[2], collections.Counter(), collections.Counter(), 0])
                g[0] = g[0] or e[2]
                g[1][e[6]] += 1
                g[2][e[0]] += 1
                g[3] += e[7]
        out = [(g[0], pos, g[1].most_common(1)[0][0], g[2], g[3]) for pos, g in got.items()]
        return sorted(out, key=lambda r: (-r[4], -sum(r[3].values())))


def parse_profile(text):
    """Árvore do texto do Minecraft: '[02] |   |   chunkSource(1/1) - 5.12%/3.40%'. ns por tick."""
    m = re.search(r"Time span:\s*(\d+)\s*ms", text)
    n = re.search(r"Tick span:\s*(\d+)", text)
    total = int(m[1]) * 1e6 / max(1, int(n[1])) if m and n else 5e7
    root, stack = {}, []
    ticks = max(1, int(n[1])) if n else 1
    for line in text.splitlines():
        r = re.match(r"\[(\d+)\] (?:\|   )*(.+?)\((\d+)/[\d.]+\) - ([\d.]+)%/([\d.]+)%", line)
        if not r:
            continue
        depth = int(r[1])
        node = [float(r[5]) / 100 * total, int(r[3]) / ticks, {}]
        del stack[depth:]
        (stack[-1][2] if stack else root)[r[2]] = node
        stack.append(node)
    return root


def ms(ns):
    return f"{ns / 1e6:.2f} ms" if ns >= 1e5 else f"{ns / 1e3:.1f} µs"


def section_name(path):
    return " › ".join(p.replace("minecraft:", "") for p in path[-3:])


# ------------------------------------------------------------------ o que parece desperdício
def findings(rec):
    """[{level 3..1, title, text, pos, dim, tick}] — do mais grave ao mais leve."""
    out = []

    def add(level, title, text, pos=None, dim=None, tick=None):
        out.append({"level": level, "title": title, "text": text, "pos": pos, "dim": dim,
                    "tick": tick})
    ticks = rec.ticks
    slow = [i for i, t in enumerate(ticks) if t["ns"] > 50e6]
    if slow:
        worst = max(slow, key=lambda i: ticks[i]["ns"])
        add(3, "Ticks acima de 50 ms (lag)", f"{len(slow)} de {len(ticks)} ticks passaram do limite. "
            f"O pior levou {ms(ticks[worst]['ns'])}.", tick=worst)
    top = [c for c in rec.costs() if c[1] > 0]
    whole = sum(c[1] for c in top) or 1
    if top and top[0][1] / whole > .3 and top[0][1] > 5e5:
        add(2, "Um só cálculo domina o tick", f"{section_name(top[0][0])} fica com "
            f"{top[0][1] / whole * 100:.0f}% do tempo ({ms(top[0][1])} por tick, "
            f"{top[0][3]:.0f} vezes).")
    rep, waste, flips, fails, sched, dup_sched = {}, {}, {}, {}, 0, {}
    boom, boom_ns, boom_ray, boom_zero, boom_n = {}, 0, 0, 0, 0
    bes, ents, cut = collections.Counter(), collections.Counter(), 0
    for i, t in enumerate(ticks):
        cut += t.get("cut", 0)
        ups, state = collections.Counter(), {}
        plan = collections.Counter()
        for e in t["ev"]:
            kind, pos = e[0], tuple(e[3:6])
            if kind == "update":
                ups[pos, e[6], e[2]] += 1
            elif kind == "set":
                if e[8] == "(no change)":
                    w = waste.setdefault((pos, e[6], e[2]), [0, i])
                    w[0] += 1
                else:
                    a, _s, b = e[8].partition(" -> ")
                    if e[8].endswith(" ->"):
                        a, b = e[8][:-3], e[6]
                    first = state.setdefault(pos, a)
                    if b == first and a != b:
                        f = flips.setdefault((pos, e[6], e[2]), [0, i])
                        f[0] += 1
            elif kind == "event" and e[8].endswith("(failed)"):
                f = fails.setdefault((pos, e[6], e[2]), [0, i])
                f[0] += 1
            elif kind == "schedule":
                sched += 1
                plan[pos, e[6], e[2], e[8]] += 1
            elif kind == "explosion":
                m = re.match(r"blocks (\d+) rays_ns (\d+) entities_ns (\d+)", e[8])
                boom_n += 1
                boom_ns += e[7]
                if m:
                    boom_ray += int(m[2])
                    boom_zero += int(m[1]) == 0
                b = boom.setdefault((i, pos, e[2]), 0)
                boom[i, pos, e[2]] = b + 1
            elif kind == "blockentity":
                bes[e[6]] += e[7]
            elif kind == "entity":
                ents[e[6]] += e[7]
        for (pos, name, dim), n in ups.items():
            if n >= 8 and n > rep.get((pos, name, dim), (0, 0))[0]:
                rep[pos, name, dim] = (n, i)
        for (pos, name, dim, _x), n in plan.items():
            if n > 1:
                dup_sched[pos, name, dim] = (max(n, dup_sched.get((pos, name, dim), (0,))[0]), i)
    short = lambda s: s.replace("minecraft:", "")
    if rep:
        (pos, name, dim), (n, i) = max(rep.items(), key=lambda k: k[1][0])
        add(2, "O mesmo bloco avisado várias vezes no mesmo tick",
            f"{len(rep)} blocos receberam 8 ou mais updates num tick só. O campeão: {short(name)} "
            f"com {n}. Em geral só o último update muda alguma coisa.", pos, dim, i)
    if flips:
        (pos, name, dim), (n, i) = max(flips.items(), key=lambda k: k[1][0])
        add(2, "Blocos que mudam e voltam no mesmo tick", f"{len(flips)} blocos terminaram o tick "
            f"como começaram, depois de mudar no meio. Ex.: {short(name)}, {n} vezes.", pos, dim, i)
    if waste:
        (pos, name, dim), (n, i) = max(waste.items(), key=lambda k: k[1][0])
        add(1, "Trocas de bloco que não mudaram nada",
            f"{sum(w[0] for w in waste.values())} chamadas pediram o mesmo bloco que já estava lá. "
            f"Mais comum: {short(name)}, {n} vezes.", pos, dim, i)
    if boom_n:
        (i, pos, dim), n = max(boom.items(), key=lambda k: k[1])
        text = f"{boom_n} explosões gastaram {ms(boom_ns)}; {boom_ray / max(1, boom_ns) * 100:.0f}% " \
               "foi só calculando os raios que quebram blocos."
        add(2 if boom_n > 20 else 1, "Explosões", text, pos, dim, i)
        if n >= 5:
            add(3, "Explosões repetidas no mesmo ponto", f"{n} explosões no mesmo bloco, no mesmo "
                "tick: o jogo refez os mesmos 1352 raios para cada uma.", pos, dim, i)
        if boom_zero >= 5:
            add(2, "Explosões que não quebraram nada", f"{boom_zero} de {boom_n} explosões "
                "calcularam todos os raios e não quebraram nenhum bloco (ex.: dentro d'água).",
                pos, dim, i)
    if fails:
        (pos, name, dim), (n, i) = max(fails.items(), key=lambda k: k[1][0])
        add(1, "Eventos de bloco que falharam", f"{sum(f[0] for f in fails.values())} eventos não "
            f"fizeram nada (pistão travado, bloco que já saiu...). Ex.: {short(name)}, {n} vezes.",
            pos, dim, i)
    if dup_sched:
        (pos, name, dim), (n, i) = max(dup_sched.items(), key=lambda k: k[1][0])
        add(1, "Ticks agendados repetidos", f"{len(dup_sched)} blocos pediram o mesmo tick mais de uma "
            f"vez. Ex.: {short(name)}, {n} vezes. O jogo descarta os repetidos, mas gasta para "
            "conferir.", pos, dim, i)
    n = max(1, len(ticks))
    for box, title in ((bes, "Blocos com lógica que mais gastam"),
                       (ents, "Entidades que mais gastam")):
        if box and sum(box.values()) / n > 2e5:
            add(1, title, ",  ".join(f"{short(k)}: {ms(v / n)}" for k, v in box.most_common(4)) +
                " por tick")
    lazy = [c for cs in rec.head.get("chunks", {}).values() for c in cs if c[2] == 2]
    if lazy:
        add(1, "Chunks lazy na área", f"{len(lazy)} chunks só processam blocos: redstone anda, mas "
            "entidades (itens, TNT, mobs) ficam paradas. Veja quais na aba Chunks.")
    if cut:
        add(1, "Gravação cortada", f"{cut} eventos passaram do limite de 20000 por tick e só foram "
            "contados. Grave com um raio menor: /lab start 200 32")
    return sorted(out, key=lambda f: -f["level"])


def report(rec, tr=lambda s: s):
    """Texto para colar num relato de bug (ou mandar para um amigo)."""
    ts = [t["ns"] for t in rec.ticks]
    lines = [f"# {os.path.basename(rec.path)}",
             f"Minecraft {rec.head.get('mc', '?')} · {len(ts)} ticks"]
    if ts:
        s = sorted(ts)
        lines.append(f"mean {ms(sum(ts) / len(ts))} · p95 {ms(s[int(len(s) * .95)])} · "
                     f"max {ms(s[-1])}")
    lines += ["", "## " + tr("Suspeitas")]
    for f in findings(rec):
        at = f" @ {f['dim']} {' '.join(map(str, f['pos']))}" if f["pos"] else ""
        tick = f" [tick {rec.ticks[f['tick']]['t']}]" if f["tick"] is not None else ""
        lines.append(f"- **{tr(f['title'])}**: {tr(f['text'])}{at}{tick}")
    lines += ["", "## " + tr("O que gastou"), "", "| section | self | total | calls |",
              "|---|---|---|---|"]
    lines += [f"| {section_name(p)} | {ms(own)} | {ms(tot)} | {c:.1f} |"
              for p, own, tot, c in rec.costs()[:20]]
    return "\n".join(lines)


def mod_file():
    p = util.resource("assets", MOD_JAR)
    return p if os.path.isfile(p) else None
