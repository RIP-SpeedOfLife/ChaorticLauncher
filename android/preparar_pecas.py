"""Junta o Java, o LWJGL, o som e o tradutor de gráficos que vão dentro do app, em app/pecas/<abi>.
Uso: py -3 preparar_pecas.py <pasta com os arquivos baixados> <pasta do NDK> [arm64-v8a|x86_64]
Precisa de: jre/jre8-<arm64|x86_64>.tar.xz, aar/*.aar e lwjgl/*.jar (origens e licenças em PECAS.md)."""
import glob
import hashlib
import io
import lzma
import os
import sys
import tarfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SHA = {"jre8-arm64.tar.xz": "9a59124d9791957d55c68be664ab76831f336cf2e1e1cd4414220c6fdbf0e06d",
       "jre8-x86_64.tar.xz": "b1fbcef4965c17925894febe8216d089c6dd47b37950b5f945a89616443c1d0e"}
SKIP = ("bin/", "man/", "lib/fonts/", "lib/images/", "lib/jfr", "lib/applet/", "lib/jexec", "lib/ext/nashorn.jar",
        "lib/management-agent.jar", "lib/ext/cldrdata.jar", "lib/psfont")


def put(z, name, data, how=zipfile.ZIP_DEFLATED):
    i = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
    i.compress_type = how
    z.writestr(i, data)


def flat(jar):
    """O mesmo .jar sem compactar por dentro, para o xz render mais."""
    with zipfile.ZipFile(io.BytesIO(jar)) as a, zipfile.ZipFile(new := io.BytesIO(), "w") as z:
        for n in a.namelist():
            if not n.endswith("/"):
                put(z, n, a.read(n), zipfile.ZIP_STORED)
    return new.getvalue()


def solid(path, files):
    """Zip sem compactar dentro de um xz: bem menor que um zip comum."""
    with zipfile.ZipFile(b := io.BytesIO(), "w") as z:
        for name, data in files:
            put(z, name, data, zipfile.ZIP_STORED)
    open(path, "wb").write(lzma.compress(b.getvalue(), preset=6))


def main(src, ndk, abi="arm64-v8a"):
    out = os.path.join(HERE, "app", "pecas", abi)
    os.makedirs(out + "/assets/pecas", exist_ok=True)
    os.makedirs(f"{out}/lib/{abi}", exist_ok=True)
    name = "jre8-arm64.tar.xz" if abi == "arm64-v8a" else "jre8-x86_64.tar.xz"
    data = open(os.path.join(src, "jre", name), "rb").read()
    if hashlib.sha256(data).hexdigest() != SHA[name]:
        sys.exit("O Java baixado não confere: " + name)
    pecas = out + "/assets/pecas/"
    for old in os.listdir(pecas):
        os.remove(pecas + old)
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        solid(pecas + "jre8.zip.xz", [
            (n, t.extractfile(m).read()) for m in sorted(t.getmembers(), key=lambda m: m.name)
            if m.isfile() and not (n := m.name.removeprefix("./")).startswith(SKIP)])
    solid(pecas + "lwjgl.zip.xz", [
        (j, flat(open(os.path.join(src, "lwjgl", j), "rb").read()))
        for j in sorted(os.listdir(os.path.join(src, "lwjgl"))) if j.endswith(".jar")])
    with zipfile.ZipFile(os.path.join(src, "aar", "lwjgl-3.4.1-natives-release.aar")) as a:     # 26.1 e 26.2
        solid(pecas + "lwjgl34.zip.xz", [
            ("lwjgl.jar", flat(open(os.path.join(src, "lwjgl34", "lwjgl.jar"), "rb").read()))] + [
            (so + ".so", a.read(f"assets/components/lwjgl-3.4.1-natives/{abi}/{so}.so"))
            for so in ("liblwjgl", "liblwjgl_opengl", "liblwjgl_stb", "liblwjgl_tinyfd", "libfreetype")])
    for aar, prefix, want in (
            ("MobileGlues-release", f"jni/{abi}/", None), ("SimpleFPEWrapper-release", f"jni/{abi}/", None),
            ("openal-soft-release", f"jni/{abi}/", None),
            ("lwjgl-3.3.3-natives-release", f"assets/components/lwjgl-3.3.3-natives/{abi}/",
             {"liblwjgl.so", "liblwjgl_opengl.so", "liblwjgl_stb.so", "liblwjgl_tinyfd.so", "libfreetype.so"})):
        with zipfile.ZipFile(os.path.join(src, "aar", aar + ".aar")) as z:
            for n in z.namelist():
                b = os.path.basename(n)
                if n.startswith(prefix) and b.endswith(".so") and (want is None or b in want):
                    open(f"{out}/lib/{abi}/{b}", "wb").write(z.read(n))
    # o Java 25 usa a biblioteca de C++ do NDK
    cpu = "aarch64" if abi == "arm64-v8a" else "x86_64"
    found = glob.glob(f"{ndk}/toolchains/llvm/prebuilt/*/sysroot/usr/lib/{cpu}-linux-android/libc++_shared.so")
    open(f"{out}/lib/{abi}/libc++_shared.so", "wb").write(open(found[0], "rb").read())
    for d, _, f in os.walk(out):
        for x in f:
            print(f"{os.path.getsize(os.path.join(d, x)) >> 10:7d} KB  {x}")


if __name__ == "__main__":
    main(*sys.argv[1:])
