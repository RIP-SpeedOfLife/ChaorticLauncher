"""Compila do código aberto as peças que não achamos prontas, em <pasta das peças>/feitas/<abi>.
Uso: py -3 compilar_pecas.py <peça> <pasta do código> <pasta das peças> <pasta do NDK> [abi...]
Peças: spvc (SPIRV-Cross), mobileglues (MobileGlues-cpp) e sfpew (SimpleFPEWrapper).
As duas últimas precisam do CMake do SDK do Android (sdkmanager "cmake;3.31.6") e dos consertos da pasta
remendos: git -C <código> apply mobileglues.patch (sobre o commit e341beb) ou sfpew.patch (sobre o 961f004).
No MobileGlues, também flat_hash_map.patch dentro de MobileGlues-cpp/include/ska (conserta os 32 bits)."""
import concurrent.futures
import functools
import glob
import os
import subprocess
import sys

TRIPLE = {"arm64-v8a": "aarch64-linux-android24", "armeabi-v7a": "armv7a-linux-androideabi24",
          "x86_64": "x86_64-linux-android24", "x86": "i686-linux-android24"}


def spvc(src, out, ndk, abi):
    """SPIRV-Cross (Apache-2.0): a 26.3+ converte os shaders com ele."""
    clang = glob.glob(f"{ndk}/toolchains/llvm/prebuilt/*/bin/clang++*")[0]
    files = [f"{src}/spirv_{n}.cpp" for n in ("cross", "parser", "cross_parsed_ir", "cfg", "glsl", "cross_c")]
    os.makedirs(f"{out}/{abi}", exist_ok=True)
    subprocess.run([clang, f"--target={TRIPLE[abi]}", "-std=c++17", "-O2", "-fPIC", "-shared", "-fvisibility=hidden",
                    "-ffunction-sections", "-Wl,--gc-sections", "-Wl,-s", "-Wl,-z,max-page-size=16384", "-static-libstdc++",
                    "-DSPVC_EXPORT_SYMBOLS", "-DSPIRV_CROSS_C_API_GLSL=1", *files, "-Wl,-soname,libspirv-cross.so",
                    "-o", f"{out}/{abi}/libspirv-cross.so"], check=True)


def cmake(lib, target, src, out, ndk, abi):
    """MobileGlues (LGPL-2.1) e SimpleFPEWrapper (LGPL-3.0), sem mudar nada no código deles."""
    tools = sorted(glob.glob(f"{os.path.dirname(os.path.dirname(ndk))}/cmake/*/bin"))[-1]
    exe = ".exe" if os.name == "nt" else ""
    work = f"{out}/obra/{target}-{abi}"
    subprocess.run([f"{tools}/cmake{exe}", "-S", src, "-B", work, "-G", "Ninja", f"-DCMAKE_MAKE_PROGRAM={tools}/ninja{exe}",
                    f"-DCMAKE_TOOLCHAIN_FILE={ndk}/build/cmake/android.toolchain.cmake", f"-DANDROID_ABI={abi}",
                    "-DANDROID_PLATFORM=android-24", "-DANDROID_STL=c++_static", "-DCMAKE_BUILD_TYPE=Release",
                    "-DCMAKE_SHARED_LINKER_FLAGS=-Wl,-z,max-page-size=16384"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([f"{tools}/ninja{exe}", "-C", work, "-j", str(max(1, (os.cpu_count() or 2) // 3)), target], check=True,
                   stdout=subprocess.DEVNULL)
    made = max(glob.glob(f"{work}/**/{lib}", recursive=True), key=os.path.getmtime)
    os.makedirs(f"{out}/{abi}", exist_ok=True)
    strip = glob.glob(f"{ndk}/toolchains/llvm/prebuilt/*/bin/llvm-strip*")[0]
    subprocess.run([strip, "--strip-unneeded", "-o", f"{out}/{abi}/{lib}", made], check=True)


KINDS = {"spvc": spvc, "mobileglues": functools.partial(cmake, "libmobileglues.so", "mobileglues"),
         "sfpew": functools.partial(cmake, "libSimpleFPEWrapper.so", "SimpleFPEWrapper")}

if __name__ == "__main__":
    what, src, pieces, ndk, *abis = sys.argv[1:]
    ndk = ndk.replace("\\", "/")
    with concurrent.futures.ThreadPoolExecutor(2 if what == "spvc" else 1) as pool:
        list(pool.map(lambda a: KINDS[what](src, pieces + "/feitas", ndk, a), abis or TRIPLE))
