"""Oficina de mods: cria projetos Fabric prontos, compila, testa e põe o mod numa instância."""
import glob
import io
import json
import os
import re
import shutil
import subprocess
import threading
import zlib

from PIL import Image

from . import instances, modmanager as mm, modrinth, util

ROOT = os.path.join(util.DATA, "meus_mods")
LIST = os.path.join(util.DATA, "meus_mods.json")
# conferidas juntas nesta versão do launcher; sem internet, são estas que valem
KNOWN = {"26.3": {"loader": "0.20.1", "api": "0.170.0+26.3"}}
LOOM = "1.20.2"
JAVA = 25
MARK = "// [chaortic] coisas novas entram aqui"
RESERVED = set("abstract assert boolean break byte case catch char class const continue default do "
               "double else enum extends final finally float for goto if implements import instanceof "
               "int interface long native new package private protected public return short static "
               "strictfp super switch synchronized this throw throws transient try void volatile while "
               "true false null".split())

BUILD = """plugins {
    id 'net.fabricmc.fabric-loom' version '%(loom)s'
    id 'java'
}

version = project.mod_version
group = project.maven_group
base { archivesName = project.archives_name }

dependencies {
    minecraft "com.mojang:minecraft:${project.minecraft_version}"
    implementation "net.fabricmc:fabric-loader:${project.loader_version}"
    implementation "net.fabricmc.fabric-api:fabric-api:${project.fabric_api_version}"
}

processResources {
    inputs.property 'version', project.version
    filesMatching('fabric.mod.json') { expand 'version': project.version }
}

tasks.withType(JavaCompile).configureEach { it.options.release = %(java)d; it.options.encoding = 'UTF-8' }
"""
SETTINGS = """pluginManagement {
    repositories {
        maven { name = 'Fabric'; url = 'https://maven.fabricmc.net/' }
        mavenCentral()
        gradlePluginPortal()
    }
}
rootProject.name = '%s'
"""
MAIN = """package %(pkg)s;

import net.fabricmc.api.ModInitializer;
import net.minecraft.resources.Identifier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class %(cls)s implements ModInitializer {
    public static final String ID = "%(id)s";
    public static final Logger LOG = LoggerFactory.getLogger(ID);

    public static Identifier id(String path) {
        return Identifier.fromNamespaceAndPath(ID, path);
    }

    @Override
    public void onInitialize() {
        LOG.info("%(id)s carregado!");
        %(mark)s
    }
}
"""
ITEM = """package %(pkg)s;

import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.Level;

public class %(new)s extends Item {
    public static final ResourceKey<Item> KEY = ResourceKey.create(Registries.ITEM, %(cls)s.id("%(name)s"));
    public static final Item ITEM = Registry.register(BuiltInRegistries.ITEM, KEY,
            new %(new)s(new Item.Properties().setId(KEY).stacksTo(64)));

    public %(new)s(Item.Properties p) {
        super(p);
    }

    /** O que acontece ao clicar com o botão direito. */
    @Override
    public InteractionResult use(Level level, Player player, InteractionHand hand) {
        if (!level.isClientSide()) player.sendOverlayMessage(Component.literal("%(title)s!"));
        return InteractionResult.SUCCESS;
    }

    public static void init() {
        ResourceKey<CreativeModeTab> tab = ResourceKey.create(Registries.CREATIVE_MODE_TAB,
                Identifier.withDefaultNamespace("ingredients"));
        CreativeModeTabEvents.modifyOutputEvent(tab).register(out -> out.accept(ITEM));
    }
}
"""
BLOCK = """package %(pkg)s;

import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;

public class %(new)s extends Block {
    public static final ResourceKey<Block> KEY = ResourceKey.create(Registries.BLOCK, %(cls)s.id("%(name)s"));
    public static final ResourceKey<Item> ITEM_KEY = ResourceKey.create(Registries.ITEM, %(cls)s.id("%(name)s"));
    /** strength(dureza, resistência a explosão) */
    public static final Block BLOCK = Registry.register(BuiltInRegistries.BLOCK, KEY,
            new %(new)s(BlockBehaviour.Properties.of().setId(KEY).strength(1.5F, 6F).sound(SoundType.STONE)));
    public static final Item ITEM = Registry.register(BuiltInRegistries.ITEM, ITEM_KEY,
            new BlockItem(BLOCK, new Item.Properties().setId(ITEM_KEY).useBlockDescriptionPrefix()));

    public %(new)s(BlockBehaviour.Properties p) {
        super(p);
    }

    public static void init() {
        ResourceKey<CreativeModeTab> tab = ResourceKey.create(Registries.CREATIVE_MODE_TAB,
                Identifier.withDefaultNamespace("building_blocks"));
        CreativeModeTabEvents.modifyOutputEvent(tab).register(out -> out.accept(ITEM));
    }
}
"""
COMMAND = """package %(pkg)s;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;

/** /%(name)s  e  /%(name)s <numero> */
public class %(new)s {
    public static void init() {
        CommandRegistrationCallback.EVENT.register((d, registries, env) -> d.register(Commands.literal("%(name)s")
                .requires(Commands.hasPermission(Commands.LEVEL_GAMEMASTERS))
                .executes(c -> {
                    c.getSource().sendSuccess(() -> Component.literal("%(title)s!"), false);
                    return 1;
                })
                .then(Commands.argument("numero", IntegerArgumentType.integer(0)).executes(c -> {
                    int n = IntegerArgumentType.getInteger(c, "numero");
                    c.getSource().sendSuccess(() -> Component.literal("%(title)s: " + n), false);
                    return n;
                }))));
    }
}
"""
TICK = """package %(pkg)s;

import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.minecraft.server.level.ServerPlayer;

/** Roda em todo tick do servidor (20 vezes por segundo). */
public class %(new)s {
    public static void init() {
        ServerTickEvents.END_SERVER_TICK.register(server -> {
            if (server.getTickCount() %% 20 != 0) return;      // uma vez por segundo
            for (ServerPlayer player : server.getPlayerList().getPlayers()) {
                %(cls)s.LOG.debug("{}", player.getScoreboardName());
            }
        });
    }
}
"""
MIXIN = """package %(pkg)s.mixin;

import %(pkg)s.%(cls)s;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.damagesource.DamageSource;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

/** Mixin muda o código do próprio Minecraft. Este roda quando um jogador morre. */
@Mixin(ServerPlayer.class)
public abstract class %(new)s {
    @Inject(method = "die", at = @At("HEAD"))
    private void aoMorrer(DamageSource source, CallbackInfo ci) {
        %(cls)s.LOG.info("morreu: {}", ((ServerPlayer) (Object) this).getScoreboardName());
    }
}
"""
KINDS = {"item": ("🗡 Item", ITEM), "block": ("🧱 Bloco", BLOCK), "command": ("⌨ Comando", COMMAND),
         "tick": ("⏱ Algo a cada tick", TICK), "mixin": ("🧬 Mixin (mudar o jogo)", MIXIN)}


# ------------------------------------------------------------------ nomes
def slug(text, sep="_"):
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", sep, t).strip(sep)
    return re.sub(r"^[0-9]+", "", t).strip(sep)[:48]


def camel(s):
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[_\-]+", s) if p)


# ------------------------------------------------------------------ projetos
def projects():
    """[{name, path, id, mc}]: os da pasta meus_mods e os que foram abertos de outro lugar."""
    paths = [os.path.dirname(p) for p in glob.glob(os.path.join(glob.escape(ROOT), "*",
                                                                 "build.gradle*"))]
    paths += [p for p in util.read_json(LIST, []) or [] if isinstance(p, str)]
    out, seen = [], set()
    for p in paths:
        k = os.path.normcase(os.path.realpath(p))
        if k in seen or not is_project(p):
            continue
        seen.add(k)
        out.append(info(p))
    return sorted(out, key=lambda r: r["name"].lower())


def is_project(path):
    return any(os.path.isfile(os.path.join(path, f)) for f in ("build.gradle", "build.gradle.kts"))


def info(path):
    m = util.read_dict(os.path.join(path, "src", "main", "resources", "fabric.mod.json"))
    props = props_of(path)
    mc = props.get("minecraft_version")
    if not mc:
        dep = m.get("depends")
        mc = str(dep.get("minecraft", "")) if isinstance(dep, dict) else ""
    name = m.get("name") if isinstance(m.get("name"), str) else os.path.basename(path)
    return {"path": path, "name": name, "id": m.get("id") or "", "mc": mc.strip("~>=^ ")}


def props_of(path):
    out = {}
    try:
        with open(os.path.join(path, "gradle.properties"), encoding="utf-8") as f:
            for line in f:
                k, eq, v = line.partition("=")
                if eq and not k.lstrip().startswith("#"):
                    out[k.strip()] = v.strip()
    except (OSError, UnicodeDecodeError):
        pass
    return out


def add_existing(path):
    if not is_project(path):
        raise ValueError("Essa pasta não tem um projeto de mod (falta o build.gradle).")
    known = [p for p in util.read_json(LIST, []) or [] if isinstance(p, str)]
    if path not in known:
        util.write_json(LIST, known + [path])


def versions():
    """Versões do Minecraft que o modelo sabe fazer (26.1 em diante: código sem embaralhar)."""
    try:
        data = util.cached_json("https://meta.fabricmc.net/v2/versions/game", "fabric_game.json")
        got = [v["version"] for v in data if v.get("stable") and
               re.fullmatch(r"(2[6-9]|[3-9]\d)\.\d+(\.\d+)?", v["version"])]
        return got or list(KNOWN)
    except Exception:
        return list(KNOWN)


def pick_versions(mc):
    if mc in KNOWN:
        return KNOWN[mc]
    loaders = util.cached_json("https://meta.fabricmc.net/v2/versions/loader", "fabric_loader.json")
    loader = next(v["version"] for v in loaders if v.get("stable"))
    api = modrinth.best_version("fabric-api", mc, "fabric")
    if not api:
        raise ValueError(f"Ainda não existe Fabric API para o Minecraft {mc}.")
    return {"loader": loader, "api": api["version_number"]}


def create(name, author, mc, folder=None):
    """Projeto novo, pronto para compilar. Devolve a pasta."""
    mid = slug(name)
    if len(mid) < 2:
        raise ValueError("O nome precisa ter pelo menos duas letras.")
    who = slug(author, "") or "meumod"
    pkg = f"{who + '_' if who in RESERVED else who}.{mid + '_' if mid in RESERVED else mid}"
    cls = camel(mid) + ("Mod" if not mid.endswith("mod") else "")
    path = os.path.join(folder or ROOT, mid)
    if os.path.exists(path):
        raise ValueError(f"Já existe um projeto na pasta {mid}.")
    v = pick_versions(mc)
    res = f"src/main/resources/"
    files = {
        "build.gradle": BUILD % {"loom": LOOM, "java": JAVA},
        "settings.gradle": SETTINGS % mid,
        "gradle.properties": "org.gradle.jvmargs=-Xmx1500M\norg.gradle.daemon.idletimeout=300000\n\n"
                             f"minecraft_version={mc}\nloader_version={v['loader']}\n"
                             f"fabric_api_version={v['api']}\n\nmod_version=1.0.0\n"
                             f"maven_group={pkg}\narchives_name={mid}\n",
        ".gitignore": ".gradle/\nbuild/\nrun/\n",
        f"src/main/java/{pkg.replace('.', '/')}/{cls}.java":
            MAIN % {"pkg": pkg, "cls": cls, "id": mid, "mark": MARK},
        res + "fabric.mod.json": json.dumps({
            "schemaVersion": 1, "id": mid, "version": "${version}", "name": name,
            "description": "", "authors": [author] if author else [], "license": "MIT",
            "icon": f"assets/{mid}/icon.png", "environment": "*",
            "entrypoints": {"main": [f"{pkg}.{cls}"]}, "mixins": [f"{mid}.mixins.json"],
            "depends": {"fabricloader": f">={v['loader']}", "minecraft": f"~{mc}",
                        "java": f">={JAVA}", "fabric-api": "*"}}, indent=2, ensure_ascii=False),
        res + f"{mid}.mixins.json": json.dumps({
            "required": True, "package": f"{pkg}.mixin", "compatibilityLevel": f"JAVA_{JAVA}",
            "mixins": [], "injectors": {"defaultRequire": 1}}, indent=2),
        res + f"assets/{mid}/lang/en_us.json": "{}", res + f"assets/{mid}/lang/pt_br.json": "{}"}
    for rel, text in files.items():
        _write(os.path.join(path, *rel.split("/")), text)
    _write(os.path.join(path, *res.split("/"), "assets", mid, "icon.png"), _texture(mid, 128))
    src = util.resource("assets", "modding")
    os.makedirs(os.path.join(path, "gradle", "wrapper"), exist_ok=True)
    for f in ("gradlew", "gradlew.bat"):
        shutil.copy(os.path.join(src, f), path)
    for f in ("gradle-wrapper.jar", "gradle-wrapper.properties"):
        shutil.copy(os.path.join(src, f), os.path.join(path, "gradle", "wrapper"))
    if util.os_name() != "windows":
        os.chmod(os.path.join(path, "gradlew"), 0o755)
    return path


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def _texture(seed, size=16):
    """Desenho 16x16 provisório, simétrico e sempre igual para o mesmo nome."""
    n = zlib.crc32(seed.encode())
    base = [90 + (n >> s & 127) for s in (0, 8, 16)]
    im = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(8):
            v = zlib.crc32(f"{seed}{x // 2},{y // 2}".encode())
            k = .55 + (v % 100) / 160 + (.08 if (x + y) % 2 else 0)
            c = tuple(min(255, int(b * k)) for b in base) + (255,)
            im.putpixel((x, y), c)
            im.putpixel((15 - x, y), c)
    out = io.BytesIO()
    im.resize((size, size), Image.NEAREST).save(out, "PNG")
    return out.getvalue()


# ------------------------------------------------------------------ coisas prontas
def main_class(path):
    """(arquivo, pacote, classe) da classe principal do mod."""
    m = util.read_dict(os.path.join(path, "src", "main", "resources", "fabric.mod.json"))
    ents = m.get("entrypoints")
    e = (ents.get("main") if isinstance(ents, dict) else None) or [None]
    full = e[0].get("value") if isinstance(e[0], dict) else e[0]
    if not isinstance(full, str) or "." not in full:
        raise ValueError("Não achei a classe principal no fabric.mod.json.")
    pkg, cls = full.rsplit(".", 1)
    f = os.path.join(path, "src", "main", "java", *full.split(".")) + ".java"
    if not os.path.isfile(f):
        raise ValueError(f"Não achei o arquivo da classe principal ({cls}.java).")
    return f, pkg, cls


def add(path, kind, title):
    """Cria um item, bloco, comando... já ligado ao mod. Devolve o arquivo Java novo."""
    main, pkg, cls = main_class(path)
    with open(main, encoding="utf-8") as f:
        code = f.read()
    if MARK not in code or "Identifier id(String" not in code:
        raise ValueError(f"Este projeto não foi criado pelo launcher (ou a marca '{MARK}' saiu da "
                         "classe principal), então não sei onde ligar a coisa nova.")
    name = slug(title)
    if len(name) < 2:
        raise ValueError("O nome precisa ter pelo menos duas letras.")
    title = re.sub(r'["\\\n]', "", title).strip()
    mid = info(path)["id"]
    new = camel(name) + {"item": "Item", "block": "Block", "command": "Command", "tick": "Tick",
                         "mixin": "Mixin"}[kind]
    folder = os.path.dirname(main)
    if kind == "mixin":
        folder = os.path.join(folder, "mixin")
    dest = os.path.join(folder, new + ".java")
    if os.path.exists(dest):
        raise ValueError(f"{new}.java já existe.")
    res = os.path.join(path, "src", "main", "resources")
    _write(dest, KINDS[kind][1] % {"pkg": pkg, "cls": cls, "new": new, "name": name,
                                   "title": title})
    if kind == "mixin":
        conf = os.path.join(res, f"{mid}.mixins.json")
        d = util.read_dict(conf)
        d.setdefault("mixins", []).append(new)
        _write(conf, json.dumps(d, indent=2, ensure_ascii=False))
        return dest
    _write(main, code.replace(MARK, f"{new}.init();\n        {MARK}", 1))
    if kind in ("item", "block"):
        a = os.path.join(res, "assets", mid)
        j = lambda *p, d: _write(os.path.join(*p), json.dumps(d, indent=2, ensure_ascii=False))
        model = f"{mid}:{kind}/{name}"
        j(a, "items", name + ".json", d={"model": {"type": "minecraft:model", "model": model}})
        _write(os.path.join(a, "textures", kind, name + ".png"), _texture(name))
        if kind == "item":
            j(a, "models", "item", name + ".json", d={"parent": "minecraft:item/generated",
                                                      "textures": {"layer0": model}})
        else:
            j(a, "models", "block", name + ".json", d={"parent": "minecraft:block/cube_all",
                                                       "textures": {"all": model}})
            j(a, "blockstates", name + ".json", d={"variants": {"": {"model": model}}})
            j(res, "data", mid, "loot_table", "blocks", name + ".json", d={
                "type": "minecraft:block", "pools": [{
                    "condition": {"type": "minecraft:survives_explosion"},
                    "entries": [{"type": "minecraft:item", "name": f"{mid}:{name}"}], "rolls": 1}]})
        for lang in ("en_us", "pt_br"):
            p = os.path.join(a, "lang", lang + ".json")
            d = util.read_dict(p)
            d[f"{kind}.{mid}.{name}"] = title
            j(p, d=d)
    return dest


# ------------------------------------------------------------------ Java e Gradle
def find_jdk():
    """Pasta de um JDK (com compilador) novo o bastante, ou None."""
    exe = "javac.exe" if util.os_name() == "windows" else "javac"
    home, env = os.path.expanduser("~"), os.environ.get
    pats = [env("JAVA_HOME") or "", os.path.join(home, ".jdks", "*"),
            os.path.join(home, ".gradle", "jdks", "*"),
            os.path.join(home, ".gradle", "jdks", "*", "*")]
    for base in (env("ProgramFiles"), os.path.join(env("LOCALAPPDATA") or home, "Programs")):
        if base:
            for v in ("Java", "Eclipse Adoptium", "Microsoft", "Zulu", "BellSoft",
                      "Amazon Corretto"):
                pats.append(os.path.join(base, v, "*"))
    pats += ["/usr/lib/jvm/*", "/Library/Java/JavaVirtualMachines/*/Contents/Home"]
    best = None
    for pat in pats:
        for d in glob.glob(pat) if pat else ():
            if not os.path.isfile(os.path.join(d, "bin", exe)):
                continue
            try:
                with open(os.path.join(d, "release"), encoding="utf-8", errors="replace") as f:
                    m = re.search(r'JAVA_VERSION="(\d+)', f.read())
            except OSError:
                continue
            v = int(m[1]) if m else 0
            # o mais perto do pedido: Java novo demais às vezes ainda não é aceito pelo Gradle
            if v >= JAVA and (best is None or v < best[0]):
                best = (v, d)
    return best and best[1]


class Build:
    """Um comando do Gradle rodando; on_line(texto) e on_end(código) vêm de outra thread."""

    def __init__(self, path, args, on_line, on_end):
        jdk = find_jdk()
        if not jdk:
            raise ValueError(f"Falta o JDK {JAVA} (o Java que compila).")
        env = dict(os.environ, JAVA_HOME=jdk)
        win = util.os_name() == "windows"
        tmp = os.path.join(util.CACHE, "gradle-tmp")
        if win and tmp.isascii() and len(tmp) < 85:
            # em alguns PCs o Java não consegue abrir conexões internas na pasta temporária
            os.makedirs(tmp, exist_ok=True)
            opt = "-Djdk.net.unixdomain.tmpdir=" + tmp.replace("\\", "/")
            env["JAVA_TOOL_OPTIONS"] = f'"{opt}"' if " " in opt else opt
        script = os.path.join(path, "gradlew.bat" if win else "gradlew")
        if not os.path.isfile(script):
            raise ValueError("Este projeto não tem o gradlew.")
        cmd = ["cmd", "/d", "/c", script] if win else ["sh", script]
        self.proc = subprocess.Popen(
            cmd + args + ["--console=plain"], cwd=path, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=not win,
            creationflags=0x08000000 if win else 0)
        self.stopped = False

        def pump():
            for raw in self.proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip()
                if not line.startswith(("Picked up JAVA_TOOL", "WARNING:")):
                    on_line(line)
            on_end(self.proc.wait())
        threading.Thread(target=pump, daemon=True).start()

    def stop(self):
        self.stopped = True
        if self.proc.poll() is not None:
            return
        if util.os_name() == "windows":
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=0x08000000)
        else:
            import signal
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except OSError:
                pass


HINTS = (("cannot find symbol", "nome que não existe: falta um import ou está escrito errado"),
         ("';' expected", "faltou um ponto e vírgula"),
         ("reached end of file while parsing", "faltou fechar uma chave }"),
         ("incompatible types", "o valor é de um tipo diferente do que se espera ali"),
         ("package .* does not exist", "import de um pacote que não existe"),
         ("class, interface, enum, or record expected", "há uma chave } a mais ou código solto"),
         ("unreported exception", "essa chamada pode dar erro: ponha dentro de try/catch"),
         ("might not have been initialized", "variável usada antes de receber um valor"),
         ("missing return statement", "falta um return no fim do método"),
         ("already defined", "esse nome já foi usado no mesmo lugar"))


def error_of(line):
    """(arquivo, linha, erro, dica) de uma linha do compilador, ou None."""
    m = re.match(r"(?:e: )?(.+?\.java):(\d+): error: (.+)", line.strip())
    if not m:
        return None
    hint = next((h for pat, h in HINTS if re.search(pat, m[3])), "")
    return m[1], int(m[2]), m[3], hint


def built_jar(path):
    jars = [p for p in glob.glob(os.path.join(glob.escape(path), "build", "libs", "*.jar"))
            if not re.search(r"-(sources|dev|javadoc)\.jar$", p)]
    return max(jars, key=os.path.getmtime) if jars else None


def put_in(path, instance):
    """Põe o mod compilado na instância, no lugar da versão anterior (que vai para a lixeira)."""
    jar = built_jar(path)
    if not jar:
        raise ValueError("Compile o mod primeiro.")
    mid = mm.read_jar(jar).get("id")
    folder = instances.mods_dir(instance)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, os.path.basename(jar))
    for m in mm.list_mods(folder):
        if (mid and m.get("id") == mid) or m["path"] == dest:
            util.to_trash(m["path"], "mods")
    shutil.copy(jar, dest)
    return dest


def files(path):
    """[(rel, é pasta)] do que interessa editar."""
    skip = {".gradle", "build", "run", ".git", ".idea", ".vscode", "bin", "out"}
    out = []
    for root, dirs, names in os.walk(path):
        dirs[:] = sorted(d for d in dirs if not (d in skip and root == path) and d != ".git")
        rel = os.path.relpath(root, path)
        if rel != ".":
            out.append((rel, True))
        for n in sorted(names):
            if not n.startswith("gradlew") and not n.startswith("gradle-wrapper"):
                out.append((n if rel == "." else os.path.join(rel, n), False))
        if len(out) > 6000:
            break
    return out
