"""Paczki: .mrpack (Modrinth), shadery i paczki zasobów - trafiają do właściwych folderów profilu."""
import hashlib
import json
import shutil
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import core
import net

LOADER_KEYS = {"fabric-loader": "Fabric", "quilt-loader": "Quilt", "forge": "Forge", "neoforge": "NeoForge"}


def classify_zip(path) -> str:
    """'shader', 'resourcepack' albo 'unknown' (po zawartości archiwum)."""
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
    except zipfile.BadZipFile:
        return "unknown"
    if any(n.startswith("shaders/") for n in names):
        return "shader"
    if "pack.mcmeta" in names or any(n.startswith("assets/") for n in names):
        return "resourcepack"
    return "unknown"


def pack_dir(iid: str, kind: str) -> Path:
    d = core.game_dir(iid) / ("shaderpacks" if kind == "shader" else "resourcepacks")
    d.mkdir(parents=True, exist_ok=True)
    return d


def add_pack(iid: str, src, kind: str) -> str:
    dst = pack_dir(iid, kind) / Path(src).name
    shutil.copy2(src, dst)
    return dst.name


def list_packs(iid: str):
    out = []
    for kind in ("shader", "resourcepack"):
        for p in sorted(pack_dir(iid, kind).iterdir()):
            if p.name.startswith("."):
                continue
            out.append({"kind": kind, "file": p.name, "size": p.stat().st_size if p.is_file() else 0})
    return out


def remove_pack(iid: str, kind: str, filename: str) -> None:
    p = pack_dir(iid, kind) / filename
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink(missing_ok=True)


def _safe(base: Path, rel: str) -> Path:
    dest = (base / rel).resolve()
    if not str(dest).startswith(str(base.resolve())) or Path(rel).is_absolute():
        raise ValueError(f"Niebezpieczna ścieżka w paczce: {rel}")
    return dest


def read_mrpack(path) -> dict:
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("modrinth.index.json").decode("utf-8-sig"))


def import_mrpack(path, progress=None) -> dict:
    """Tworzy nowy profil z paczki .mrpack: pobiera mody/pliki i rozpakowuje overrides. Zwraca instancję."""
    index = read_mrpack(path)
    deps = index.get("dependencies", {})
    mc = deps.get("minecraft")
    if not mc:
        raise ValueError("Paczka nie podaje wersji Minecrafta.")
    loader = next((name for key, name in LOADER_KEYS.items() if key in deps), "Vanilla")
    inst = core.create_instance(index.get("name") or Path(path).stem, mc, loader)
    gdir = core.game_dir(inst["id"])
    files = [f for f in index.get("files", []) if (f.get("env") or {}).get("client") != "unsupported"]
    total = len(files)
    state = {"done": 0}

    def fetch(f):
        dest = _safe(gdir, f["path"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        last = None
        for url in f.get("downloads", []):
            try:
                data = net.get_bytes(url, timeout=120)
                h = f.get("hashes", {})
                if h.get("sha512") and hashlib.sha512(data).hexdigest() != h["sha512"]:
                    raise RuntimeError("zła suma kontrolna")
                if h.get("sha1") and not h.get("sha512") and hashlib.sha1(data).hexdigest() != h["sha1"]:  # noqa: S324
                    raise RuntimeError("zła suma kontrolna")
                dest.write_bytes(data)
                return
            except Exception as e:  # noqa: BLE001
                last = e
        raise RuntimeError(f"Nie udało się pobrać {f['path']}: {last}")

    def job(f):
        fetch(f)
        state["done"] += 1
        if progress:
            progress(state["done"], total, f["path"])

    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(job, files))
    with zipfile.ZipFile(path) as z:
        for prefix in ("overrides/", "client-overrides/"):
            for n in z.namelist():
                if n.startswith(prefix) and not n.endswith("/"):
                    dest = _safe(gdir, n[len(prefix):])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(n))
    return inst
