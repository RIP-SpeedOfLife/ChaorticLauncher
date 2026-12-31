"""Notas de versão do Minecraft (as mesmas do launcher oficial), Novidades do launcher e
o console do jogo."""
import html
import re
import webbrowser

import customtkinter as ctk

from core import util

from . import theme as T

NOTES_URL = "https://launchercontent.mojang.com/v2/javaPatchNotes.json"
NOTES_BASE = "https://launchercontent.mojang.com/v2/"

CHANGELOG = [
    ("2.2.7", "Dezembro 2026", [
        "Dá para desligar só um mod, mesmo que outros precisem dele.",
        "Mods que só trazem uma cópia da Fabric API dentro (como o Meteor) não aparecem mais como dependência dos outros.",
    ]),
    ("2.2.6", "Dezembro 2026", [
        "Uma instância só: ela fica na pasta do Chaortic e abre com a conta Microsoft, sem cópia separada.",
    ]),
    ("2.2.5", "Dezembro 2026", [
        "Instâncias do TLauncher abrem na pasta delas, com os mods e mundos certos.",
        "O jogo aberto pelo Horizon usa o Java conferido pelo Chaortic (erro \"missing server JVM\").",
        "Downloads funcionam em Windows novo, onde faltava um certificado (erro CERTIFICATE_VERIFY_FAILED).",
        "Abre perfis feitos por outros launchers, que davam erro ao iniciar.",
        "Horizon novo: ele parou de entregar a conta a outros launchers. Agora o Chaortic oferece uma cópia da instância que abre pelo Horizon, com a sua conta.",
        "Se a conta não autenticar, o launcher avisa e pergunta se você quer entrar offline.",
        "Login Microsoft com dois caminhos: pelo Horizon ou direto pelo Chaortic (este espera a aprovação da Microsoft).",
    ]),
    ("2.2.0", "Dezembro 2026", [
        "🌍 Mundos: mapa, vista 3D, trocar blocos e bioma, copiar e regenerar chunks, regras do "
        "mundo, inventário dos jogadores, busca e NBT, com Desfazer. Singleplayer e servidores.",
        "🧊 Vista 3D com os blocos, modelos e texturas do jogo: árvores, casas, cavernas, minérios e "
        "água de verdade.",
        "🚀 Otimizar Minecraft: até 28 mods escolhidos pela função, vídeo, memória e Java em um "
        "clique, com Desfazer. Também para servidores Fabric.",
        "🔬 Laboratório: grave o que o jogo fez e gastou em cada tick, passo a passo, e veja os "
        "desperdícios apontados. Para redstoners e caçadores de bug.",
        "🛠 Oficina de mods: crie um mod Fabric com item, bloco, comando ou mixin, compile, teste e "
        "ponha na instância.",
        "Mods: ordenar a lista, atalhos de teclado e Desfazer (Ctrl+Z).",
        "O launcher abre mais rápido e trava bem menos ao redimensionar, minimizar e trocar "
        "de tela.",
        "Windows com zoom (125%, 150%…): a janela abre no tamanho certo, sem botões cortados.",
        "Importar modpacks do Modrinth (.mrpack) de Fabric em Instâncias → Importar modpack.",
        "Ao clicar em JOGAR, os mods são conferidos antes: se faltar algo ou houver conflito, "
        "o launcher avisa e mostra onde arrumar.",
        "Mais de 140 correções em mods, servidores, datapacks, instâncias e otimização.",
    ]),
    ("2.1.0", "Dezembro 2026", [
        "Idiomas: português, English e español (Configurações → Idioma; o automático segue o "
        "idioma do sistema).",
        "Versão para Mac (chip Apple e Intel) e instalador Linux para qualquer distro, até "
        "SteamOS, Silverblue e Alpine. Os instaladores ficam na pasta installers/.",
        "Datapacking Editor: crie e edite datapacks de qualquer mundo (ou num workspace de "
        "testes) com cores, autocompletar, verificador de erros que usa os comandos reais da "
        "versão, assistente, templates, importar arquivos oficiais do Minecraft e recarregar "
        "no jogo aberto.",
        "Moldura própria: barra marrom com borda e botões vermelhos.",
        "Novo jeito de organizar: conta no topo, Minecraft: Java com abas (Jogar, Instâncias, "
        "Notas de versão) e barra de JOGAR com acesso rápido às instâncias e console.",
        "Login Microsoft para TODAS as instâncias: entra uma vez (código no site da Microsoft, "
        "pelo Horizon) e qualquer versão abre com a sua conta original, skin e servidores.",
        "Servidores: crie Paper, Fabric ou Vanilla e rode pelo launcher, com console, "
        "configurações, arquivos, mods/plugins e jogadores.",
        "Editor NBT (estilo webNBT) e visão de inventário dos jogadores.",
        "Versões perdidas: Classic, Indev, Infdev, pré-classic, 2.0 de 1º de abril e outras "
        "278 versões do arquivo da comunidade (Omniarchive/BetterJSONs).",
        "Otimizar PC agora também no Linux (GameMode, GPU dedicada, perfil de energia).",
        "Mods e Packs novo: lista com liga/desliga, dependências inteligentes (liga o que falta, "
        "avisa quem precisa), atualizar, desinstalar (vai para a lixeira), perfis, achar o mod "
        "quebrado e loja em grade (mods, resource packs, shaders e data packs).",
        "Selecionar vários mods (caixinha, Selecionar visíveis ou Shift+clique) e ligar, "
        "desligar ou desinstalar todos de uma vez, cuidando das dependências.",
        "Trocar a versão da instância: confere se os mods existem na versão nova (subir ou "
        "descer) e troca com backup.",
        "Paper: modo 'vanilla com plugins' (dupers, quebrar bedrock, farms, redstone vanilla) e "
        "botão para redefinir as configs do Paper.",
        "Rede dos servidores: túnel playit.gg (IP escondido e porta fechada), só LAN ou aberto "
        "(UPnP), porta customizada, lista branca e código de convite. Amigos com o Chaortic "
        "colam o código e o servidor aparece no Multijogador e em Jogos em LAN.",
        "Abrir mundo singleplayer para amigos com o e4mc (sem conta, sem mostrar IP).",
        "Moldura com quinas retas e o botão de restaurar com dois quadrados. Ícone novo: o "
        "creeper (a arte antiga virou o ícone alternativo, em Configurações).",
    ]),
    ("2.0.0", "Dezembro 2026", [
        "Nasce o Chaortic Launcher: tema caos (vermelho) e celestial (dourado), sua arte.",
        "Página Início, seção de Ajuda e instalador para mandar aos amigos.",
        "Versão Linux (.tar.gz com instalador).",
    ]),
    ("1.x", "Antes", [
        "Primeiras versões: instâncias, Fabric + Pacote FPS, motor Horizon, loja de mods, "
        "versões da .minecraft (Forge, NeoForge, OptiFine, snapshots) e otimizador do Windows.",
    ]),
]


def fetch_notes():
    return util.cached_json(NOTES_URL, "java_patch_notes.json", max_age=3600).get("entries", [])


def note_body(entry):
    data = util.cached_json(NOTES_BASE + entry["contentPath"],
                            "note_" + entry["id"] + ".json", max_age=86400)
    return html_to_text(data.get("body", ""))


def html_to_text(s):
    s = re.sub(r"<li>", "\n  •  ", s)
    s = re.sub(r"</h\d>|<br\s*/?>|</p>|<p>", "\n", s)
    s = re.sub(r"<h\d>", "\n\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


class NotesView(ctk.CTkFrame):
    """Lista de notas de versão + texto da selecionada."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.loaded = False
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.side = ctk.CTkScrollableFrame(self, width=280, fg_color=T.PANEL)
        self.side.grid(row=0, column=0, sticky="nsw", padx=(12, 6), pady=12)
        self.text = ctk.CTkTextbox(self, fg_color=T.CARD, wrap="word", font=("Segoe UI", 13))
        self.text.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        self.text.insert("1.0", "Carregando notas de versão…")
        self.text.configure(state="disabled")

    def on_show(self):
        if self.loaded:
            return
        self.loaded = True

        def done(entries):
            for w in self.side.winfo_children():
                w.destroy()
            for e in entries[:60]:
                kind = "Snapshot" if e.get("type") == "snapshot" else "Versão"
                ctk.CTkButton(self.side, text=f"{e.get('title', e.get('version'))}\n"
                                              f"{kind} • {e.get('date', '')[:10]}",
                              anchor="w", height=48, fg_color=T.CARD, hover_color=T.CARD_H,
                              text_color=T.CREAM, command=lambda e=e: self.show(e)).pack(
                    fill="x", pady=2)
            if entries:
                self.show(entries[0])
        self.app.task(fetch_notes, done, "Sem notas de versão (offline?)")

    def show(self, entry):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", f"{entry.get('title')}\n\nCarregando…")
        self.text.configure(state="disabled")

        def done(body):
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.insert("end", f"{entry.get('title')}\n{entry.get('date', '')[:10]}\n\n"
                                    f"{body}")
            self.text.configure(state="disabled")
        self.app.bg(lambda: note_body(entry), done)


class NewsPage(ctk.CTkFrame):
    """Novidades: histórico de atualizações do launcher."""

    def __init__(self, master, app):
        super().__init__(master, fg_color=T.BG, corner_radius=0)
        sc = ctk.CTkScrollableFrame(self, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=16, pady=12)
        ctk.CTkLabel(sc, text="Novidades do launcher", font=("Segoe UI", 24, "bold")).pack(
            anchor="w", padx=8, pady=(6, 10))
        for ver, when, items in CHANGELOG:
            card = ctk.CTkFrame(sc, fg_color=T.CARD, corner_radius=14)
            card.pack(fill="x", padx=6, pady=6)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=(12, 4))
            ctk.CTkLabel(row, text=f"v{ver}", font=("Segoe UI", 18, "bold"),
                         text_color=T.GOLD).pack(side="left")
            ctk.CTkLabel(row, text=when, text_color=T.MUTED).pack(side="left", padx=10)
            for it in items:
                ctk.CTkLabel(card, text="•  " + it, anchor="w", justify="left", wraplength=820,
                             text_color=T.CREAM).pack(anchor="w", padx=18, pady=1)
            ctk.CTkFrame(card, height=8, fg_color="transparent").pack()
        link = ctk.CTkLabel(sc, text="Notas de versão do Minecraft ficam em Minecraft: Java → "
                                     "Notas de versão.", text_color=T.MUTED)
        link.pack(anchor="w", padx=10, pady=8)


class ConsoleWindow(ctk.CTkToplevel):
    """Log ao vivo do jogo aberto (o mesmo que vai para ultimo_log.txt)."""

    def __init__(self, app, name):
        super().__init__(app, fg_color=T.BG)
        self.app, self.name = app, name
        self.title(f"Console — {name}")
        self.geometry("900x560")
        top = ctk.CTkFrame(self, fg_color=T.CARD, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkLabel(top, text=f"🖥  {name}", font=("Segoe UI", 15, "bold"),
                     text_color=T.GOLD).pack(side="left", padx=12, pady=8)
        self.run_lbl = ctk.CTkLabel(top, text="", text_color=T.MUTED)
        self.run_lbl.pack(side="left")
        self.only_err = ctk.CTkCheckBox(top, text="Só avisos e erros", command=self._redraw)
        self.only_err.pack(side="right", padx=10)
        ctk.CTkButton(top, text="📋 Copiar", width=90, fg_color=T.PANEL,
                      command=self._copy).pack(side="right")
        self.text = ctk.CTkTextbox(self, fg_color="#0c0402", text_color="#e8dccb",
                                   font=("Consolas", 11), wrap="none")
        self.text.pack(fill="both", expand=True, padx=8, pady=8)
        self.shown = 0
        self._redraw()
        self._tick()

    def _lines(self):
        lines = self.app.game_logs.get(self.name, [])
        if self.only_err.get():
            return [l for l in lines if "WARN" in l or "ERROR" in l or "Exception" in l or
                    "\tat " in l]
        return lines

    def _redraw(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        lines = self._lines()
        self.text.insert("end", "".join(lines[-3000:]) or "Sem saída ainda. Abra o jogo com ▶ "
                                                          "JOGAR.\n")
        self.shown = len(self.app.game_logs.get(self.name, []))
        self.text.see("end")
        self.text.configure(state="disabled")

    def _tick(self):
        if not self.winfo_exists():
            return
        all_lines = self.app.game_logs.get(self.name, [])
        if len(all_lines) != self.shown:
            new = all_lines[self.shown:]
            if self.only_err.get():
                new = [l for l in new if "WARN" in l or "ERROR" in l or "Exception" in l]
            self.text.configure(state="normal")
            self.text.insert("end", "".join(new))
            self.text.see("end")
            self.text.configure(state="disabled")
            self.shown = len(all_lines)
        running = self.name in self.app.running
        self.run_lbl.configure(text="🟢 rodando" if running else "⚫ fechado")
        self.after(400, self._tick)

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.text.get("1.0", "end"))


def open_url(u):
    webbrowser.open(u)
