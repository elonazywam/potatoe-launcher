# Potatoe Launcher 4.1

Launcher Minecrafta (Ubuntu + Windows), tryb offline (sam nick). Loadery: Vanilla, Fabric, Forge, NeoForge, Quilt.

## Szybki start na Ubuntu
    cd ~/Pobrane && unzip -o PotatoeLauncher4_1.zip && bash PotatoeLauncher/install-linux.sh
Skrypt instaluje program w ~/.local/opt/PotatoeLauncher, ikony (hicolor), skrót w menu i na pulpicie, odświeża cache ikon
i uruchamia launcher. Wymaga Pythona z Tk (python3-tk albo Python z `uv`).

## Uruchomienie ręczne
    python3 -m venv .venv && source .venv/bin/activate     # Windows: py -m venv .venv ; .venv\Scripts\activate
    pip install -r requirements.txt
    python launcher.py

## Dane
Linux: ~/.potato-launcher, Windows: %APPDATA%\.potato-launcher (stary ~/.potatoe-launcher jest przenoszony sam).
Folder można zmienić zmienną POTATO_LAUNCHER_HOME. Cały katalog można skopiować na inny komputer.

## Najważniejsze funkcje
- Kilka profili uruchomionych jednocześnie (osobne Graj/Stop, logi z prefiksem profilu).
- Modrinth: mody, shadery, paczki zasobów, paczki modów; wszystkie projekty (filtr zgodności do wyłączenia), sortowanie, "Pokaż więcej".
- Dodawanie plików (przycisk lub przeciągnięcie): .jar, .mrpack (nowy profil), .zip (shader / paczka zasobów) - zawsze okno "Gdzie dodać?".
- Automatyczne biblioteki (Fabric API, Architectury, Cloth Config...) po dodaniu moda i przed startem gry.
- "Aktualizuj mody" jednym kliknięciem (stare pliki trafiają do mods-backup).
- Java Eclipse Temurin 8/17/21 pobierana do folderu launchera (Adoptium API), wybór wg wersji gry.
- Linux: sesja Auto / X11 / Wayland oraz przełączniki DRI_PRIME, __GL_THREADED_OPTIMIZATIONS, NVIDIA PRIME, mesa_glthread, vblank_mode.
- Skiny: podgląd 3D obracany myszką, pobieranie po nicku.
- Aktualizacje z GitHub Releases (Ustawienia: wlasciciel/repozytorium).

## Budowanie paczek
- Ubuntu .deb:   bash packaging/build-deb.sh        -> dist/potato-launcher_<wersja>_<arch>.deb
- Ubuntu AppImage: bash packaging/build-appimage.sh -> dist/PotatoeLauncher-<wersja>-<arch>.AppImage
- Windows exe + instalator: powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1 (instalator wymaga Inno Setup)
- Automatycznie: wypchnij repozytorium na GitHub i tag `v4.1.0` - workflow .github/workflows/release.yml zbuduje wszystko
  i utworzy Release (razem z PotatoeLauncher-src.zip używanym do automatycznej aktualizacji instalacji z Pythona).
