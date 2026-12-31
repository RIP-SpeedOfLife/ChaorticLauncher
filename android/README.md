# Chaortic no Android (teste)

App nativo, sem bibliotecas extras (Android 7 ou mais novo). Já lista, baixa, confere e apaga versões do
Minecraft Java e mostra o que o aparelho deve aguentar. Também abre da 1.13 à 26.2, com OpenGL pelo
MobileGlues e controles de toque. O Java 8 vem no app; o 21 e o 25 são baixados na primeira vez (com soma conferida).
Ainda não abrem: 26.3 em diante (janela SDL) e 1.12.2 para baixo (LWJGL 2).

As peças de outros projetos e as licenças estão em `PECAS.md`; `preparar_pecas.py` monta a pasta `app/pecas`.

Compilar (kit de Android 36, JDK 21+ e Gradle 9.9):

    gradle :app:testDebugUnitTest :app:assembleRelease

`CHAORTIC_REAL=1.8.9` liga o teste que baixa uma versão inteira. As fotos das telas saem em `app/build/telas`.
