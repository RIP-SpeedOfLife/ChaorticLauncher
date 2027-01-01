"""Junta o Java, o LWJGL, o som e o tradutor de gráficos que vão dentro do app, em app/pecas/<abi>.
Uso: py -3 preparar_pecas.py <pasta com os arquivos baixados> <pasta do NDK> [arm64-v8a|armeabi-v7a|x86_64|x86] [rapido]
("rapido" aproveita o Java já preparado.)
Precisa de: jre/jre8-<cpu>.tar.xz, aar/*.aar, lwjgl*/*.jar e do javac (origens e licenças em PECAS.md)."""
import glob
import hashlib
import io
import lzma
import os
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SHA = {"jre8-arm64.tar.xz": "9a59124d9791957d55c68be664ab76831f336cf2e1e1cd4414220c6fdbf0e06d",
       "jre8-x86_64.tar.xz": "b1fbcef4965c17925894febe8216d089c6dd47b37950b5f945a89616443c1d0e"}
SHA["jre8-arm.tar.xz"] = "9dbee3b09af5f170e2ed9dd596bc81d0e573c88f8bf760c59c8fadbb9073d1e7"
SHA["jre8-x86.tar.xz"] = "b96ce49fab52b28688dccc1a7d85dfc6d0f4048636aac826e1967524b28f75af"
CPU = {"arm64-v8a": ("arm64", "aarch64-linux-android"), "armeabi-v7a": ("arm", "arm-linux-androideabi"),
       "x86_64": ("x86_64", "x86_64-linux-android"), "x86": ("x86", "i686-linux-android")}
SKIP = ("bin/", "man/", "lib/fonts/", "lib/images/", "lib/jfr", "lib/applet/", "lib/jexec",
        "lib/management-agent.jar", "lib/ext/cldrdata.jar", "lib/psfont",
        "lib/ext/sunpkcs11.jar", "lib/ext/jaccess.jar", "lib/jvm.hprof.txt")
SKIP_SO = ("libjdwp.so", "libhprof.so", "libj2gss.so", "libj2pkcs11.so")         # depurador e cartões de acesso
CUT = ("com/sun/corba/", "org/omg/", "sun/corba/", "javax/rmi/CORBA/", "com/sun/xml/internal/ws/",
       "com/sun/xml/internal/messaging/", "com/sun/tools/",
       "com/sun/java/swing/plaf/gtk/", "com/sun/java/swing/plaf/windows/", "com/sun/java/swing/plaf/motif/",
       "javax/swing/plaf/nimbus/", "sun/applet/", "com/sun/rowset/")


def put(z, name, data, how=zipfile.ZIP_DEFLATED):
    i = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
    i.compress_type = how
    z.writestr(i, data)


def part(jar, starts):
    """Só uma parte de um .jar."""
    out = io.BytesIO()
    with zipfile.ZipFile(jar) as z, zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as to:
        for n in z.namelist():
            if n.startswith(starts) and not n.endswith("/"):
                to.writestr(zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0)), z.read(n))
    return out.getvalue()


def flat(jar, skip="*"):
    """O mesmo .jar sem compactar por dentro, para o xz render mais."""
    with zipfile.ZipFile(io.BytesIO(jar)) as a, zipfile.ZipFile(new := io.BytesIO(), "w") as z:
        for n in a.namelist():
            if not n.endswith(("/", ".SF", ".RSA", ".DSA", "INDEX.LIST")) and not n.startswith(skip):      # índice e selos do jar original
                put(z, n, a.read(n), zipfile.ZIP_STORED)
    return new.getvalue()


def java(data, name):
    """Os .jar do Java sem compactar por dentro e sem o que só serve a servidores e janelas de Linux."""
    if not name.endswith(".jar"):
        return data
    with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(new := io.BytesIO(), "w") as z:
        for n in a.namelist():
            if not n.endswith("/") and not n.startswith(CUT):
                put(z, n, a.read(n), zipfile.ZIP_STORED)
    return new.getvalue()


def solid(path, files):
    """Zip sem compactar dentro de um xz: bem menor que um zip comum."""
    with zipfile.ZipFile(b := io.BytesIO(), "w") as z:
        for name, data in files:
            put(z, name, data, zipfile.ZIP_STORED)
    open(path, "wb").write(lzma.compress(b.getvalue(), filters=[
        {"id": lzma.FILTER_LZMA2, "preset": 9 | lzma.PRESET_EXTREME, "dict_size": 32 << 20}]))  # o app usa essa memória ao abrir


def velho(src, rt):
    """O que abre a 1.12.2 para baixo: a LWJGL 2 em cima da 3 e as classes da pasta velho."""
    lib = os.path.join(src, "lwjgl2")
    with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(new := io.BytesIO(), "w") as z:
        open(t + "/rt.jar", "wb").write(rt)
        code = glob.glob(os.path.join(HERE, "velho", "**", "*.java"), recursive=True)
        subprocess.run(["javac", "-nowarn", "-source", "8", "-target", "8", "-encoding", "UTF-8", "-d", t + "/o",
                        "-bootclasspath", t + "/rt.jar", "-cp",
                        os.pathsep.join([lib + "/lwjglx.jar", lib + "/merged.jar", os.path.join(src, "lwjgl", "lwjgl.jar")]), *code],
                       check=True, stderr=subprocess.DEVNULL)
        with zipfile.ZipFile(boot := io.BytesIO(), "w") as b:       # java.* só entra pelo caminho do próprio Java
            for c in sorted(glob.glob(t + "/o/**/*.class", recursive=True)):
                n = os.path.relpath(c, t + "/o").replace(os.sep, "/")
                put(b if n.startswith("java/") else z, n, open(c, "rb").read(), zipfile.ZIP_STORED)
    # a tabela de funções tem de ser a da mesma versão das bibliotecas nativas (3.3.3): na merged.jar
    # faltam duas, e daí em diante cada comando de extensão chamava outro
    table = "org/lwjgl/opengl/GLCapabilities.class"
    with zipfile.ZipFile(lib + "/merged.jar") as a, zipfile.ZipFile(gl := io.BytesIO(), "w") as z, \
            zipfile.ZipFile(os.path.join(src, "lwjgl", "lwjgl-opengl-3.3.3.jar")) as same:
        for n in a.namelist():                  # só o OpenGL: a janela é a original da LWJGL
            if n.startswith("org/lwjgl/opengl/") and n.endswith(".class"):
                put(z, n, (same if n == table else a).read(n), zipfile.ZIP_STORED)
    return [("boot/applet.jar", boot.getvalue()), ("0-chaos.jar", new.getvalue()), ("2-opengl.jar", gl.getvalue())] + [
        (to, flat(open(os.path.join(lib, f), "rb").read(), "META-INF/versions/"))      # o Forge antigo tenta ler e reclama
        for to, f in (("1-lwjglx.jar", "lwjglx.jar"), ("lwjgl-openal.jar", "openal.jar"))]


def main(src, ndk, abi="arm64-v8a", fast=""):
    out = os.path.join(HERE, "app", "pecas", abi)
    os.makedirs(out + "/assets/pecas", exist_ok=True)
    os.makedirs(f"{out}/lib/{abi}", exist_ok=True)
    cpu, triple = CPU[abi]
    name = f"jre8-{cpu}.tar.xz"
    data = open(os.path.join(src, "jre", name), "rb").read()
    if hashlib.sha256(data).hexdigest() != SHA[name]:
        sys.exit("O Java baixado não confere: " + name)
    pecas = out + "/assets/pecas/"
    for old in os.listdir(pecas):
        if not (fast and old == "jre8.zip.xz"):
            os.remove(pecas + old)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        rt = t.extractfile(next(m for m in t.getmembers() if m.name.endswith("lib/rt.jar"))).read()
        if not os.path.exists(pecas + "jre8.zip.xz"):
            solid(pecas + "jre8.zip.xz", [
                (n, java(t.extractfile(m).read(), n)) for m in sorted(t.getmembers(), key=lambda m: m.name)
                if m.isfile() and not (n := m.name.removeprefix("./")).startswith(SKIP) and not n.endswith(SKIP_SO)])
    solid(pecas + "lwjgl.zip.xz", [
        (j, flat(open(os.path.join(src, "lwjgl", j), "rb").read()))
        for j in sorted(os.listdir(os.path.join(src, "lwjgl"))) if j.endswith(".jar")])
    solid(pecas + "lwjgl2.zip.xz", velho(src, rt))
    with zipfile.ZipFile(os.path.join(src, "aar", "lwjgl-3.4.1-natives-release.aar")) as a, \
            zipfile.ZipFile(os.path.join(src, "jna", "jna-5.19.1.aar")) as jna:     # 26.1 em diante
        solid(pecas + "lwjgl34.zip.xz", [
            ("lwjgl.jar", flat(open(os.path.join(src, "lwjgl34", "lwjgl.jar"), "rb").read())),
            ("lwjgl-opengl.jar", part(os.path.join(src, "novo", "3.4.1-lwjgl-3.4.1-merged-modules.jar"),
                                      ("org/lwjgl/opengl/", "android/util/")))] + [
            (so + ".so", a.read(f"assets/components/lwjgl-3.4.1-natives/{abi}/{so}.so"))
            for so in ("liblwjgl", "liblwjgl_opengl", "liblwjgl_stb", "liblwjgl_tinyfd", "libfreetype")] + [
            ("libspirv-cross.so", open(os.path.join(src, "feitas", abi, "libspirv-cross.so"), "rb").read())])
        open(f"{out}/lib/{abi}/libjnidispatch.so", "wb").write(jna.read(f"jni/{abi}/libjnidispatch.so"))
        # a base da 3.4.1 com outro nome, para a libchaoslwjgl (pontes.c) completar o que a 3.4.3 pede
        core = a.read(f"assets/components/lwjgl-3.4.1-natives/{abi}/liblwjgl.so")
        open(f"{out}/lib/{abi}/liblwjgm.so", "wb").write(core)
        open(f"{out}/lib/{abi}/libshaderc_shared.so", "wb").write(        # o nome que ela mesma se dá; quem liga nela é a libchaosspv (spv.c)
            a.read(f"assets/components/lwjgl-3.4.1-natives/{abi}/libshaderc.so"))
    for aar, prefix, want in (
            ("openal-soft-release", f"jni/{abi}/", None),
            ("lwjgl-3.3.3-natives-release", f"assets/components/lwjgl-3.3.3-natives/{abi}/",
             {"liblwjgl.so", "liblwjgl_opengl.so", "liblwjgl_stb.so", "liblwjgl_tinyfd.so", "libfreetype.so"})):
        with zipfile.ZipFile(os.path.join(src, "aar", aar + ".aar")) as z:
            for n in z.namelist():
                b = os.path.basename(n)
                if n.startswith(prefix) and b.endswith(".so") and (want is None or b in want):
                    open(f"{out}/lib/{abi}/{b}", "wb").write(z.read(n))
    for b in ("libmobileglues.so", "libSimpleFPEWrapper.so"):           # compilar_pecas.py
        open(f"{out}/lib/{abi}/{b}", "wb").write(open(os.path.join(src, "feitas", abi, b), "rb").read())
    # o Java 25 usa a biblioteca de C++ do NDK
    found = glob.glob(f"{ndk}/toolchains/llvm/prebuilt/*/sysroot/usr/lib/{triple}/libc++_shared.so")
    open(f"{out}/lib/{abi}/libc++_shared.so", "wb").write(open(found[0], "rb").read())
    for d, _, f in os.walk(out):
        for x in f:
            print(f"{os.path.getsize(os.path.join(d, x)) >> 10:7d} KB  {x}")


if __name__ == "__main__":
    main(*sys.argv[1:])
