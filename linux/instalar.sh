#!/usr/bin/env bash
# Instalador do Chaortic Launcher para Linux (só para o seu usuário, sem sudo para o launcher).
# Uso:  bash instalar.sh            -> instala / atualiza
#       chaortic-launcher --desinstalar   -> remove (pergunta antes de apagar os mundos)
set -euo pipefail

APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/chaortic-launcher-app"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/chaortic-launcher"
BIN_DIR="$HOME/.local/bin"
DESK_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "== Chaortic Launcher - instalador Linux =="

# 1) Python 3.9+ com Tkinter e venv
need_pkgs=""
if ! command -v python3 >/dev/null 2>&1; then
  need_pkgs="python3"
elif ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
  echo "Seu Python é muito antigo (precisa 3.9 ou mais novo)."; exit 1
fi
if [ -z "$need_pkgs" ]; then
  python3 -c 'import tkinter' 2>/dev/null || need_pkgs="$need_pkgs tk"
  python3 -c 'import venv, ensurepip' 2>/dev/null || need_pkgs="$need_pkgs venv"
fi
if [ -n "$need_pkgs" ]; then
  if   command -v apt-get >/dev/null; then cmd="sudo apt-get install -y python3 python3-tk python3-venv"
  elif command -v dnf     >/dev/null; then cmd="sudo dnf install -y python3 python3-tkinter"
  elif command -v pacman  >/dev/null; then cmd="sudo pacman -S --needed python tk"
  elif command -v zypper  >/dev/null; then cmd="sudo zypper install -y python3 python3-tk"
  else cmd=""; fi
  echo "Faltam componentes do sistema:$need_pkgs"
  if [ -z "$cmd" ]; then echo "Instale Python 3 com Tkinter e venv pelo gerenciador da sua distro."; exit 1; fi
  echo "Comando para instalar: $cmd"
  read -r -p "Rodar agora? (vai pedir a sua senha do sudo) [s/N] " r
  case "$r" in s|S|sim|SIM) $cmd ;; *) echo "Rode o comando acima e depois este instalador de novo."; exit 1 ;; esac
fi

# 2) Copia o programa e cria um ambiente Python só dele
echo "Copiando o launcher para $APP_DIR ..."
mkdir -p "$APP_DIR" "$DATA_DIR" "$BIN_DIR" "$DESK_DIR"
rm -rf "$APP_DIR/core" "$APP_DIR/assets"
cp -r "$HERE/core" "$HERE/assets" "$HERE/main.py" "$HERE/requirements.txt" "$APP_DIR/"
echo "Instalando componentes (customtkinter, pillow)... pode levar 1 minuto"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/python" -m pip install --quiet --upgrade pip
"$APP_DIR/venv/bin/python" -m pip install --quiet -r "$APP_DIR/requirements.txt"

# 3) Comando "chaortic-launcher" e atalho no menu de aplicativos
cat > "$BIN_DIR/chaortic-launcher" <<EOF
#!/usr/bin/env bash
export CHAORTIC_DATA="$DATA_DIR/dados"
cd "$APP_DIR"
exec "$APP_DIR/venv/bin/python" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/chaortic-launcher"

cat > "$DESK_DIR/chaortic-launcher.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Chaortic Launcher
Comment=Launcher de Minecraft - caos e luz em cada bloco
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
