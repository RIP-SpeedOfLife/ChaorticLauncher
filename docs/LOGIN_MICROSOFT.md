# Cadastrar o Chaortic Launcher na Microsoft

Só quem cuida do launcher faz isto, uma vez. Quem joga não precisa.
Os nomes dos botões podem mudar um pouco no site.

## 1. Cadastrar o app
1. Entre em https://entra.microsoft.com com a sua conta Microsoft. Se ela ainda não tiver uma conta do Azure, o site
   pede para criar uma. A gratuita serve, mas pode pedir um cartão para confirmar quem você é.
2. Vá em **Registros de aplicativo → Novo registro**.
3. Nome: `Chaortic Launcher`. A pessoa vê esse nome ao entrar.
4. Tipos de conta: **somente contas pessoais da Microsoft**.
5. Deixe o URI de redirecionamento vazio e clique em **Registrar**.
6. Em **Autenticação**, ligue **Permitir fluxos de cliente público** e salve.
7. Na página inicial do registro, copie o **ID do aplicativo (cliente)**.

Não crie "segredo do cliente": o launcher não usa, e um segredo dentro de um programa público deixa de ser segredo.

## 2. Pedir a permissão do Minecraft
App novo é recusado pela API do Minecraft (erro 403) até a Microsoft aprovar. O formulário está nesta página, na parte
sobre o cadastro do app: https://minecraft.wiki/w/Minecraft_Wiki:Projects/wiki.vg_merge/Microsoft_Authentication_Scheme

Texto para usar no pedido:

> Chaortic Launcher is a free, open source (GPLv3) launcher for Minecraft: Java Edition.
> Source: https://github.com/RIP-SpeedOfLife/ChaorticLauncher
> Players sign in with their own Microsoft account using the OAuth 2.0 device code flow, on Microsoft's website. The
> launcher never sees the password. We only request XboxLive.signin and offline_access, to get the player's Minecraft
> profile and start the game they own. The Minecraft access token is kept in memory only, and game files are downloaded
> from Mojang's official servers. The launcher is not affiliated with Mojang or Microsoft.

## 3. Testar e publicar
1. No launcher: **Contas → Entrar com Microsoft → Direto pelo Chaortic → Cadastro**, cole o ID e clique em
   **Salvar e testar**. Antes da aprovação, o esperado é a mensagem "A Microsoft ainda não aprovou".
2. Quando funcionar, coloque o ID em `CLIENT_ID`, no começo de `core/msa.py`, e gere os instaladores.
