# Chaortic no Android (teste)

App nativo, sem bibliotecas extras (Android 7 ou mais novo). Lista, baixa, confere e apaga versões do Minecraft Java,
mostra o que o aparelho deve aguentar e abre o jogo com controles de toque, com ou sem Fabric, Quilt, Forge e NeoForge.
Um app só serve para 64 e 32 bits: o Android instala a parte certa. O Java (8, 21 ou 25) é baixado na primeira vez
que uma versão precisar, com a soma conferida.

As peças de outros projetos e as licenças estão em `PECAS.md`; `preparar_pecas.py` monta a pasta `app/pecas`.

Compilar (kit de Android 36, JDK 21+ e Gradle 9.9):

    gradle :app:testDebugUnitTest :app:assembleRelease

`CHAORTIC_REAL=1.8.9` liga o teste que baixa uma versão inteira. As fotos das telas saem em `app/build/telas`.
