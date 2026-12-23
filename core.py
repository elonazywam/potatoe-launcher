"""Logika launchera bez interfejsu: ścieżki, konfiguracja, instancje, mody, skin, instalacja i start gry."""
import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from PIL import Image

import net

APP_NAME = "PotatoeLauncher"
APP_VERSION = "4.1.0"
INSTALL_LOCK = threading.Lock()   # jedna instalacja gry naraz (można za to grać w kilka profili)
DEFAULT_VERSION = "1.21.4"
PACK_NAME = "PotatoeSkin.zip"
PACK_FORMAT = 46  # Minecraft 1.21.4

LOADERS = ["Vanilla", "Fabric", "Forge", "NeoForge", "Quilt"]
LOADER_IDS = {"Vanilla": None, "Fabric": "fabric", "Forge": "forge", "NeoForge": "neoforge", "Quilt": "quilt"}


# ---------- ścieżki i konfiguracja globalna ----------

def asset(name: str) -> Path:
    """Ścieżka do pliku z folderu assets (działa też w paczce PyInstallera)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / name


def _legacy_dirs():
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return [base / "PotatoeLauncher"]
    return [Path.home() / ".potatoe-launcher"]


def data_dir() -> Path:
    """Przenośny katalog danych: ~/.potato-launcher (Linux) albo %APPDATA%\\.potato-launcher (Windows).
    Można go nadpisać zmienną POTATO_LAUNCHER_HOME. Stary katalog (.potatoe-launcher) jest przenoszony raz, automatycznie."""
    env = os.environ.get("POTATO_LAUNCHER_HOME")
    if env:
        d = Path(env).expanduser()
    elif sys.platform.startswith("win"):
        d = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / ".potato-launcher"
    else:
        d = Path.home() / ".potato-launcher"
    if not d.exists() and not env:
        for old in _legacy_dirs():
            if old.exists():
                _migrate(old, d)
                break
    d.mkdir(parents=True, exist_ok=True)
    return d


def _migrate(old: Path, new: Path) -> None:
    """Przenosi dane ze starego katalogu i poprawia zapisane w konfiguracji ścieżki."""
    try:
        shutil.move(str(old), str(new))
    except OSError:
        return
    cfg = new / "config.json"
    try:
        text = cfg.read_text(encoding="utf-8")
        for a, b in ((str(old), str(new)), (json.dumps(str(old))[1:-1], json.dumps(str(new))[1:-1])):
            text = text.replace(a, b)
        cfg.write_text(text, encoding="utf-8")
    except OSError:
        pass


def mc_dir() -> Path:
    """Wspólny katalog z grą (wersje, biblioteki, assety, Java). Światy i mody są w instancjach."""
    d = data_dir() / "minecraft"
    d.mkdir(parents=True, exist_ok=True)
    return d


DEFAULT_CONFIG = {
    "nick": "Gracz",
    "selected": "",
    "ram": 4,
    "java": "",          # puste = Java dołączona do gry
    "width": 0,          # 0 = domyślna rozdzielczość okna
    "height": 0,
    "jvm_args": "",
    "slim": False,
    "skin_path": "",
    "skin_active": False,
    "accounts": [],
    "servers": [],
    "show_panel": True,
    "java_source": "temurin",   # temurin = pobierz Javę Eclipse Temurin do folderu launchera; mojang = Java dołączona do gry
    "auto_deps": True,          # przed startem dociągaj brakujące biblioteki modów (Fabric API, Architectury...)
    "gfx_session": "auto",      # Linux: auto / x11 / wayland
    "env_flags": [],            # Linux: włączone przełączniki zmiennych środowiskowych
    "env_custom": "",           # Linux: własne zmienne KEY=VALUE
    "update_repo": "",          # GitHub: wlasciciel/repozytorium z wydaniami launchera
    "auto_update": True,
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        cfg.update(json.loads((data_dir() / "config.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    (data_dir() / "config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def valid_nick(nick: str) -> bool:
    return 3 <= len(nick) <= 16 and all(c.isalnum() and c.isascii() or c == "_" for c in nick)


def offline_uuid(name: str) -> str:
    """UUID jak w trybie offline Minecrafta (OfflinePlayer:<nick>)."""
    h = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    x = bytes(h).hex()
    return f"{x[:8]}-{x[8:12]}-{x[12:16]}-{x[16:20]}-{x[20:]}"


# ---------- instancje (profile) ----------
# Każda instancja: instances/<id>/instance.json + instances/<id>/game/ (mods, config, saves, resourcepacks, options.txt)

def instances_root() -> Path:
    d = data_dir() / "instances"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "instancja"


def game_dir(iid: str) -> Path:
    d = instances_root() / iid / "game"
    d.mkdir(parents=True, exist_ok=True)
    return d


def mods_dir(iid: str) -> Path:
    d = game_dir(iid) / "mods"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_instance(iid: str):
    try:
        data = json.loads((instances_root() / iid / "instance.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    data["id"] = iid
    return data


def save_instance(inst: dict) -> None:
    data = {k: v for k, v in inst.items() if k != "id"}
    (instances_root() / inst["id"] / "instance.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def list_instances():
    out = []
    for p in instances_root().iterdir():
        if p.is_dir():
            inst = load_instance(p.name)
            if inst:
                out.append(inst)
    out.sort(key=lambda i: i.get("created", 0))
    return out


def create_instance(name: str, version: str, loader: str) -> dict:
    base = _slug(name)
    iid, n = base, 2
    while (instances_root() / iid).exists():
        iid = f"{base}-{n}"
        n += 1
    (instances_root() / iid).mkdir(parents=True)
    inst = {"id": iid, "name": name.strip(), "version": version, "loader": loader,
            "created": time.time(), "installed_id": "", "last_played": 0}
    save_instance(inst)
    game_dir(iid)
    mods_dir(iid)
    return inst


def delete_instance(iid: str) -> None:
    shutil.rmtree(instances_root() / iid, ignore_errors=True)


def ensure_default_instance() -> None:
    """Pierwsze uruchomienie: tworzy instancję Fabric 1.21.4 i przenosi dane ze starego, jednego folderu gry."""
    if list_instances():
        return
    inst = create_instance("Fabric 1.21.4", DEFAULT_VERSION, "Fabric")
    old = mc_dir()
    gd = game_dir(inst["id"])
    for item in ("mods", "config", "saves", "resourcepacks", "options.txt", "servers.dat"):
        src = old / item
        if src.exists():
            dst = gd / item
            try:
                if dst.is_dir():
                    for f in src.iterdir():
                        shutil.move(str(f), str(dst / f.name))
                    src.rmdir()
                elif not dst.exists():
                    shutil.move(str(src), str(dst))
            except OSError:
                pass


def ago(ts: float) -> str:
    if not ts:
        return "jeszcze nie grano"
    d = max(0, time.time() - ts)
    if d < 90:
        return "przed chwilą"
    if d < 3600:
        return f"{int(d // 60)} min temu"
    if d < 86400:
        return f"{int(d // 3600)} godz. temu"
    if d < 172800:
        return "wczoraj"
    return f"{int(d // 86400)} dni temu"


def touch_played(inst: dict) -> None:
    inst["last_played"] = time.time()
    save_instance(inst)


def recent_instances():
    """Instancje od ostatnio granej; nigdy niegrane na końcu (od najnowszej utworzonej)."""
    return sorted(list_instances(), key=lambda i: (i.get("last_played", 0), i.get("created", 0)), reverse=True)


def loader_label(inst: dict) -> str:
    return inst["loader"] if inst["loader"] != "Vanilla" else "Vanilla"


# ---------- mody ----------

def _clean(name: str) -> str:
    for suf in (".disabled", ".jar"):
        if name.endswith(suf):
            name = name[: -len(suf)]
    return name


def mod_info(path: Path) -> dict:
    """Czyta nazwę/wersję/opis z jara moda (Fabric, Quilt, Forge, NeoForge). Przy błędzie zwraca nazwę pliku."""
    info = {"name": _clean(path.name), "version": "", "desc": ""}
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                j = json.loads(z.read("fabric.mod.json").decode("utf-8-sig"))
                info["name"] = j.get("name") or j.get("id") or info["name"]
                info["version"] = str(j.get("version", ""))
                info["desc"] = j.get("description", "") or ""
            elif "quilt.mod.json" in names:
                j = json.loads(z.read("quilt.mod.json").decode("utf-8-sig"))
                ql = j.get("quilt_loader", {})
                md = ql.get("metadata", {})
                info["name"] = md.get("name") or ql.get("id") or info["name"]
                info["version"] = str(ql.get("version", ""))
                info["desc"] = md.get("description", "") or ""
            else:
                for toml in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                    if toml in names:
                        t = z.read(toml).decode("utf-8", "replace")
                        m = re.search(r'displayName\s*=\s*"([^"]+)"', t)
                        v = re.search(r'^\s*version\s*=\s*"([^"$]+)"', t, re.M)
                        d = re.search(r'description\s*=\s*(?:\'\'\'|""")?([^\'"\n]+)', t)
                        if m:
                            info["name"] = m.group(1)
                        if v:
                            info["version"] = v.group(1)
                        if d:
                            info["desc"] = d.group(1).strip()
                        break
    except Exception:  # noqa: BLE001
        pass
    if not isinstance(info["desc"], str):
        info["desc"] = ""
    info["desc"] = " ".join(info["desc"].split())
    return info


def count_mods(iid: str) -> int:
    return sum(1 for p in mods_dir(iid).iterdir() if p.name.endswith(".jar"))


def list_mods(iid: str):
    """Lista słowników: file, enabled, name, version, desc - posortowana po nazwie."""
    out = []
    for p in mods_dir(iid).iterdir():
        if p.name.endswith(".jar") or p.name.endswith(".jar.disabled"):
            info = mod_info(p)
            info.update(file=p.name, enabled=p.name.endswith(".jar"))
            out.append(info)
    out.sort(key=lambda m: m["name"].lower())
    return out


def set_mod_enabled(iid: str, filename: str, enabled: bool) -> str:
    d = mods_dir(iid)
    src = d / filename
    if enabled and filename.endswith(".jar.disabled"):
        dst = d / filename[: -len(".disabled")]
    elif not enabled and filename.endswith(".jar"):
        dst = d / (filename + ".disabled")
    else:
        return filename
    src.rename(dst)
    return dst.name


def add_mod(iid: str, src_path: str) -> str:
    dst = mods_dir(iid) / Path(src_path).name
    shutil.copy2(src_path, dst)
    return dst.name


def backup_dir(iid: str) -> Path:
    return instances_root() / iid / "mods-backup"


def remove_mod(iid: str, filename: str) -> None:
    (mods_dir(iid) / filename).unlink(missing_ok=True)


# ---------- skin ----------

def _legacy_to_64(img: Image.Image) -> Image.Image:
    """Skin 64x32 (stary format) -> 64x64: lewa ręka i noga to odbicie prawych."""
    out = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    out.paste(img, (0, 0))

    def mirror_limb(src, dst):
        # (x, y, szer., wys.) ścian względem początku kończyny; ściana docelowa <- ściana źródłowa
        faces = {
            (4, 0, 4, 4): (4, 0, 4, 4),      # góra
            (8, 0, 4, 4): (8, 0, 4, 4),      # dół
            (0, 4, 4, 12): (8, 4, 4, 12),    # prawy bok <- lewy bok
            (4, 4, 4, 12): (4, 4, 4, 12),    # przód
            (8, 4, 4, 12): (0, 4, 4, 12),    # lewy bok <- prawy bok
            (12, 4, 4, 12): (12, 4, 4, 12),  # tył
        }
        for d, s in faces.items():
            box = (src[0] + s[0], src[1] + s[1], src[0] + s[0] + s[2], src[1] + s[1] + s[3])
            piece = img.crop(box).transpose(Image.FLIP_LEFT_RIGHT)
            out.paste(piece, (dst[0] + d[0], dst[1] + d[1]))

    mirror_limb((0, 16), (16, 48))   # noga
    mirror_limb((40, 16), (32, 48))  # ręka
    return out


def load_skin(path: str) -> Image.Image:
    """Wczytuje skin i zwraca go jako 64x64 RGBA. Rzuca ValueError, gdy plik nie jest skinem."""
    try:
        img = Image.open(path).convert("RGBA")
    except Exception as e:  # noqa: BLE001
        raise ValueError("Nie mogę otworzyć tego pliku jako obrazka.") from e
    if img.size == (64, 32):
        return _legacy_to_64(img)
    if img.size == (64, 64):
        return img
    raise ValueError(f"Skin musi mieć 64x64 lub 64x32 piksele (ten ma {img.width}x{img.height}).")


def render_preview(skin: Image.Image, slim: bool = False, back: bool = False, scale: int = 10) -> Image.Image:
    """Płaski podgląd postaci z przodu albo z tyłu (z warstwą nakładek)."""
    canvas = Image.new("RGBA", (16, 32), (0, 0, 0, 0))
    aw = 3 if slim else 4

    def put(box, x, y, w=None):
        piece = skin.crop(box)
        if w is not None:
            piece = piece.crop((0, 0, w, piece.height))
        canvas.alpha_composite(piece, (x, y))

    def layer(base, over, x, y, w=None):
        put(base, x, y, w)
        put(over, x, y, w)

    if not back:
        layer((8, 8, 16, 16), (40, 8, 48, 16), 4, 0)                   # głowa
        layer((20, 20, 28, 32), (20, 36, 28, 48), 4, 8)                # tułów
        layer((4, 20, 8, 32), (4, 36, 8, 48), 4, 20)                   # prawa noga
        layer((20, 52, 24, 64), (4, 52, 8, 64), 8, 20)                 # lewa noga
        r_x = 4 - aw
        layer((44, 20, 44 + aw, 32), (44, 36, 44 + aw, 48), r_x, 8)    # prawa ręka
        layer((36, 52, 36 + aw, 64), (52, 52, 52 + aw, 64), 12, 8)     # lewa ręka
    else:
        layer((24, 8, 32, 16), (56, 8, 64, 16), 4, 0)
        layer((32, 20, 40, 32), (32, 36, 40, 48), 4, 8)
        layer((12, 20, 16, 32), (12, 36, 16, 48), 8, 20)               # prawa noga (z tyłu po prawej)
        layer((28, 52, 32, 64), (12, 52, 16, 64), 4, 20)               # lewa noga
        layer((52 - 0, 20, 52 + aw, 32), (52, 36, 52 + aw, 48), 12, 8)  # prawa ręka
        # tył lewej ręki zaczyna się w x=44 (wide) - dla slim ma 3 piksele
        layer((44, 52, 44 + aw, 64), (60, 52, 60 + aw, 64), 4 - aw, 8)
    return canvas.resize((16 * scale, 32 * scale), Image.NEAREST)


DEFAULT_SKIN_NAMES = ["alex", "ari", "efe", "kai", "makena", "noor", "steve", "sunny", "zuri"]


def skins_dir() -> Path:
    d = data_dir() / "skins"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_skin_by_name(name: str):
    """Pobiera publiczny skin konta premium po nicku (API Mojanga). Zwraca (ścieżka pliku, czy wąskie ręce)."""
    if not re.fullmatch(r"[A-Za-z0-9_]{1,16}", name):
        raise ValueError("Nieprawidłowy nick (litery, cyfry, _ - do 16 znaków).")
    try:
        prof = net.get_json("https://api.mojang.com/users/profiles/minecraft/" + name)
        uid = prof["id"]
    except Exception as e:  # noqa: BLE001
        raise ValueError("Nie znaleziono takiego gracza (działa tylko dla kont premium) albo brak internetu.") from e
    try:
        full = net.get_json(f"https://sessionserver.mojang.com/session/minecraft/profile/{uid}")
        tex = next(p for p in full["properties"] if p["name"] == "textures")
        skin = json.loads(base64.b64decode(tex["value"]))["textures"]["SKIN"]
        png = net.get_bytes(skin["url"])
    except Exception as e:  # noqa: BLE001
        raise ValueError("Nie udało się pobrać skina (serwer Mojanga ogranicza zapytania - spróbuj za chwilę).") from e
    slim = (skin.get("metadata") or {}).get("model") == "slim"
    out = skins_dir() / f"{full.get('name', name)}.png"
    out.write_bytes(png)
    load_skin(str(out))  # sprawdza, że to poprawny skin
    return out, slim


def head_image(skin: Image.Image, size: int = 32) -> Image.Image:
    """Głowa postaci (twarz + nakładka) do ikonek."""
    face = skin.crop((8, 8, 16, 16)).copy()
    face.alpha_composite(skin.crop((40, 8, 48, 16)))
    return face.resize((size, size), Image.NEAREST)


def default_skin() -> Image.Image:
    """Prosty, własny skin domyślny (gdy użytkownik nie wybrał żadnego)."""
    sk = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    skin_c, hair, shirt, pants, shoe, eye = (214, 160, 120, 255), (70, 44, 28, 255), (52, 152, 168, 255), (60, 60, 130, 255), (70, 70, 70, 255), (40, 60, 150, 255)

    def fill(box, col):
        sk.paste(col, box)
    # głowa: przód, tył, boki, góra
    for box in ((8, 8, 16, 16), (0, 8, 8, 16), (16, 8, 24, 16), (24, 8, 32, 16), (8, 0, 16, 8), (16, 0, 24, 8)):
        fill(box, skin_c)
    fill((8, 8, 16, 10), hair); fill((24, 8, 32, 16), hair); fill((8, 0, 24, 8), hair)
    fill((9, 11, 11, 12), eye); fill((13, 11, 15, 12), eye); fill((10, 14, 14, 15), (150, 90, 70, 255))
    fill((20, 20, 28, 32), shirt); fill((32, 20, 40, 32), shirt)                  # tułów przód/tył
    fill((44, 20, 48, 32), skin_c); fill((52, 20, 56, 32), skin_c); fill((36, 52, 40, 64), skin_c); fill((44, 52, 48, 64), skin_c)
    fill((44, 20, 48, 24), shirt); fill((36, 52, 40, 56), shirt)
    fill((4, 20, 8, 32), pants); fill((12, 20, 16, 32), pants); fill((20, 52, 24, 64), pants); fill((28, 52, 32, 64), pants)
    fill((4, 30, 8, 32), shoe); fill((20, 62, 24, 64), shoe)
    return sk


def _png_bytes(img: Image.Image) -> bytes:
    import io
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _edit_resource_packs(gdir: Path, add: bool) -> None:
    """Dodaje/usuwa naszą paczkę z listy włączonych paczek w options.txt danej instancji."""
    pack_id = "file/" + PACK_NAME
    path = gdir / "options.txt"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    found = False
    for i, line in enumerate(lines):
        if line.startswith("resourcePacks:"):
            found = True
            try:
                packs = json.loads(line[len("resourcePacks:"):])
            except ValueError:
                packs = ["vanilla"]
            packs = [p for p in packs if p != pack_id]
            if add:
                packs.append(pack_id)
            lines[i] = "resourcePacks:" + json.dumps(packs, separators=(",", ":"))
    if not found and add:
        lines.append('resourcePacks:["vanilla","' + pack_id + '"]')
    if lines or path.exists():
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply_skin_to(gdir: Path, data: bytes) -> None:
    rp = gdir / "resourcepacks"
    rp.mkdir(parents=True, exist_ok=True)
    meta = {"pack": {"pack_format": PACK_FORMAT, "description": "Potatoe Launcher - własny skin"}}
    with zipfile.ZipFile(rp / PACK_NAME, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("pack.mcmeta", json.dumps(meta))
        for model in ("wide", "slim"):
            for name in DEFAULT_SKIN_NAMES:
                z.writestr(f"assets/minecraft/textures/entity/player/{model}/{name}.png", data)
    _edit_resource_packs(gdir, True)


def apply_skin(skin_path: str) -> None:
    """Buduje paczkę zasobów z Twoim skinem we WSZYSTKICH instancjach (widzisz go tylko Ty, w grze offline)."""
    data = _png_bytes(load_skin(skin_path))
    for inst in list_instances():
        apply_skin_to(game_dir(inst["id"]), data)


def remove_skin() -> None:
    for inst in list_instances():
        gd = game_dir(inst["id"])
        (gd / "resourcepacks" / PACK_NAME).unlink(missing_ok=True)
        _edit_resource_packs(gd, False)


# ---------- instalacja i uruchamianie gry ----------

def _vkey(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def sort_versions(ids):
    """Unikalne wersje od najnowszej do najstarszej (1.21.4, 1.21.3, 1.21.1, 1.21, 1.20.6 ...)."""
    return sorted(set(ids), key=_vkey, reverse=True)


def fetch_versions():
    """Lista wydań (release) z serwerów Mojanga, posortowana malejąco. Domyślna wersja jest zawsze na liście."""
    try:
        import minecraft_launcher_lib as mll
        ids = [v["id"] for v in mll.utils.get_version_list() if v["type"] == "release"]
    except Exception:  # noqa: BLE001
        ids = list(FALLBACK_VERSIONS)
    return sort_versions(ids + [DEFAULT_VERSION])


def loader_supported(loader: str, version: str):
    """True/False - czy loader obsługuje daną wersję gry; None - nie da się sprawdzić (np. brak internetu)."""
    lid = LOADER_IDS.get(loader)
    if lid is None:
        return True
    try:
        import minecraft_launcher_lib as mll
        return bool(mll.mod_loader.get_mod_loader(lid).is_minecraft_version_supported(version))
    except Exception:  # noqa: BLE001
        return None


def _version_json(version_id: str) -> Path:
    return mc_dir() / "versions" / version_id / f"{version_id}.json"


def _java_path(vanilla_version: str):
    import minecraft_launcher_lib as mll
    try:
        vj = json.loads(_version_json(vanilla_version).read_text(encoding="utf-8"))
        comp = vj["javaVersion"]["component"]
        p = mll.runtime.get_executable_path(comp, str(mc_dir()))
        return p if p and Path(p).exists() else None
    except Exception:  # noqa: BLE001
        return None


def required_java(version: str) -> int:
    """Wersja Javy wymagana przez grę (z pliku wersji, a gdy go nie ma - z numeru wersji)."""
    try:
        vj = json.loads(_version_json(version).read_text(encoding="utf-8"))
        return int(vj["javaVersion"]["majorVersion"])
    except Exception:  # noqa: BLE001
        pass
    nums = [int(x) for x in re.findall(r"\d+", version)[:3]] + [0, 0, 0]
    if nums[0] == 1 and nums[1] <= 16:
        return 8
    if nums[0] == 1 and (nums[1] < 20 or (nums[1] == 20 and nums[2] < 5)):
        return 17
    return 21


def java_root() -> Path:
    return data_dir() / "java"


def resolve_java(inst: dict, cfg: dict, callback: dict | None = None):
    """Wybiera Javę: własna ścieżka z ustawień > Temurin pobrany do folderu launchera > Java dołączona do gry."""
    custom = (cfg.get("java") or "").strip()
    if custom and Path(custom).exists():
        return custom
    if cfg.get("java_source", "temurin") == "temurin":
        import javainst
        try:
            return javainst.ensure(javainst.map_major(required_java(inst["version"])), java_root(), callback)
        except Exception as e:  # noqa: BLE001
            say = (callback or {}).get("setStatus")
            if say:
                say(f"Nie udało się pobrać Javy Temurin ({str(e)[:60]}), używam Javy z gry...")
    return _java_path(inst["version"])


def install(inst: dict, callback: dict, java_setting="") -> str:
    """Instaluje grę i loader (tylko raz - potem używa zapamiętanej instalacji). Zwraca id wersji do uruchomienia.
    java_setting: ścieżka do javy albo cały słownik konfiguracji."""
    cfg = java_setting if isinstance(java_setting, dict) else {"java": java_setting, "java_source": "mojang"}
    with INSTALL_LOCK:
        return _install(inst, callback, cfg)


def _install(inst: dict, callback: dict, cfg: dict) -> str:
    d = str(mc_dir())
    version = inst["version"]
    cached = inst.get("installed_id") or ""
    if cached and _version_json(cached).exists() and _version_json(version).exists():
        return cached
    import minecraft_launcher_lib as mll
    mll.install.install_minecraft_version(version, d, callback=callback)
    lid = LOADER_IDS.get(inst["loader"])
    if lid is None:
        vid = version
    else:
        java = resolve_java(inst, cfg, callback)
        vid = mll.mod_loader.get_mod_loader(lid).install(version, d, callback=callback, java=java)
    inst["installed_id"] = vid
    save_instance(inst)
    return vid


# ---------- Linux: grafika (Wayland / X11) i zmienne środowiskowe ----------

ENV_FLAGS = [
    ("prime", "DRI_PRIME=1 - dedykowana karta graficzna (Mesa: AMD/Intel)", {"DRI_PRIME": "1"}),
    ("nvprime", "NVIDIA PRIME - __NV_PRIME_RENDER_OFFLOAD=1", {"__NV_PRIME_RENDER_OFFLOAD": "1",
                                                              "__GLX_VENDOR_LIBRARY_NAME": "nvidia"}),
    ("glthreaded", "__GL_THREADED_OPTIMIZATIONS=1 - wielowątkowy OpenGL (NVIDIA)", {"__GL_THREADED_OPTIMIZATIONS": "1"}),
    ("mesathread", "mesa_glthread=true - wielowątkowy OpenGL (Mesa)", {"mesa_glthread": "true"}),
    ("novsync", "vblank_mode=0 - wyłącz VSync w Mesa", {"vblank_mode": "0"}),
]
GFX_SESSIONS = {"auto": "Automatycznie", "x11": "X11 (XWayland)", "wayland": "Wayland (natywnie)"}
_GLFW_PATHS = ["/usr/lib/x86_64-linux-gnu/libglfw.so.3", "/usr/lib/aarch64-linux-gnu/libglfw.so.3",
               "/usr/lib64/libglfw.so.3", "/usr/lib/libglfw.so.3"]


def wayland_glfw_lib():
    return next((p for p in _GLFW_PATHS if Path(p).exists()), None)


def session_type() -> str:
    return "Wayland" if os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland" else "X11"


def game_env(cfg: dict):
    """Zwraca (słownik środowiska dla gry, dodatkowe argumenty JVM). Na Windowsie nic nie zmienia."""
    env = dict(os.environ)
    jvm = []
    if sys.platform.startswith("win") or sys.platform == "darwin":
        return env, jvm
    flags = set(cfg.get("env_flags") or [])
    for key, _label, vars_ in ENV_FLAGS:
        if key in flags:
            env.update(vars_)
    for tok in shlex.split(cfg.get("env_custom", "") or ""):
        k, sep, v = tok.partition("=")
        if sep and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
            env[k] = v
    mode = cfg.get("gfx_session", "auto")
    if mode == "x11":
        env.pop("WAYLAND_DISPLAY", None)
        env["XDG_SESSION_TYPE"] = "x11"
        env["GDK_BACKEND"] = "x11"
    elif mode == "wayland":
        lib = wayland_glfw_lib()
        if lib:
            jvm.append(f"-Dorg.lwjgl.glfw.libname={lib}")
    return env, jvm


def fix_classpath(cmd):
    """Pilnuje separatora classpath: ':' na Linuksie, ';' na Windowsie (mll robi to samo, to dodatkowe zabezpieczenie)."""
    out = list(cmd)
    for i, a in enumerate(out[:-1]):
        if a in ("-cp", "-classpath") and os.pathsep == ":":
            out[i + 1] = out[i + 1].replace(";", ":")
    return out


def build_command(inst: dict, version_id: str, nick: str, cfg: dict, server: str = ""):
    import minecraft_launcher_lib as mll
    ram = int(cfg["ram"])
    jvm = [f"-Xmx{ram}G", f"-Xms{min(ram, 2)}G"]
    jvm += game_env(cfg)[1]
    if cfg.get("jvm_args", "").strip():
        jvm += shlex.split(cfg["jvm_args"], posix=not sys.platform.startswith("win"))
    options = {
        "username": nick,
        "uuid": offline_uuid(nick),
        "token": "",
        "launcherName": APP_NAME,
        "launcherVersion": APP_VERSION,
        "gameDirectory": str(game_dir(inst["id"])),
        "jvmArguments": jvm,
    }
    java = (cfg.get("java") or "").strip()
    if not (java and Path(java).exists()):
        java = _java_path(inst["version"])
    if java:
        options["executablePath"] = java
    if int(cfg.get("width", 0)) > 0 and int(cfg.get("height", 0)) > 0:
        options["customResolution"] = True
        options["resolutionWidth"] = str(int(cfg["width"]))
        options["resolutionHeight"] = str(int(cfg["height"]))
    cmd = fix_classpath(mll.command.get_minecraft_command(version_id, str(mc_dir()), options))
    if server:
        cmd += quickplay_args(inst["version"], server)
    return cmd


def quickplay_args(version: str, server: str):
    """Argumenty gry, które od razu łączą z serwerem (1.20+: quickPlayMultiplayer, starsze: --server/--port)."""
    try:
        v = tuple(int(x) for x in version.split(".")[:2])
    except ValueError:
        v = (1, 21)
    if v >= (1, 20):
        return ["--quickPlayMultiplayer", server]
    host, _, port = server.partition(":")
    return ["--server", host, "--port", port or "25565"]


def start_game(command, cwd, env=None):
    kwargs = {"cwd": str(cwd), "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
              "text": True, "encoding": "utf-8", "errors": "replace"}
    if env is not None:
        kwargs["env"] = env
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(command, **kwargs)


# ---------- status serwera (Server List Ping) ----------

def _varint(n: int) -> bytes:
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | 0x80 if n else b])
        if not n:
            return out


def _read_varint(sock) -> int:
    n = shift = 0
    while True:
        b = sock.recv(1)
        if not b:
            raise OSError("połączenie zamknięte")
        n |= (b[0] & 0x7F) << shift
        shift += 7
        if not b[0] & 0x80:
            return n
        if shift > 35:
            raise OSError("zły varint")


def _recv_exact(sock, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(min(4096, n - len(buf)))
        if not chunk:
            raise OSError("połączenie zamknięte")
        buf += chunk
    return buf


def ping_server(address: str, timeout: float = 3.0) -> dict:
    """Sprawdza serwer protokołem Server List Ping. Zwraca {'online': bool, 'players', 'max', 'latency', 'version'}."""
    host, _, port_s = address.strip().partition(":")
    port = int(port_s) if port_s.isdigit() else 25565
    try:
        t0 = time.time()
        sock = socket.create_connection((host, port), timeout=timeout)
        latency = int((time.time() - t0) * 1000)
        with sock:
            sock.settimeout(timeout)
            hs = b"\x00" + _varint(765) + _varint(len(host.encode())) + host.encode() + struct.pack(">H", port) + _varint(1)
            sock.sendall(_varint(len(hs)) + hs + b"\x01\x00")
            _read_varint(sock)                       # długość pakietu
            if _read_varint(sock) != 0:              # id pakietu
                raise OSError("zła odpowiedź")
            data = json.loads(_recv_exact(sock, _read_varint(sock)).decode("utf-8", "replace"))
        pl = data.get("players", {})
        return {"online": True, "players": pl.get("online", 0), "max": pl.get("max", 0),
                "latency": latency, "version": (data.get("version") or {}).get("name", "")}
    except Exception:  # noqa: BLE001
        return {"online": False}


FALLBACK_VERSIONS = ["1.21.4", "1.21.3", "1.21.1", "1.21", "1.20.6", "1.20.4", "1.20.2", "1.20.1", "1.19.4",
                     "1.18.2", "1.17.1", "1.16.5", "1.12.2", "1.8.9"]
