#!/usr/bin/env bash
# Instalador do Chaortic Launcher para macOS (Apple Silicon M1/M2/M3/M4 e Intel).
# Instala só para o seu usuário, sem senha de administrador:
#   - um Python só do launcher (com Tkinter) em ~/Library/Application Support/Chaortic Launcher App
#   - o app "Chaortic Launcher" em ~/Applications (aparece no Launchpad e no Spotlight)
# Uso: clique com o botão direito em instalar.command → Abrir   (ou: bash instalar.command)
set -euo pipefail

APP_DIR="$HOME/Library/Application Support/Chaortic Launcher App"
DATA_DIR="$HOME/Library/Application Support/Chaortic Launcher/dados"
BUNDLE="$HOME/Applications/Chaortic Launcher.app"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Python portátil (python-build-standalone, Tk 8.6 nativo do Mac) com hash conferido
PBS_TAG="20251217"
PBS_VER="3.12.12"
PBS_ARM="127ccc1cbc164592c4460c92ce8b4b61da31b0eaa4dc28946f76ef2b9d274d76"
PBS_X64="4deed4e744a8be424bc991bec2aa24373b30807a73659f5741a4352e58487b7c"

echo "== Chaortic Launcher - instalador macOS =="
echo "macOS $(sw_vers -productVersion 2>/dev/null || echo '?') ($(uname -m))"

# 1) Python só do launcher
case "$(uname -m)" in
  arm64)  want="$PBS_ARM"; file="cpython-$PBS_VER+$PBS_TAG-aarch64-apple-darwin-install_only.tar.gz" ;;
  x86_64) want="$PBS_X64"; file="cpython-$PBS_VER+$PBS_TAG-x86_64-apple-darwin-install_only.tar.gz" ;;
  *) echo "Processador não suportado: $(uname -m)"; exit 1 ;;
esac
PY="$APP_DIR/python/bin/python3"
mkdir -p "$APP_DIR" "$DATA_DIR" "$HOME/Applications"
if [ -x "$PY" ] && "$PY" -c 'import tkinter' 2>/dev/null; then
  echo "Python do launcher já instalado."
else
  url="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/${file/+/%2B}"
  tmp="$(mktemp -d)"
  echo "Baixando Python ($PBS_VER, ~20 MB)..."
  curl -fL --progress-bar -o "$tmp/py.tgz" "$url"
  if [ "$(shasum -a 256 "$tmp/py.tgz" | cut -d' ' -f1)" != "$want" ]; then
    echo "O download veio diferente do esperado (hash não bate). Parando por segurança."
    rm -rf "$tmp"; exit 1
  fi
  rm -rf "$APP_DIR/python"
  tar -xzf "$tmp/py.tgz" -C "$APP_DIR"          # cria $APP_DIR/python
  rm -rf "$tmp"
fi

# 2) Código do launcher + componentes
echo "Copiando o launcher..."
rm -rf "$APP_DIR/core" "$APP_DIR/ui" "$APP_DIR/assets"
cp -R "$HERE/core" "$HERE/ui" "$HERE/assets" "$HERE/main.py" "$HERE/requirements.txt" "$APP_DIR/"
echo "Instalando componentes (customtkinter, pillow)... pode levar 1 minuto"
"$PY" -m pip install --quiet --disable-pip-version-check -r "$APP_DIR/requirements.txt"

# 3) O app em ~/Applications
echo "Criando o app em ~/Applications..."
rm -rf "$BUNDLE"
mkdir -p "$BUNDLE/Contents/MacOS" "$BUNDLE/Contents/Resources"
cp "$APP_DIR/assets/icon.icns" "$BUNDLE/Contents/Resources/icon.icns" 2>/dev/null || true
VER="$("$PY" -c 'import sys; sys.path.insert(0, sys.argv[1]); from core import util; print(util.APP_VERSION)' "$APP_DIR" 2>/dev/null || echo 1.0)"
cat > "$BUNDLE/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Chaortic Launcher</string>
  <key>CFBundleDisplayName</key><string>Chaortic Launcher</string>
  <key>CFBundleIdentifier</key><string>io.github.rip-speedoflife.chaorticlauncher</string>
  <key>CFBundleVersion</key><string>$VER</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>chaortic-launcher</string>
  <key>CFBundleIconFile</key><string>icon.icns</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.games</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSMinimumSystemVersion</key><string>10.13</string>
</dict></plist>
EOF
cat > "$BUNDLE/Contents/MacOS/chaortic-launcher" <<EOF
#!/bin/bash
export CHAORTIC_DATA="$DATA_DIR"
cd "$APP_DIR"
exec "$PY" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BUNDLE/Contents/MacOS/chaortic-launcher"
touch "$BUNDLE"

echo
echo "Pronto! O \"Chaortic Launcher\" está em ~/Applications (procure no Launchpad ou no Spotlight)."
echo "Para desinstalar: abra o launcher → Configurações → Desinstalar, ou rode:"
echo "  \"$BUNDLE/Contents/MacOS/chaortic-launcher\" --desinstalar"
if [ "${1:-}" != "--sem-abrir" ]; then
  open "$BUNDLE" || true
fi
