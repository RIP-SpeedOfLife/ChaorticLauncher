"""Conhecimento do mini assistente: o que cada comando faz, trechos prontos e dicas por tipo
de arquivo. Tudo local (sem internet)."""
import re
import unicodedata

CMD = {
    "advancement": "Dá ou tira conquistas de jogadores (grant/revoke).",
    "attribute": "Lê ou muda atributos (vida máxima, velocidade, tamanho…) de uma entidade.",
    "bossbar": "Cria e controla barras de chefe no topo da tela (ótimo para timers).",
    "clear": "Tira itens do inventário de jogadores.",
    "clone": "Copia uma área de blocos para outro lugar.",
    "damage": "Causa dano numa entidade, com tipo de dano e quem causou.",
    "data": "Lê ou muda NBT de entidades, blocos (baú, placa…) ou storage.",
    "datapack": "Liga/desliga datapacks do mundo (datapack enable/disable/list).",
    "difficulty": "Muda a dificuldade.",
    "effect": "Dá ou tira efeitos de poção (effect give <alvo> <efeito> [segundos] [nível]).",
    "enchant": "Encanta o item na mão (respeita os limites normais).",
    "execute": "O comando mais poderoso: muda QUEM roda (as), ONDE roda (at/positioned), "
               "testa condições (if/unless) e guarda resultados (store). Termina com run <comando>.",
    "experience": "Dá/tira XP ou níveis (xp é o mesmo comando).",
    "fill": "Preenche uma área com um bloco (máx. 32768 blocos por vez).",
    "fillbiome": "Muda o bioma de uma área.",
    "forceload": "Mantém chunks sempre carregados (cuidado com o lag).",
    "function": "Roda outra função do datapack (function ns:nome). Com # roda uma tag de funções.",
    "gamemode": "Muda o modo de jogo: survival, creative, adventure, spectator.",
    "gamerule": "Muda regras do mundo (keepInventory, doDaylightCycle…).",
    "give": "Dá itens: give <alvo> <item>[componentes] [quantidade].",
    "item": "Coloca/modifica um item num slot (item replace entity @s armor.head with …).",
    "kill": "Mata entidades (sem argumento, mata quem roda).",
    "locate": "Acha a estrutura/bioma mais perto.",
    "loot": "Gera itens de uma loot table (dar, dropar, colocar num baú).",
    "particle": "Mostra partículas.",
    "place": "Coloca uma feature/estrutura/template como se o mundo tivesse gerado.",
    "playsound": "Toca um som para jogadores.",
    "random": "Sorteia um número (random value 1..6).",
    "recipe": "Libera ou tira receitas do livro de receitas.",
    "return": "Sai da função atual (opcionalmente devolvendo um valor).",
    "ride": "Faz uma entidade montar em outra.",
    "rotate": "Gira uma entidade.",
    "say": "Manda uma mensagem simples no chat com o nome de quem rodou.",
    "schedule": "Agenda uma função para rodar daqui a um tempo (schedule function ns:x 5s).",
    "scoreboard": "Placares: cria objetivos e soma/compara pontos — a 'variável' dos datapacks.",
    "setblock": "Coloca um bloco numa posição.",
    "spawnpoint": "Define onde o jogador renasce.",
    "spreadplayers": "Espalha jogadores aleatoriamente numa área.",
    "summon": "Cria uma entidade: summon <tipo> [x y z] [NBT].",
    "tag": "Põe/tira 'etiquetas' em entidades para achar elas depois (@e[tag=x]).",
    "team": "Times: cor do nome, fogo amigo, visibilidade.",
    "teleport": "Teleporta entidades (tp é o mesmo comando).",
    "tp": "Teleporta entidades.",
    "tellraw": "Mensagem colorida/clicável no chat (texto JSON).",
    "tick": "Controla a velocidade do jogo (tick rate, freeze, step).",
    "time": "Muda/consulta o horário do mundo.",
    "title": "Texto grande no meio da tela (title/subtitle/actionbar).",
    "trigger": "Deixa jogadores sem OP mexerem num placar (para botões e menus).",
    "weather": "Muda o clima (clear/rain/thunder).",
    "worldborder": "Controla a borda do mundo.",
    "xp": "Dá/tira XP ou níveis.",
}

# (título, palavras-chave, código)
SNIPPETS = [
    ("Dar item a todos", "dar item give presente", "give @a minecraft:diamond 1"),
    ("Item com nome e encantamento", "item nome encantado espada componente custom",
     'give @s minecraft:diamond_sword[custom_name={"text":"Espada do Caos","color":"red",'
     '"italic":false},enchantments={sharpness:5,unbreaking:3}] 1'),
    ("Mensagem colorida", "mensagem chat cor tellraw texto colorido",
     'tellraw @a [{"text":"Olá ","color":"gold"},{"selector":"@s","color":"yellow"}]'),
    ("Título na tela", "titulo title tela texto grande",
     'title @a title {"text":"Começou!","color":"red","bold":true}'),
    ("Texto acima da hotbar", "actionbar barra hotbar texto pequeno",
     'title @a actionbar {"text":"Vida extra!","color":"green"}'),
    ("Rodar em cada jogador, na posição dele", "cada jogador execute as at posição",
     "execute as @a at @s run "),
    ("Se estiver em cima de um bloco", "se bloco embaixo pisar if block",
     "execute as @a at @s if block ~ ~-1 ~ minecraft:gold_block run effect give @s "
     "minecraft:speed 2 1 true"),
    ("Se segurar um item", "segurando mão item if items",
     "execute as @a if items entity @s weapon.mainhand minecraft:stick run say segurando "
     "graveto"),
    ("Criar placar (variável)", "placar variavel scoreboard criar objetivo pontos",
     "scoreboard objectives add pontos dummy"),
    ("Somar pontos", "somar adicionar pontos placar", "scoreboard players add @s pontos 1"),
    ("Se pontos >= X", "comparar pontos se placar maior igual matches",
     "execute as @a if score @s pontos matches 10.. run say tenho 10 pontos!"),
    ("Contar mortes", "morte mortes deathcount contar",
     "scoreboard objectives add mortes deathCount"),
    ("Detectar clique com cenoura no graveto", "clique direito usar item carrot stick",
     "scoreboard objectives add clique minecraft.used:minecraft.carrot_on_a_stick"),
    ("Invocar mob parado", "invocar mob summon parado noai",
     "summon minecraft:zombie ~ ~ ~ {NoAI:1b,PersistenceRequired:1b,CustomName:"
     '{"text":"Zé"}}'),
    ("Etiquetar entidade", "tag etiqueta marcar entidade", "tag @s add escolhido"),
    ("Teleportar para frente", "teleportar frente olhar dash",
     "execute as @a at @s run tp @s ^ ^ ^3"),
    ("Efeito sem partículas", "efeito poção sem particula",
     "effect give @a minecraft:night_vision infinite 0 true"),
    ("Repetir a cada X segundos", "repetir timer loop schedule segundos",
     "schedule function meupack:loop 5s"),
    ("Tocar som", "som tocar playsound",
     "playsound minecraft:entity.player.levelup master @a ~ ~ ~ 1 1"),
    ("Partículas em volta", "particula efeito visual",
     "particle minecraft:flame ~ ~1 ~ 0.3 0.5 0.3 0.01 20"),
    ("Encher área", "encher area fill bloco",
     "fill ~-2 ~-1 ~-2 ~2 ~-1 ~2 minecraft:glass"),
    ("Guardar resultado num placar", "guardar store resultado result",
     "execute store result score @s pontos run data get entity @s Health"),
    ("Gamerule manter inventário", "manter inventario keepinventory regra",
     "gamerule keepInventory true"),
    ("Bossbar (barra de chefe)", "bossbar barra chefe timer",
     'bossbar add meupack:timer {"text":"Tempo"}'),
    ("Matar itens no chão", "limpar itens chão lag kill",
     "kill @e[type=minecraft:item]"),
]

FILES = {
    "function": "Arquivo de função: um comando por linha, sem a / . Linhas com # são "
                "comentários. Ligue em minecraft:tags/function/load.json (ao carregar) ou "
                "tick.json (todo tick).",
    "recipe": "Receita. Tipos: crafting_shaped (com formato), crafting_shapeless (sem "
              "formato), smelting/blasting/smoking/campfire_cooking, stonecutting, "
              "smithing_transform. Mesmo nome de uma receita minecraft: substitui a oficial.",
    "advancement": "Conquista. 'criteria' diz como ganhar (trigger), 'rewards' dá XP, itens, "
                   "receitas ou roda uma função. Sem 'display' ela fica invisível — truque "
                   "comum para detectar coisas e rodar funções.",
    "loot_table": "Loot table: o que um bloco/mob/baú dropa. 'pools' sorteiam 'entries'; "
                  "'rolls' é quantas vezes sorteia; 'conditions' e 'functions' ajustam.",
    "tags": "Tag: uma lista com nome. values pode ter ids e outras #tags. 'replace': true "
            "apaga o que os outros packs colocaram.",
    "predicate": "Predicado: uma condição reutilizável (if predicate ns:x).",
    "item_modifier": "Modificador de item: muda itens com /item modify.",
    "worldgen": "Geração de mundo. Cuidado: mudanças só afetam chunks NOVOS (que ainda não "
                "foram gerados). Teste num mundo novo.",
    "enchantment": "Encantamento personalizado (1.21+): efeitos, nível máximo, itens que aceitam.",
    "dimension": "Dimensão nova (precisa de dimension_type e gerador). Só carrega ao reabrir "
                 "o mundo, não no /reload.",
    "structure": "Estrutura .nbt (salva com o bloco de estrutura). Não dá para editar aqui como "
                 "texto.",
}

ASK = [
    (("load", "carregar", "iniciar", "começar", "comecar"),
     "Para rodar algo quando o mundo carrega: crie data/<ns>/function/load.mcfunction e "
     "coloque \"<ns>:load\" em data/minecraft/tags/function/load.json. O template ⚙ Básico "
     "faz isso pronto."),
    (("tick", "sempre", "todo tempo", "loop", "repetir"),
     "Para rodar sempre: tag minecraft:tick (20x por segundo — mantenha leve) ou, melhor, "
     "schedule function ns:x 1s dentro da própria função para repetir sem pesar."),
    (("reload", "recarregar", "atualizar", "não aparece", "nao aparece"),
     "Depois de salvar, use 🔄 Recarregar no jogo (ou /reload no chat). Dimensões e worldgen "
     "só mudam ao reabrir o mundo. Se nada muda, veja ✔ Verificar: pasta no plural (1.21+) "
     "ou nome com maiúscula fazem o jogo ignorar arquivos."),
    (("variável", "variavel", "contar", "número", "numero", "pontos"),
     "Datapacks usam placares como variáveis: scoreboard objectives add nome dummy, depois "
     "scoreboard players add/set/operation e execute if score … matches."),
    (("item especial", "clique", "clicar", "usar item", "botão direito", "botao direito"),
     "Para detectar clique direito: dê um item com o componente consumable ou use "
     "carrot_on_a_stick + placar minecraft.used:minecraft.carrot_on_a_stick, e verifique no "
     "tick com execute as @a[scores={clique=1..}]."),
    (("receita", "crafting", "craft"),
     "Use o template 🛠 Receita (nova) ou 📜 Mudar uma receita oficial. Para tirar uma "
     "receita oficial do livro: recipe take @a minecraft:x (não dá para apagar de verdade)."),
    (("drop", "loot", "dropar"),
     "Use 💎 Bloco dropa algo a mais: copia a loot table oficial do bloco para você editar."),
    (("macro", "$(", "argumento", "parâmetro", "parametro"),
     "Macros (1.20.2+): linhas começando com $ podem usar $(nome). Chame com "
     "function ns:x {nome:\"valor\"}."),
    (("lag", "pesado", "travando", "otimizar"),
     "Evite @e sem filtro no tick, use tags e type=, troque tick por schedule e limite "
     "fill/clone. execute if entity é mais leve que comparar NBT."),
]


def _norm(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _has(q, key):
    """A palavra-chave no começo de uma palavra ('craft' não vale em 'minecraft'); as curtas só
    inteiras ('lag' não vale em 'lagosta')."""
    k = _norm(key)
    return re.search((r"(?<!\w)" if k[0].isalnum() else "") + re.escape(k) +
                     (r"s?(?!\w)" if len(k) <= 3 and k.isalnum() else ""), q) is not None


def ask(question):
    """Responde perguntas simples por palavras-chave. → (respostas, trechos)"""
    q = _norm(question)
    answers = [a for keys, a in ASK if any(_has(q, k) for k in keys)]
    words = [w for w in re.findall(r"[a-z0-9]+", q) if len(w) > 2]
    scored = []
    for title, keys, code in SNIPPETS:
        hay = _norm(title + " " + keys)
        sc = sum(1 for w in words if w in hay)
        if sc:
            scored.append((sc, title, code))
    scored.sort(key=lambda x: -x[0])
    for w in words:
        if w in CMD and not any(w in a for a in answers):
            answers.append(f"{w}: {CMD[w]}")
    return answers, [(t, c) for _, t, c in scored[:6]]


def explain_line(line):
    s = line.strip()
    if not s:
        return ""
    if s.startswith("#"):
        return "Comentário (o jogo ignora)."
    if s.startswith("$"):
        return "Linha de macro: $(nome) é trocado pelo valor passado em function … {nome:…}."
    words = s.split()
    out = []
    first = words[0].lstrip("/")
    if first in CMD:
        out.append(f"{first}: {CMD[first]}")
    if first == "execute":
        parts = {"as": "roda COMO cada entidade (muda o @s)",
                 "at": "roda NA POSIÇÃO de cada entidade (muda o ~ ~ ~)",
                 "if": "só continua SE a condição for verdadeira",
                 "unless": "só continua se a condição for FALSA",
                 "positioned": "muda a posição", "facing": "muda para onde olha",
                 "store": "guarda o resultado num placar/NBT",
                 "in": "muda a dimensão", "anchored": "olhos ou pés como origem",
                 "on": "pula para uma entidade ligada (montaria, dono, alvo…)",
                 "summon": "cria uma entidade e roda como ela", "align": "arredonda a posição"}
        seen = []
        for w in words[1:]:
            if w == "run":
                break
            if w in parts and w not in seen:
                seen.append(w)
                out.append(f"  • {w}: {parts[w]}")
        if "run" in words:
            rest = words[words.index("run") + 1:]
            if rest and rest[0] in CMD:
                out.append(f"  • run {rest[0]}: {CMD[rest[0]]}")
    for w in words:
        if w.startswith("@"):
            sel = {"@a": "todos os jogadores", "@p": "jogador mais perto", "@s": "quem está "
                   "rodando o comando", "@r": "jogador aleatório", "@e": "todas as entidades "
                   "(use filtros!)", "@n": "entidade mais perto"}.get(w[:2])
            if sel:
                out.append(f"{w[:2]} = {sel}")
                break
    if "^" in s:
        out.append("^ ^ ^ = relativo para onde a entidade OLHA (esquerda, cima, frente).")
    elif "~" in s:
        out.append("~ = relativo à posição atual (~ ~1 ~ = 1 bloco acima).")
    return "\n".join(out)
