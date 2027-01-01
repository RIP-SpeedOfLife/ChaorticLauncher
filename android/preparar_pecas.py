"""Junta o LWJGL, o som e o tradutor de gráficos que vão dentro do app, em app/pecas/<abi> e app/pecas/comum.
Uso: py -3 preparar_pecas.py <pasta com os arquivos baixados> <pasta do NDK> [arm64-v8a|armeabi-v7a|x86_64|x86]
Precisa de: jre/jre8-arm64.tar.xz, aar/*.aar, lwjgl*/*.jar e do javac (origens e licenças em PECAS.md)."""
import glob
import hashlib
import io
import lzma
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
JAVA8 = "9a59124d9791957d55c68be664ab76831f336cf2e1e1cd4414220c6fdbf0e06d"
CPU = {"arm64-v8a": ("arm64", "aarch64-linux-android"), "armeabi-v7a": ("arm", "arm-linux-androideabi"),
       "x86_64": ("x86_64", "x86_64-linux-android"), "x86": ("x86", "i686-linux-android")}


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


def licenses(src):
    """Os textos das licenças e os nossos consertos vão dentro do app, junto das peças."""
    to = os.path.join(HERE, "app", "pecas", "comum", "assets", "licencas")
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)
    files = [os.path.join(HERE, "PECAS.md"), os.path.join(HERE, "..", "LICENSE"), *glob.glob(os.path.join(HERE, "remendos", "*.patch")),
             os.path.join(src, "fontes", "sfpew", "COPYING"), os.path.join(src, "fontes", "sfpew", "COPYING.LESSER")]
    for a in ("lwjgl-3.3.3-natives-release", "openal-soft-release", "MobileGlues-release"):
        files += glob.glob(os.path.join(src, "out", a, "assets", "licenses", "*"))
    for f in files:
        shutil.copyfile(f, os.path.join(to, os.path.basename(f)))


def common(src):
    """O que é igual em todo aparelho."""
    data = open(os.path.join(src, "jre", "jre8-arm64.tar.xz"), "rb").read()
    if hashlib.sha256(data).hexdigest() != JAVA8:
        sys.exit("O Java baixado não confere")
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        rt = t.extractfile(next(m for m in t.getmembers() if m.name.endswith("lib/rt.jar"))).read()
    pecas = os.path.join(HERE, "app", "pecas", "comum", "assets", "pecas") + "/"
    os.makedirs(pecas, exist_ok=True)
    solid(pecas + "lwjgl.zip.xz", [
        (j, flat(open(os.path.join(src, "lwjgl", j), "rb").read()))
        for j in sorted(os.listdir(os.path.join(src, "lwjgl"))) if j.endswith(".jar")])
    solid(pecas + "lwjgl2.zip.xz", velho(src, rt))


def main(src, ndk, abi="arm64-v8a"):
    licenses(src)
    common(src)
    out = os.path.join(HERE, "app", "pecas", abi)
    os.makedirs(out + "/assets/pecas", exist_ok=True)
    os.makedirs(f"{out}/lib/{abi}", exist_ok=True)
    cpu, triple = CPU[abi]
    pecas = out + "/assets/pecas/"
    for old in os.listdir(pecas):
        os.remove(pecas + old)
    with zipfile.ZipFile(os.path.join(src, "aar", "lwjgl-3.4.1-natives-release.aar")) as a, \
            zipfile.ZipFile(os.path.join(src, "jna", "jna-5.19.1.aar")) as jna:     # 26.1 em diante
        solid(pecas + f"lwjgl34-{cpu}.zip.xz", [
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
