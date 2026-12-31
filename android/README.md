# Chaortic no Android (teste)

App nativo, sem bibliotecas extras (Android 7 ou mais novo). Já lista, baixa, confere e apaga versões do
Minecraft Java e mostra o que o aparelho deve aguentar. **Ainda não abre o jogo.**

Compilar (kit de Android 36, JDK 21+ e Gradle 9.9):

    gradle :app:testDebugUnitTest :app:assembleRelease

`CHAORTIC_REAL=1.8.9` liga o teste que baixa uma versão inteira. As fotos das telas saem em `app/build/telas`.
