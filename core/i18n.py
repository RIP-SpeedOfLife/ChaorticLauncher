"""Idiomas do launcher: português (original), English e español.

O código continua escrito em português; a tradução acontece na hora de MOSTRAR o texto:
install() intercepta o texto que vai para os widgets do Tk (rótulos, botões, menus, títulos,
caixas de mensagem, cabeçalhos de tabela, placeholders). Assim os valores que o código usa por
dentro (ex.: o item escolhido num menu) não mudam e nada quebra.

As traduções ficam em core/lang/*.txt, em blocos de 3 linhas (pt / en / es) separados por
uma linha em branco. Textos com partes variáveis usam {0}, {1}... no lugar de cada parte.
Para achar textos novos ainda sem tradução: py -3 tools/i18n_extrair.py
"""
import locale
import os
import re
import sys

from . import util

LANGS = {"pt": "Português", "en": "English", "es": "Español"}
_COL = {"pt": 0, "en": 1, "es": 2}

LANG = "pt"
_exact = {}          # texto pt -> tradução
_patterns = []       # (regex compilada, modelo traduzido)
_by_prefix = {}      # 3 primeiras letras -> [(regex, modelo)]
_cache = {}
_installed = False


def system_lang() -> str:
    """Idioma do sistema (pt/en/es); qualquer outro vira inglês."""
    code = ""
    try:
        if util.os_name() == "windows":
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            code = locale.windows_locale.get(lcid, "")
        else:
            code = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or \
                os.environ.get("LANG") or ""
            if not code and util.os_name() == "osx":
                import subprocess
                code = subprocess.run(["defaults", "read", "-g", "AppleLocale"],
                                      capture_output=True, text=True).stdout.strip()
        if not code:
            code = (locale.getlocale()[0] or "")
    except Exception:
        pass
    code = code.lower()
    if code.startswith(("pt", "portuguese")):
        return "pt"
    if code.startswith(("es", "spanish")):
        return "es"
    return "en"


def configured_lang() -> str:
    s = util.read_dict(os.path.join(util.DATA, "settings.json"))
    v = s.get("language") or "auto"
    return system_lang() if v == "auto" else (v if v in LANGS else "pt")


def _strings_files():
    d = util.resource("core", "lang")
    try:
        return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".txt")]
    except OSError:
        return []


def _unescape(s):
    return s.replace("\\n", "\n").replace("\\t", "\t")


def _template_regex(tpl):
    parts = re.split(r"(\{\d+\})", tpl)
    rx = "".join("(.+?)" if re.fullmatch(r"\{\d+\}", p) else re.escape(p) for p in parts)
    return re.compile("^" + rx + "$", re.S)


def load(lang: str):
    global LANG
    LANG = lang if lang in LANGS else "pt"
    _exact.clear()
    _patterns.clear()
    _by_prefix.clear()
    _cache.clear()
    if LANG == "pt":
        return
    col = _COL[LANG]
    blocks = []
    for path in _strings_files():
        try:
            with open(path, encoding="utf-8") as f:
                blocks += f.read().replace("\r\n", "\n").split("\n\n")
        except OSError:
            pass
    for b in blocks:
        lines = [x for x in b.strip("\n").split("\n") if not x.startswith("#")]
        if len(lines) < 3 or not lines[0]:
            continue
        # espaços nas pontas não contam (editores apagam); tr() devolve os do original
        pt, tr = _unescape(lines[0]).strip(" "), _unescape(lines[col]).strip(" ")
        if not tr:
            continue
        if re.search(r"\{\d+\}", pt):
            rx = _template_regex(pt)
            item = (rx, tr)
            m = re.match(r"[^{]{3}", pt)
            if m:
                _by_prefix.setdefault(m.group(0), []).append(item)
            else:
                _patterns.append(item)
        else:
            _exact[pt] = tr


def _fill(rx, tpl, s):
    m = rx.match(s)
    if not m:
        return None
    g = [tr(x) for x in m.groups()]          # partes variáveis também podem ter tradução
    try:
        return tpl.format(*g)
    except (IndexError, KeyError, ValueError):
        return None


def tr(s):
    """Traduz um texto (ou devolve igual se não houver tradução)."""
    if LANG == "pt" or not isinstance(s, str) or not s or len(s) > 2000:
        return s
    hit = _cache.get(s)
    if hit is not None:
        return hit
    core = s.strip(" ")                              # menus completam com espaços
    out = _exact.get(core)
    if out is None and len(core) < 600:
        for rx, tpl in _by_prefix.get(core[:3], ()):
            out = _fill(rx, tpl, core)
            if out is not None:
                break
        else:
            for rx, tpl in _patterns:
                out = _fill(rx, tpl, core)
                if out is not None:
                    break
    if out is None and core:
        out = _composite(core)
    if out is None:
        out = s
    elif core != s:
        out = s[:len(s) - len(s.lstrip(" "))] + out + s[len(s.rstrip(" ")):]
    if len(_cache) > 5000:
        _cache.clear()
    _cache[s] = out
    return out


_ = tr

_PREFIX = re.compile(r"^([^\w(¿¡'\"]+?\s*)(\S.*)$", re.S)


def _composite(s):
    """Textos montados: 'ícone  texto', várias linhas, 'a  •  b'. Traduz cada pedaço."""
    if "\n" in s:
        parts = s.split("\n")
        outs = [tr(p) for p in parts]
        return "\n".join(outs) if outs != parts else None
    m = _PREFIX.match(s)
    if m and m.group(2) != s:
        t = tr(m.group(2))
        if t != m.group(2):
            return m.group(1) + t
    for sep in ("  •  ", " • ", " · ", " — "):
        if sep in s:
            parts = s.split(sep)
            outs = [tr(p) for p in parts]
            return sep.join(outs) if outs != parts else None
    return None



def _tr_opts(d, keys=("text", "label", "title", "message", "detail", "placeholder_text")):
    if not d:
        return d
    if any(k in d and isinstance(d[k], str) for k in keys):
        d = dict(d)
        for k in keys:
            if isinstance(d.get(k), str):
                d[k] = tr(d[k])
    return d


def install():
    """Liga a tradução nos widgets. Chamar uma vez, antes de criar a janela."""
    global _installed
    load(configured_lang())
    if _installed or LANG == "pt":
        return
    _installed = True
    import tkinter
    import tkinter.commondialog
    from tkinter import ttk

    base_init = tkinter.BaseWidget.__init__

    def BaseWidget_init(self, master, widgetName, cnf={}, kw={}, extra=()):
        base_init(self, master, widgetName, _tr_opts(cnf), _tr_opts(kw), extra)
    tkinter.BaseWidget.__init__ = BaseWidget_init

    misc_conf = tkinter.Misc._configure

    def _configure(self, cmd, cnf, kw):
        return misc_conf(self, cmd, _tr_opts(cnf), _tr_opts(kw))
    tkinter.Misc._configure = _configure

    menu_add = tkinter.Menu.add

    def Menu_add(self, itemType, cnf={}, **kw):
        return menu_add(self, itemType, _tr_opts(cnf), **_tr_opts(kw))
    tkinter.Menu.add = Menu_add

    menu_insert = tkinter.Menu.insert

    def Menu_insert(self, index, itemType, cnf={}, **kw):
        return menu_insert(self, index, itemType, _tr_opts(cnf), **_tr_opts(kw))
    tkinter.Menu.insert = Menu_insert

    wm_title = tkinter.Wm.wm_title

    def title(self, string=None):
        return wm_title(self, tr(string) if string else string)
    tkinter.Wm.wm_title = tkinter.Wm.title = title

    heading = ttk.Treeview.heading

    def Treeview_heading(self, column, option=None, **kw):
        return heading(self, column, option, **_tr_opts(kw))
    ttk.Treeview.heading = Treeview_heading

    text_insert = tkinter.Text.insert

    def Text_insert(self, index, chars, *args):
        if getattr(self, "_raw_text", False):      # editor ou log: o conteúdo não é do launcher
            return text_insert(self, index, chars, *args)
        return text_insert(self, index, tr(chars) if isinstance(chars, str) and len(chars) < 600
                           else chars, *args)
    tkinter.Text.insert = Text_insert

    dialog_show = tkinter.commondialog.Dialog.show

    def Dialog_show(self, **options):
        self.options = _tr_opts(self.options)
        return dialog_show(self, **_tr_opts(options))
    tkinter.commondialog.Dialog.show = Dialog_show

    try:   # placeholder do CTkEntry é escrito direto no Entry
        import customtkinter as ctk
        ent_init = ctk.CTkEntry.__init__

        def CTkEntry_init(self, *a, **kw):
            ent_init(self, *a, **_tr_opts(kw, ("placeholder_text",)))
        ctk.CTkEntry.__init__ = CTkEntry_init
    except Exception:
        pass


def raw(widget):
    """Marca uma caixa de texto (Text ou CTkTextbox) que mostra conteúdo de arquivos ou do jogo:
    nada ali é traduzido, senão a tradução seria gravada no arquivo."""
    getattr(widget, "_textbox", widget)._raw_text = True
    return widget


def set_language(code: str):
    """Salva a escolha ('auto', 'pt', 'en', 'es'). Vale ao abrir o launcher de novo."""
    path = os.path.join(util.DATA, "settings.json")
    s = util.read_dict(path)
    s["language"] = code
    util.write_json(path, s)


def restart():
    import subprocess
    frozen = getattr(sys, "frozen", False)
    args = [sys.executable] + ([] if frozen else [os.path.abspath(sys.argv[0])])
    env = dict(os.environ)
    if frozen:
        # .exe de arquivo único: sem isto a cópia nova reaproveita a pasta temporária (_MEI...)
        # da antiga, que é apagada quando a antiga fecha -> "base_library.zip" não encontrado.
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(args, close_fds=True, cwd=os.path.dirname(sys.executable) if frozen
                     else os.getcwd(), env=env)
