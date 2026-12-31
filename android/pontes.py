"""Gera app/src/main/jni/pontes.c: as pontes que a LWJGL 3.4.3 (Minecraft 26.3+) usa e a biblioteca 3.4.1 não tem.
Uso: py -3 pontes.py <lwjgl-3.4.3.jar> <liblwjgl.so da 3.4.1> <llvm-nm>"""
import os
import re
import struct
import subprocess
import sys
import zipfile

C = {"Z": "jboolean", "B": "jbyte", "S": "jshort", "I": "jint", "J": "jlong", "F": "jfloat", "D": "jdouble"}
ARRAY = {"[" + k: v for k, v in {"S": "Short", "I": "Int", "J": "Long", "F": "Float", "D": "Double"}.items()}
# letra do nome -> tipo em C (P = ponteiro, N = long do C, J = 64 bits)
LETTER = {"P": "uintptr_t", "N": "long", "J": "int64_t", "C": "jshort", "S": "jshort", "U": "jbyte", "B": "jbyte"}


def natives(b):
    n, p, k = struct.unpack(">H", b[8:10])[0], 10, 1
    cp = [None] * n
    while k < n:
        t = b[p]
        if t == 1:
            size = struct.unpack(">H", b[p + 1:p + 3])[0]
            cp[k] = b[p + 3:p + 3 + size].decode("utf8", "replace")
            p += 3 + size
        else:
            p += 3 if t in (7, 8, 16, 19, 20) else 4 if t == 15 else 9 if t in (5, 6) else 5
            k += t in (5, 6)
        k += 1

    def attrs(p):
        n = struct.unpack(">H", b[p:p + 2])[0]
        p += 2
        for _ in range(n):
            p += 6 + struct.unpack(">I", b[p + 2:p + 6])[0]
        return p
    p += 6
    p += 2 + 2 * struct.unpack(">H", b[p:p + 2])[0]
    for kind in range(2):
        n = struct.unpack(">H", b[p:p + 2])[0]
        p += 2
        for _ in range(n):
            a, x, y = struct.unpack(">HHH", b[p:p + 6])
            p = attrs(p + 6)
            if kind and a & 0x100:
                yield cp[x], cp[y]


def main(jar, so, nm):
    have = {x.split()[-1].split("@")[0] for x in subprocess.run([nm, "-D", "--defined-only", so], capture_output=True, text=True,
                                                  check=True).stdout.splitlines()}
    out = ["// Gerado por pontes.py. O que a LWJGL 3.4.3 usa e a biblioteca 3.4.1 não tem.", "#include <jni.h>",
           "#include <stdint.h>", "#include <unistd.h>", "", "#define JNI(r, n) JNIEXPORT r JNICALL Java_org_lwjgl_system_##n", ""]
    with zipfile.ZipFile(jar) as z:
        for name, sig in natives(z.read("org/lwjgl/system/JNI.class")):
            args, ret = re.fullmatch(r"\((.*)\)(.)", sig).groups()
            full = f"JNI_{name}__" + args.replace("[", "_3")
            if "Java_org_lwjgl_system_" + full in have or "Java_org_lwjgl_system_JNI_" + name in have:
                continue
            kinds = re.findall(r"\[?.", args)[:-1]              # o último é o endereço da função
            letters = list(re.sub(r"^(invoke|call)", "", name))
            result = letters.pop()
            types, use, before, after = [], [], [], []
            for i, k in enumerate(kinds):
                if k in ARRAY:
                    assert letters.pop(0) == "P", name
                    types.append(C[k[1]] + " *")
                    use.append(f"p{i}")
                    before.append(f"    {C[k[1]]} *p{i} = a{i} ? (*e)->Get{ARRAY[k]}ArrayElements(e, a{i}, NULL) : NULL;")
                    after.append(f"    if (a{i}) (*e)->Release{ARRAY[k]}ArrayElements(e, a{i}, p{i}, 0);")
                elif k in "JSB":
                    t = LETTER[letters.pop(0)]
                    types.append(t)
                    use.append(f"({t}) a{i}")
                else:
                    types.append(C[k])
                    use.append(f"a{i}")
            assert not letters, (name, sig)
            params = ", ".join(["JNIEnv *e", "jclass c"] + [
                (f"j{ARRAY[k].lower()}Array" if k in ARRAY else C[k]) + f" a{i}" for i, k in enumerate(kinds)] + ["jlong f"])
            rt = {"V": "void", "I": "jint", "Z": "jboolean", "F": "jfloat", "D": "jdouble"}.get(result) or LETTER[result]
            jr = "void" if ret == "V" else C[ret]
            call = f"(({rt} (*)({', '.join(types) or 'void'})) (uintptr_t) f)({', '.join(use)})"
            out.append(f"JNI({jr}, {full})({params}) {{")
            out += before
            out.append(f"    {call};" if ret == "V" else f"    {jr} r = ({jr}) {call};")
            out += after
            if ret != "V":
                out.append("    return r;")
            out.append("}")
    out += ["", "JNI(jint, MemoryUtil_ngetPageSize)(JNIEnv *e, jclass c) { return (jint) sysconf(_SC_PAGESIZE); }",
            "JNI(jint, MemoryUtil_ngetCacheLineSize)(JNIEnv *e, jclass c) { return 64; }",
            "JNI(void, Upcalls_shutdown)(JNIEnv *e, jclass c) { }", ""]
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app", "src", "main", "jni", "pontes.c")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(out))
    print(sum(x.startswith("JNI(") for x in out), "pontes")


if __name__ == "__main__":
    main(*sys.argv[1:])
