# Peças de outros projetos dentro do app

O código do Chaortic é GPLv3 (arquivo LICENSE). Estas peças entram como arquivos separados, cada uma com a licença dela.
Só o MobileGlues e o SimpleFPEWrapper têm consertos nossos, que estão em `remendos/` (com a mesma licença deles) e são
compilados por `compilar_pecas.py`.
Os binários não ficam no repositório: `preparar_pecas.py` monta tudo a partir dos downloads.

| Peça | Para quê | Licença | Código |
|---|---|---|---|
| OpenJDK 8, 21 e 25 (baixados) para Android | Rodar o jogo | GPL-2.0 com Classpath Exception | https://github.com/AngelAuraMC/angelauramc-openjdk-build |
| LWJGL 3.3.3 e 3.4.1 (núcleo `lwjgl.jar` e .so do Amethyst, outros jars do Maven ou do próprio jogo) | Ligar o jogo ao aparelho | BSD-3-Clause | https://github.com/LWJGL/lwjgl3 e https://github.com/AngelAuraMC/lwjgl3 |
| MobileGlues | OpenGL em cima do OpenGL ES | LGPL-2.1 | https://github.com/MobileGL-Dev/MobileGlues (commit e341beb + `remendos/mobileglues.patch`) |
| SimpleFPEWrapper | Comandos antigos do OpenGL | LGPL-3.0 | https://github.com/MobileGL-Dev/SimpleFPEWrapper (commit 961f004 + `remendos/sfpew.patch`) |
| LWJGLX (`lwjglx.jar` e `merged.jar`, do Amethyst) | A LWJGL 2 dos jogos até a 1.12.2 em cima da 3 | Base da LWJGL: BSD-3-Clause; a LWJGLX não declara uma licença própria | https://github.com/PojavLauncherTeam/lwjglx |
| FreeType | Letras do jogo novo | FTL | https://freetype.org |
| libc++ (NDK) | O Java 25 precisa | Apache-2.0 com exceção LLVM | https://libcxx.llvm.org |
| SPIRV-Cross | Converter os efeitos de vídeo da 26.3+ | Apache-2.0 | https://github.com/KhronosGroup/SPIRV-Cross |
| shaderc (do pacote da LWJGL) | Montar os efeitos de vídeo da 26.x | Apache-2.0 | https://github.com/google/shaderc |
| JNA 5.19.1 | O jogo e mods lerem dados do sistema | Apache-2.0 (ou LGPL-2.1) | https://github.com/java-native-access/jna |
| XZ for Java | Abrir o pacote do Java | 0BSD | https://github.com/tukaani-project/xz-java |
| OpenAL Soft | Som | LGPL-2.0 ou mais nova | https://github.com/kcat/openal-soft |

O `lwjgl.jar` vem de `app_pojavlauncher/src/main/assets/components/lwjgl3/<versão>` e os `.aar` de `app_pojavlauncher/libs` do Amethyst (commit b0c24f8b7646aeda6dba23bdbb1c71d778ef904f):
https://github.com/AngelAuraMC/Amethyst-Android

A janela, o toque e a ligação com o Java (`app/src/main/jni`) foram escritos para o Chaortic.

Fabric, Quilt, Forge e NeoForge não vêm no app: ele baixa do site oficial de cada um quando a pessoa pede, e o
Forge/NeoForge é instalado pelo próprio instalador deles.

Os textos das licenças e os consertos de `remendos/` vão dentro do app, em `assets/licencas` (o .apk abre como um .zip),
e num .zip ao lado de cada versão publicada.
