"""Lista os textos do launcher que ainda não têm tradução em core/lang/*.txt.
Uso: py -3 tools/i18n_extrair.py [--todos] [--saida arquivo.txt]
Gera blocos prontos (pt / en / es vazios) para completar e colar num core/lang/*.txt."""
import ast
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_FILES = {"core/i18n.py"}
CORE_UI = {"core/dphelp.py", "core/dplint.py", "core/mcfunction.py", "core/datapack.py",
           "core/extras.py", "core/horizon.py", "core/instalacao.py", "core/auth.py",
           "core/linuxopt.py", "core/winopt.py", "core/modrinth.py", "core/mojang.py",
           "core/network.py", "core/server.py", "core/nbt.py", "core/launch.py",
           "core/modmanager.py", "core/instances.py", "core/util.py", "core/fabric.py",
           "core/skins.py", "core/paperconf.py", "core/world.py", "core/worldmap.py",
           "core/lab.py", "core/modproj.py", "core/mrpack.py",
           "core/boost.py", "core/msa.py", "core/limpeza.py", "core/world3d.py"}


def files():
    out = ["main.py"] + [f"ui/{f}" for f in sorted(os.listdir(os.path.join(ROOT, "ui")))
                         if f.endswith(".py")]
    out += sorted(CORE_UI)
    return [f for f in out if f not in SKIP_FILES and os.path.isfile(os.path.join(ROOT, f))]


def esc(s):
    return s.replace("\n", "\\n").replace("\t", "\\t")


def looks_text(s):
    s2 = re.sub(r"\{\d+\}", "", s)
    if not re.search(r"[A-Za-zÀ-ú]{2,}", s2):
        return False
    t = s2.strip()
    if re.match(r"^(https?://|#[0-9a-fA-F]{3,8}$|<[\w-]+>$|%[\w-])", t):
        return False
    if re.match(r"^[\w.:/\\*<>-]+$", t) and (re.search(r"[._/:\\<>*]", t.rstrip(":"))
                                             or not t[:1].isupper()):
        return False                     # caminho, id ou palavra técnica em minúsculas
    return " " in s2.strip() or bool(re.search(r"[À-ú]", s2)) or s2[:1].isupper()


def strings_of(path):
    tree = ast.parse(open(os.path.join(ROOT, path), encoding="utf-8").read())
    doc, inner = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) \
                and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(n.body[0].value, ast.Constant):
            doc.add(id(n.body[0].value))
        if isinstance(n, ast.JoinedStr):
            for v in n.values:
                inner.add(id(v))
                if isinstance(v, ast.FormattedValue) and v.format_spec:
                    for w in ast.walk(v.format_spec):
                        inner.add(id(w))
        if isinstance(n, ast.Call) and getattr(n.func, "attr", "") in (
                "get", "startswith", "endswith", "split", "replace", "join", "strip"):
            for a in n.args:
                inner.add(id(a))
    out = []
    for n in ast.walk(tree):
        if id(n) in doc or id(n) in inner:
            continue
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            s = n.value
        elif isinstance(n, ast.JoinedStr):
            parts, i = [], 0
            for v in n.values:
                if isinstance(v, ast.Constant):
                    parts.append(v.value.replace("{", "{{").replace("}", "}}")
                                 if False else v.value)
                else:
                    parts.append("{%d}" % i)
                    i += 1
            s = "".join(parts)
            if i == 0:
                continue
        else:
            continue
        if looks_text(s) and len(s) < 1500:
            out.append((s, n.lineno))
    return out


def known():
    d = os.path.join(ROOT, "core", "lang")
    blocks = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith(".txt"):
            blocks += open(os.path.join(d, f), encoding="utf-8").read().replace(
                "\r\n", "\n").split("\n\n")
    out = set()
    for b in blocks:
        lines = [x for x in b.split("\n") if x and not x.startswith("#")]
        if lines:
            out.add(lines[0].strip(" "))
    return out


def main():
    have = set() if "--todos" in sys.argv else known()
    seen, out = set(), []
    for f in files():
        for s, ln in strings_of(f):
            k = esc(s)
            if k.strip(" ") in have or k in seen:
                continue
            seen.add(k)
            out.append(f"# {f}:{ln}\n{k}\n\n")
    text = "\n".join(out)
    if "--saida" in sys.argv:
        open(sys.argv[sys.argv.index("--saida") + 1], "w", encoding="utf-8").write(text)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    print(f"{len(out)} textos sem tradução", file=sys.stderr)


if __name__ == "__main__":
    main()
