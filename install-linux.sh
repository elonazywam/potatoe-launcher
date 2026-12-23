#!/usr/bin/env bash
# Instaluje / aktualizuje Potato Launcher w ~/.local/opt/PotatoeLauncher, odświeża ikony i skrót w menu.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/opt/PotatoeLauncher"
ICONS="$HOME/.local/share/icons/hicolor"
DESK="$HOME/.local/share/applications"

mkdir -p "$APP" "$DESK"
# pliki programu (venv zostaje nietknięty)
if [ "$SRC" != "$APP" ]; then
  for f in "$SRC"/*.py "$SRC"/requirements.txt "$SRC"/README.md; do cp -f "$f" "$APP/"; done
  rm -rf "$APP/assets" && cp -r "$SRC/assets" "$APP/assets"
fi
rm -f "$APP/test_core.py" "$APP/smoke_test.py" "$APP/test_v41.py"
# stara ikona (pomarańczowa elipsa) używana przez wcześniejsze skróty - podmiana na logo Potato Client
cp -f "$SRC/assets/icons/256x256.png" "$APP/icon.png" 2>/dev/null || cp -f "$APP/assets/icons/256x256.png" "$APP/icon.png"

# środowisko Pythona
cd "$APP"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if .venv/bin/python -m pip --version >/dev/null 2>&1; then
  .venv/bin/python -m pip install -q -r requirements.txt
else
  UV="$(ls .venv-old/bin/uv .venv/bin/uv 2>/dev/null | head -1 || true)"
  [ -z "$UV" ] && UV="$(command -v uv || true)"
  if [ -n "$UV" ]; then
    "$UV" pip install -q --python .venv/bin/python -r requirements.txt
  else
    .venv/bin/python -m ensurepip --upgrade
    .venv/bin/python -m pip install -q -r requirements.txt
  fi
fi
if ! .venv/bin/python -c "import tkinter" 2>/dev/null; then
  echo "UWAGA: brak tkinter w tym środowisku (patrz instrukcja z uv w czacie)."
fi

# ikony w motywie hicolor (nazwa: potatoe-launcher) + odświeżenie cache
for n in 16 24 32 48 64 128 256 512; do
  mkdir -p "$ICONS/${n}x${n}/apps"
  cp -f "$APP/assets/icons/${n}x${n}.png" "$ICONS/${n}x${n}/apps/potatoe-launcher.png"
done

cat > "$DESK/potatoe-launcher.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.0
Name=Potatoe Launcher
GenericName=Launcher Minecrafta
Comment=Launcher Minecrafta (Fabric, Forge, NeoForge, Quilt)
Exec=$APP/.venv/bin/python $APP/launcher.py
Path=$APP
Icon=potatoe-launcher
Terminal=false
Categories=Game;
StartupNotify=true
StartupWMClass=Potatoe-launcher
DESKTOP
chmod +x "$DESK/potatoe-launcher.desktop"

touch "$ICONS"
gtk-update-icon-cache -f -t "$ICONS" >/dev/null 2>&1 || true
update-desktop-database "$DESK" >/dev/null 2>&1 || true
xdg-icon-resource forceupdate >/dev/null 2>&1 || true

# skrót na pulpicie (ikona z absolutną ścieżką, oznaczony jako zaufany) + poprawka starych skrótów
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESKTOP_DIR" ]; then
  for old in "$DESKTOP_DIR"/*.desktop; do
    [ -f "$old" ] && grep -q "PotatoeLauncher\|potatoe-launcher" "$old" && sed -i "s|^Icon=.*|Icon=$APP/icon.png|" "$old"
  done
  sed "s|^Icon=.*|Icon=$APP/icon.png|" "$DESK/potatoe-launcher.desktop" > "$DESKTOP_DIR/Potatoe Launcher.desktop"
  chmod +x "$DESKTOP_DIR/Potatoe Launcher.desktop"
  gio set "$DESKTOP_DIR/Potatoe Launcher.desktop" metadata::trusted true >/dev/null 2>&1 || true
fi

# dane: stary katalog ~/.potatoe-launcher zostanie sam przeniesiony do ~/.potato-launcher przy starcie
echo "Gotowe. Uruchamiam launcher..."
nohup "$APP/.venv/bin/python" "$APP/launcher.py" >/dev/null 2>&1 &
