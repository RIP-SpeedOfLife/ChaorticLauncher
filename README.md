# Chaortic Launcher

> Caos (vermelho) e celestial (dourado). Launcher de Minecraft para Windows, macOS e Linux, de código aberto.
> Em português, English e español.

**Destaques:** instâncias com Fabric/Forge/NeoForge/OptiFine e as versões da sua `.minecraft`,
login Microsoft, gerenciador de mods com dependências inteligentes, servidores Paper/Fabric/Vanilla
com túnel e convite por código, editor de NBT, **Datapacking Editor** (editor de datapacks com
verificador de comandos, autocompletar, templates e recarregar no jogo) e otimizador reversível do
Windows/Linux.

**Ferramentas** (singleplayer e servidores):
- 🚀 **Otimizar Minecraft**: mods de desempenho escolhidos pela função (só os que existem para a
  versão e funcionam juntos), vídeo, memória e Java em um clique, com Desfazer. Também para
  servidores Fabric.
- 🌍 **Mundos**: mapa e vista 3D do mundo, trocar blocos e bioma, copiar, colar e regenerar chunks,
  waypoints, gamerules, inventário dos jogadores, busca de itens/blocos/bichos e NBT de qualquer
  chunk. Tudo com Desfazer. Edita mundos a partir da 1.13 (biomas e cópia de chunks: 1.18+).
- 🔬 **Laboratório**: o mod [Chaortic Lab](lab-mod/) (Fabric 26.3) grava cada tick na ordem exata
  (updates, ticks agendados, eventos de pistão, TNT, entidades, chunks lazy) e o launcher mostra o
  que custou caro e o que parece desperdício. Sem o mod, também lê os relatórios do F3+L e `/perf`.
- 🛠 **Oficina de mods**: cria um projeto Fabric pronto (26.1+), com item, bloco, comando ou mixin em
  um clique, editor com os erros explicados, compilar, testar e instalar. Precisa do JDK 25.

## Rodar a partir do código

Precisa do Python 3.12+.

```
pip install -r requirements.txt
python main.py
```

No Windows também dá para usar `iniciar.bat`. Os dados (instâncias, contas, configurações) ficam
na pasta `dados/` ao lado do código e **nunca** vão para o repositório.


## Mandar para um amigo
- **Windows:** mande o arquivo `Instalar Chaortic Launcher.exe`. Ele instala só para o usuário
  (sem administrador), cria atalhos na Área de Trabalho e no Menu Iniciar e aparece em
  Configurações → Aplicativos para desinstalar. Os dados dele ficam em `%APPDATA%\Chaortic Launcher`.
  Como o programa não tem assinatura digital paga, o Windows pode mostrar "O Windows protegeu o
  computador": é só clicar em *Mais informações → Executar assim mesmo*.
- **Mac (chip Apple e Intel):** mande `ChaorticLauncher-mac.zip`. Extraia e abra o
  `instalar.command` com o botão direito → Abrir (veja `LEIA-ME-MAC.txt`). Não precisa de senha.
- **Linux (qualquer distro):** mande `ChaorticLauncher-linux.tar.gz` e rode `bash instalar.sh`
  (veja `LEIA-ME-LINUX.txt`). Distros imutáveis (SteamOS, Silverblue, Bazzite...) e
  desconhecidas usam um Python portátil, sem sudo.

## Gerar de novo
Tudo fica na pasta `installers/`, uma subpasta por sistema:

| Sistema | Comando | Gera |
|---|---|---|
| Windows | `installers\windows\criar_exe.bat` | `ChaorticLauncher.exe` (portátil) e `installers/windows/Instalar Chaortic Launcher.exe` |
| Linux | `py -3 tools/empacotar_linux.py` | `installers/linux/ChaorticLauncher-linux.tar.gz` |
| Mac | `py -3 tools/empacotar_mac.py` | `installers/mac/ChaorticLauncher-mac.zip` |

O GitHub Actions (`.github/workflows/instaladores.yml`) instala e abre o launcher de verdade em
Mac (chip Apple e Intel) e em Ubuntu, Debian, Fedora, Arch, openSUSE, Alpine e Void, e gera um
`.dmg` para Mac.
- `py -3 tools/gerar_assets.py <pasta com img1..img9>` → refaz logo, ícone e banner (`assets/`).


Launcher de Minecraft para Windows 11 com:

- **Usa o seu Minecraft**: botão **⬇ Importar do Minecraft** traz os perfis do launcher oficial e **qualquer versão** que já está na sua `.minecraft` (vanilla, snapshots, beta/alpha, Fabric, Forge, NeoForge, OptiFine). Pode jogar **na própria `.minecraft`** (mesmos mundos, mods, configs e prints, igual ao launcher oficial) ou numa pasta separada. Nada é baixado de novo: jars, bibliotecas, assets e o Java oficial são reaproveitados.
- **Qualquer versão nova**: Java Vanilla com releases, snapshots e versões antigas (beta/alpha).
- **Instâncias separadas**: cada uma tem a própria pasta `.minecraft` com mundos, mods, configs e prints (igual à opção "separar pastas por versão" do TLauncher, só que mais organizado).
- **Dois motores**:
  - 🧵 **Java + Fabric**: o Minecraft Java original com o **Pacote FPS** instalado em 1 clique (Sodium, Lithium, FerriteCore, EntityCulling, ImmediatelyFast, C2ME, ScalableLux e outros, conforme a versão). Opcional: **Distant Horizons** e **Iris Shaders**.
  - 🦀 **Horizon (Rust)**: usa o [Horizon](https://playhorizon.dev), o Minecraft reescrito em Rust, para o máximo de FPS no vanilla.
- **Loja de mods** (Modrinth) dentro do launcher: busca, instala e já baixa as dependências (ex.: Fabric API). Também resource packs e shaders.
- **Otimizador do Windows 11** (reversível): GPU dedicada forçada no jogo (essencial em notebook), plano Desempenho Máximo, Modo de Jogo e Game Bar sem gravação.
- **Java automático**: baixa o Java certo de cada versão (runtime oficial da Mojang).
- Flags de Java afinadas (G1GC) + **prioridade alta** do processo.
- **Importar mundos** do `.minecraft` normal e das pastas por versão do TLauncher (cópia, o original não é tocado).

## Como usar

1. Baixe o código (ou o `.zip` da página do GitHub) e extraia num lugar fixo (ex.: `Documentos\ChaorticLauncher`).
2. Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele instala o Python (se faltar) e a interface.
3. Em **Contas**, adicione seu nick (offline) ou entre com Microsoft.
4. Em **Instâncias → Nova instância**, escolha o motor e a versão, e clique em **JOGAR**.
5. Vá em **Otimizar PC → Aplicar otimizações** uma vez.

Quer um `.exe`? Rode **`installers\windows\criar_exe.bat`**: ele gera o `ChaorticLauncher.exe` e o instalador.

## Usar as versões e mundos do meu Minecraft

1. **Instâncias → ⬇ Importar do Minecraft**.
2. Marque os perfis/versões (ex.: `26.3`, `1.21.11`, `fabric-loader-...`, `neoforge-...`).
3. Deixe marcado **"Jogar na pasta .minecraft"** para usar os mundos e mods de lá.

Ou em **Nova instância → Minhas versões (.minecraft)**. Se a sua `.minecraft` está em outro lugar, troque em **Configurações → Pasta do Minecraft**.

Atenção: na pasta compartilhada, a pasta `mods` é a mesma para todas as versões (como no launcher oficial). Mods de uma versão podem não abrir em outra; nesse caso use uma pasta separada.
Remover uma instância que usa a `.minecraft` **não apaga** a `.minecraft`. Remover um mod manda o arquivo para `dados\lixeira`.

## Onde ficam as coisas

```
ChaorticLauncher/
  dados/
    instances/<nome>/.minecraft/   ← mundos (saves), mods, config, resourcepacks...
    versions/  libraries/  assets/ ← arquivos do jogo compartilhados (baixa uma vez só)
    runtime/                       ← Java baixado automaticamente
    accounts.json  settings.json
```

## Motor Horizon

- Instale o Horizon pela página oficial: https://playhorizon.dev/docs/install
- Se o launcher não achar o `horizon-launcher.exe` sozinho, indique o arquivo em **Configurações**.
- O Horizon precisa de **conta Microsoft com o Minecraft Java comprado** (entre em **Contas → Entrar com Microsoft → Pelo Horizon**).
- Ele roda a versão que o Horizon suporta e não usa mods Fabric.

## Login Microsoft

Em **Contas → Entrar com Microsoft** há dois caminhos. Nos dois você digita um código no site da Microsoft, a senha não passa pelo launcher, e a conta vale para todas as instâncias:

- **Direto pelo Chaortic**: não precisa de outro programa. Só funciona depois que a Microsoft aprovar o cadastro do launcher ([passo a passo para quem cuida dele](docs/LOGIN_MICROSOFT.md)). O token do jogo fica só na memória; no Windows, a chave que mantém você logado fica criptografada pelo próprio Windows, e nos outros sistemas o login vale até fechar o launcher.
- **Pelo Horizon**: usa o login do Horizon, que precisa estar instalado. O token fica só na memória.

Sem isso, use a conta offline (singleplayer, LAN e servidores offline).

## Desfazer as otimizações do Windows

**Otimizar PC → Restaurar padrões** volta o plano de energia e os registros ao que eram antes (backup em `dados\winopt_backup.json`).

## Problemas comuns

- **O jogo fecha ao abrir**: veja `dados\instances\<nome>\ultimo_log.txt`. Geralmente é um mod incompatível: desative-o em ⚙ → Mods.
- **FPS baixo em notebook**: confirme que está na tomada e que "Usar a placa de vídeo dedicada" foi aplicado.
- **Erro do launcher**: ele grava `dados\erro.txt`.

## Agradecimentos

Ao Igor, do [Igor's Box](https://igorogamer1873.github.io/igorsbox/), cujo launcher inspirou a conferência dos mods antes de jogar. Só a ideia: o código daqui é próprio.

## Licença

Copyright (C) 2026 RIP-SpeedOfLife. Software livre sob a [GNU GPLv3](LICENSE): use, modifique e distribua à vontade;
quem distribuir uma versão modificada precisa abrir o código dela sob a mesma licença. Sem nenhuma garantia.

A Oficina inclui o [Gradle Wrapper](https://github.com/gradle/gradle) (licença Apache 2.0).

Não é um produto oficial do Minecraft. Não é aprovado nem associado à Mojang ou à Microsoft.
"Minecraft" é uma marca da Mojang Synergies AB.
