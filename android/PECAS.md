# Peças de outros projetos dentro do app

O código do Chaortic é MIT. Estas peças entram sem mudança, como arquivos separados, cada uma com a licença dela.
Os binários não ficam no repositório: `preparar_pecas.py` monta tudo a partir dos downloads.

| Peça | Para quê | Licença | Código |
|---|---|---|---|
| OpenJDK 8 para Android | Rodar o jogo | GPL-2.0 com Classpath Exception | https://github.com/AngelAuraMC/angelauramc-openjdk-build |
| LWJGL 3.3.3 (núcleo `lwjgl.jar` e .so do Amethyst, outros jars do Maven) | Ligar o jogo ao aparelho | BSD-3-Clause | https://github.com/LWJGL/lwjgl3 e https://github.com/AngelAuraMC/lwjgl3 |
| MobileGlues | OpenGL em cima do OpenGL ES | LGPL-2.1 | https://github.com/MobileGL-Dev/MobileGlues |
| SimpleFPEWrapper | Comandos antigos do OpenGL | LGPL-3.0 | https://github.com/MobileGL-Dev/SimpleFPEWrapper |
| XZ for Java | Abrir o pacote do Java | 0BSD | https://github.com/tukaani-project/xz-java |
| OpenAL Soft | Som | LGPL-2.0 ou mais nova | https://github.com/kcat/openal-soft |

O `lwjgl.jar` vem de `app_pojavlauncher/src/main/assets/components/lwjgl3/3.3.3` e os `.aar` de `app_pojavlauncher/libs` do Amethyst (commit b0c24f8b7646aeda6dba23bdbb1c71d778ef904f):
https://github.com/AngelAuraMC/Amethyst-Android

A janela, o toque e a ligação com o Java (`app/src/main/jni`) foram escritos para o Chaortic.

**Antes de publicar para o público:** levar os textos completos das licenças para dentro do app.
