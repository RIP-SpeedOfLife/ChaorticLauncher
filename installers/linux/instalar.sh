#!/usr/bin/env bash
# Instalador do Chaortic Launcher para Linux (só para o seu usuário).
# Funciona em qualquer distro:
#   - usa o Python da distro se ele já tiver Tkinter e venv;
#   - se faltar, oferece o comando do gerenciador de pacotes da sua distro (apt, dnf, pacman,
#     zypper, apk, xbps, eopkg, emerge, swupd, urpmi, slackpkg);
#   - ou, sem sudo nenhum, baixa um Python portátil só para o launcher (x86_64 e ARM64 com
#     glibc). É o caminho usado em distros imutáveis (Fedora Silverblue/Kinoite, SteamOS,
#     Bazzite, openSUSE Aeon/MicroOS, Vanilla OS, Endless OS...).
# Uso:  bash instalar.sh                 -> instala / atualiza
#       bash instalar.sh --portatil      -> força o Python portátil (sem sudo)
#       chaortic-launcher --desinstalar  -> remove (pergunta antes de apagar os mundos)
set -euo pipefail

APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/chaortic-launcher-app"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/chaortic-launcher"
BIN_DIR="$HOME/.local/bin"
DESK_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Python portátil (python-build-standalone, Tk 8.6) com hash conferido
PBS_TAG="20251217"
PBS_VER="3.12.12"
PBS_X64="e065aa467072547dfcc1ebc58d5302b02e89e40bfc972e179d2bfce204e03450"
PBS_ARM="b66b26e16c5ab7546b0868b4c79ab671bdc7346d4954beebf96ab33ebbfa47b1"

echo "== Chaortic Launcher - instalador Linux =="

ID_LIKE_ALL=""
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  ID_LIKE_ALL="$(. /etc/os-release; echo "${ID:-} ${ID_LIKE:-} ${VARIANT_ID:-}")"
  echo "Sistema: $(. /etc/os-release; echo "${PRETTY_NAME:-$ID}") ($(uname -m))"
fi

is_immutable() {
  [ -e /run/ostree-booted ] && return 0                   # Silverblue, Kinoite, Bazzite, Aeon...
  case " $ID_LIKE_ALL " in *" steamos "*|*" vanilla "*|*" endless "*) return 0 ;; esac
  command -v transactional-update >/dev/null 2>&1 && return 0   # openSUSE MicroOS/Aeon
  return 1
}

is_musl() { ldd --version 2>&1 | grep -qi musl; }

python_ok() {   # $1 = python
  "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null &&
  "$1" -c 'import tkinter, venv, ensurepip' 2>/dev/null
}

pkg_cmd() {
  if   command -v apt-get  >/dev/null; then echo "sudo apt-get install -y python3 python3-tk python3-venv"
  elif command -v dnf      >/dev/null; then echo "sudo dnf install -y python3 python3-tkinter"
  elif command -v yum      >/dev/null; then echo "sudo yum install -y python3 python3-tkinter"
  elif command -v pacman   >/dev/null; then echo "sudo pacman -S --needed python tk"
  elif command -v zypper   >/dev/null; then echo "sudo zypper install -y python3 python3-tk"
  elif command -v apk      >/dev/null; then echo "sudo apk add python3 python3-tkinter py3-pip"
  elif command -v xbps-install >/dev/null; then echo "sudo xbps-install -Sy python3 python3-tkinter"
  elif command -v eopkg    >/dev/null; then echo "sudo eopkg install -y python3 python3-tkinter"
  elif command -v emerge   >/dev/null; then echo "sudo USE=tk emerge --ask=n --oneshot dev-lang/python"
  elif command -v swupd    >/dev/null; then echo "sudo swupd bundle-add python3-basic python-extras"
  elif command -v urpmi    >/dev/null; then echo "sudo urpmi --auto python3 tkinter3"
  elif command -v slackpkg >/dev/null; then echo "sudo slackpkg install python3 tk tcl"
  else echo ""; fi
}

portable_python() {
  local arch want file url tmp
  arch="$(uname -m)"
  case "$arch" in
    x86_64|amd64)  want="$PBS_X64"; file="cpython-$PBS_VER+$PBS_TAG-x86_64-unknown-linux-gnu-install_only.tar.gz" ;;
    aarch64|arm64) want="$PBS_ARM"; file="cpython-$PBS_VER+$PBS_TAG-aarch64-unknown-linux-gnu-install_only.tar.gz" ;;
    *) echo "Sem Python portátil para $arch. Instale Python 3 com Tkinter pela sua distro."; exit 1 ;;
  esac
  if is_musl; then
    echo "Este sistema usa musl (ex.: Alpine, Void musl): o Python portátil não roda aqui."
    echo "Instale pelo gerenciador: $(pkg_cmd)"; exit 1
  fi
  if [ -x "$APP_DIR/python/bin/python3" ] && python_ok "$APP_DIR/python/bin/python3"; then
    PY="$APP_DIR/python/bin/python3"; return
  fi
  url="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/${file/+/%2B}"
  tmp="$(mktemp -d)"
  echo "Baixando Python portátil ($PBS_VER, ~30 MB)..."
  if command -v curl >/dev/null; then curl -fL --progress-bar -o "$tmp/py.tgz" "$url"
  elif command -v wget >/dev/null; then wget -q --show-progress -O "$tmp/py.tgz" "$url"
  else echo "Preciso de curl ou wget para baixar."; exit 1; fi
  if [ "$(sha256sum "$tmp/py.tgz" | cut -d' ' -f1)" != "$want" ]; then
    echo "O download veio diferente do esperado (hash não bate). Parando por segurança."
    rm -rf "$tmp"; exit 1
  fi
  mkdir -p "$APP_DIR"
  rm -rf "$APP_DIR/python"
  tar -xzf "$tmp/py.tgz" -C "$APP_DIR"            # cria $APP_DIR/python
  rm -rf "$tmp"
  PY="$APP_DIR/python/bin/python3"
}

# NixOS não roda programas baixados prontos: usa o Python e o Java do próprio Nix
if [ -e /etc/NIXOS ]; then
  echo "NixOS detectado. Rode o launcher assim (de dentro desta pasta):"
  echo "  nix-shell -p 'python3.withPackages (ps: [ ps.tkinter ps.customtkinter ps.pillow ])' jdk21 \\"
  echo "    --run 'CHAORTIC_JAVA=\$(command -v java) python3 main.py'"
  exit 0
fi

# 1) Escolhe o Python
PY=""
MODE="sistema"
if [ "${1:-}" = "--portatil" ] || is_immutable; then
  is_immutable && echo "Distro imutável detectada: vou usar um Python só do launcher (sem sudo)."
  MODE="portatil"
elif command -v python3 >/dev/null 2>&1 && python_ok python3; then
  PY="python3"
else
  cmd="$(pkg_cmd)"
  echo "O Python da sua distro está sem Tkinter/venv (ou não existe)."
  if [ -n "$cmd" ]; then
    echo "  1) Instalar pelo sistema:  $cmd"
    echo "  2) Baixar um Python só para o launcher (sem sudo)"
    read -r -p "Escolha [1/2] (padrão 2): " r || r=""
    if [ "$r" = "1" ]; then
      $cmd
      if command -v python3 >/dev/null && python_ok python3; then PY="python3"
      else echo "Ainda falta algo no Python do sistema; vou usar o portátil."; MODE="portatil"; fi
    else
      MODE="portatil"
    fi
  else
    MODE="portatil"
  fi
fi
[ "$MODE" = "portatil" ] && portable_python

# 2) Copia o programa e instala os componentes
echo "Copiando o launcher para $APP_DIR ..."
mkdir -p "$APP_DIR" "$DATA_DIR" "$BIN_DIR" "$DESK_DIR"
rm -rf "$APP_DIR/core" "$APP_DIR/ui" "$APP_DIR/assets"
cp -r "$HERE/core" "$HERE/ui" "$HERE/assets" "$HERE/main.py" "$HERE/requirements.txt" "$APP_DIR/"
echo "Instalando componentes (customtkinter, pillow)... pode levar 1 minuto"
if [ "$MODE" = "portatil" ]; then
  RUN_PY="$APP_DIR/python/bin/python3"           # Python só do launcher: instala direto nele
  rm -rf "$APP_DIR/venv"
else
  "$PY" -m venv "$APP_DIR/venv"
  RUN_PY="$APP_DIR/venv/bin/python"
fi
"$RUN_PY" -m pip install --quiet --upgrade pip
"$RUN_PY" -m pip install --quiet -r "$APP_DIR/requirements.txt"

# 3) Java: a Mojang só tem Java para Linux x86_64 com glibc. Em ARM/musl o launcher usa o da distro.
if [ "$(uname -m)" != "x86_64" ] || is_musl; then
  echo
  echo "Aviso: neste sistema o Minecraft usa o Java da distro (OpenJDK 21; e 8/17 para versões antigas)."
  echo "Ex.: sudo apt install openjdk-21-jre  |  sudo apk add openjdk21-jre  |  sudo pacman -S jre21-openjdk"
fi

# 4) Comando "chaortic-launcher" e atalho no menu de aplicativos
cat > "$BIN_DIR/chaortic-launcher" <<EOF
#!/usr/bin/env bash
export CHAORTIC_DATA="$DATA_DIR/dados"
cd "$APP_DIR"
exec "$RUN_PY" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/chaortic-launcher"

cat > "$DESK_DIR/chaortic-launcher.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Chaortic Launcher
Comment=Minecraft launcher
Comment[pt_BR]=Launcher de Minecraft - caos e luz em cada bloco
Comment[es]=Launcher de Minecraft
Exec=$BIN_DIR/chaortic-launcher
Icon=$APP_DIR/assets/icon.png
Terminal=false
Categories=Game;
EOF
chmod +x "$DESK_DIR/chaortic-launcher.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$DESK_DIR" 2>/dev/null || true

echo
echo "Pronto! Abra o \"Chaortic Launcher\" pelo menu de aplicativos"
echo "ou rode:  $BIN_DIR/chaortic-launcher"
echo "Para desinstalar:  $BIN_DIR/chaortic-launcher --desinstalar"
