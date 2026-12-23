"""Modrinth (https://modrinth.com): wyszukiwanie, instalacja z zależnościami, aktualizacje i brakujące biblioteki."""
import hashlib
import json
import re
import urllib.error
import zipfile
from pathlib import Path

import net

API = "https://api.modrinth.com/v2"
LOADER_CATEGORIES = {"Fabric": ["fabric"], "Quilt": ["quilt", "fabric"], "Forge": ["forge"], "NeoForge": ["neoforge"]}
# nazwa w interfejsie -> typ projektu na Modrinth
PROJECT_TYPES = {"Mody": "mod", "Shadery": "shader", "Paczki zasobów": "resourcepack", "Paczki modów": "modpack"}
SORTS = {"Popularność": "downloads", "Trafność": "relevance", "Najnowsze": "newest",
         "Ostatnio aktualizowane": "updated", "Obserwowane": "follows"}
TYPE_DIRS = {"mod": "mods", "shader": "shaderpacks", "resourcepack": "resourcepacks"}


def supported(loader: str) -> bool:
    return loader in LOADER_CATEGORIES


def search(query: str, version: str, loader: str, limit: int = 20, offset: int = 0, ptype: str = "mod",
           index: str = "", strict: bool = True):
    """Zwraca (lista wyników, liczba wszystkich). strict=False pokazuje wszystkie projekty z Modrintha
    (bez filtra wersji gry i loadera)."""
    facets = [[f"project_type:{ptype}"]]
    if strict:
        if version:
            facets.append([f"versions:{version}"])
        if ptype in ("mod", "modpack") and loader in LOADER_CATEGORIES:
            facets.append([f"categories:{c}" for c in LOADER_CATEGORIES[loader]])
    data = net.get_json(API + "/search", {
        "query": query,
        "facets": json.dumps(facets),
        "index": index or ("relevance" if query else "downloads"),
        "limit": limit,
        "offset": offset,
    })
    return data.get("hits", []), data.get("total_hits", 0)


def best_version(project_id: str, version: str, loader: str, ptype: str = "mod"):
    params = {}
    if version:
        params["game_versions"] = json.dumps([version])
    if ptype in ("mod",) and loader in LOADER_CATEGORIES:
        params["loaders"] = json.dumps(LOADER_CATEGORIES[loader])
    vs = net.get_json(f"{API}/project/{project_id}/version", params)
    if not vs:
        return None
    for v in vs:  # od najnowszej; wolimy stabilne wydania
        if v.get("version_type") == "release":
            return v
    return vs[0]


def _primary_file(v: dict) -> dict:
    files = v["files"]
    return next((f for f in files if f.get("primary")), files[0])


def _download_verified(f: dict, dest: Path) -> None:
    data = net.get_bytes(f["url"], timeout=180)
    hashes = f.get("hashes") or {}
    if hashes.get("sha512") and hashlib.sha512(data).hexdigest() != hashes["sha512"]:
        raise RuntimeError("Pobrany plik jest uszkodzony (zła suma kontrolna).")
    dest.write_bytes(data)


def install(project_id: str, version: str, loader: str, mods_dir: Path, _seen=None, _depth: int = 0):
    """Pobiera mod i jego wymagane zależności (np. Fabric API, Architectury). Zwraca listę nowych plików."""
    seen = _seen if _seen is not None else set()
    if project_id in seen or _depth > 3:
        return []
    seen.add(project_id)
    v = best_version(project_id, version, loader)
    if not v:
        if _depth == 0:
            raise RuntimeError(f"Ten mod nie ma wersji dla {version} ({loader}).")
        return []
    new = []
    for dep in v.get("dependencies", []):
        if dep.get("dependency_type") != "required":
            continue
        pid = dep.get("project_id")
        if not pid and dep.get("version_id"):
            pid = net.get_json(f"{API}/version/{dep['version_id']}").get("project_id")
        if pid:
            new += install(pid, version, loader, mods_dir, seen, _depth + 1)
    f = _primary_file(v)
    dest = Path(mods_dir) / f["filename"]
    if not dest.exists() and not Path(str(dest) + ".disabled").exists():
        _download_verified(f, dest)
        new.append(f["filename"])
    return new


def install_file(project_id: str, ptype: str, version: str, loader: str, dest_dir: Path):
    """Shader / paczka zasobów / paczka modów: pobiera najlepszą wersję do dest_dir. Zwraca nazwę pliku."""
    v = best_version(project_id, version, loader, ptype)
    if not v:
        raise RuntimeError(f"Brak wersji dla Minecraft {version}.")
    f = _primary_file(v)
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f["filename"]
    if not target.exists():
        _download_verified(f, target)
    return f["filename"]


# ---------- aktualizacje zainstalowanych modów ----------

def _sha1(path: Path) -> str:
    h = hashlib.sha1()  # noqa: S324 - tego hasha używa API Modrinth do rozpoznawania plików
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_updates(mods_dir: Path, version: str, loader: str):
    """Sprawdza, dla których włączonych modów jest nowsza wersja. Zwraca listę słowników."""
    files = {}
    for p in Path(mods_dir).glob("*.jar"):
        files[_sha1(p)] = p
    if not files or loader not in LOADER_CATEGORIES:
        return []
    res = net.post_json(API + "/version_files/update", {
        "hashes": list(files), "algorithm": "sha1",
        "loaders": LOADER_CATEGORIES[loader], "game_versions": [version]})
    out = []
    for h, v in (res or {}).items():
        if h not in files or not v.get("files"):
            continue
        f = _primary_file(v)
        if (f.get("hashes") or {}).get("sha1") == h:
            continue  # już najnowszy
        out.append({"old": files[h].name, "new": f["filename"], "version": v.get("version_number", ""), "file": f})
    return out


def apply_updates(mods_dir: Path, updates, backup_dir: Path | None = None):
    """Pobiera nowe wersje; stare pliki trafiają do kopii zapasowej. Zwraca listę zaktualizowanych nazw."""
    done = []
    for u in updates:
        dest = Path(mods_dir) / u["new"]
        if not dest.exists():
            _download_verified(u["file"], dest)
        old = Path(mods_dir) / u["old"]
        if old.exists() and old != dest:
            if backup_dir:
                Path(backup_dir).mkdir(parents=True, exist_ok=True)
                old.replace(Path(backup_dir) / old.name)
            else:
                old.unlink()
        done.append(u["new"])
    return done


# ---------- brakujące zależności (biblioteki) ----------

IGNORED_IDS = {"minecraft", "java", "fabricloader", "fabric-loader", "fabric_loader", "forge", "neoforge",
               "quilt_loader", "quilt-loader", "javafml", "lowcodefml", "mixinextras", "fml", "neoforge-loader"}
ALIASES = {
    "fabric": "fabric-api", "fabric-api": "fabric-api", "architectury": "architectury-api",
    "cloth-config": "cloth-config", "cloth_config": "cloth-config", "cloth-config2": "cloth-config",
    "forgeconfigapiport": "forge-config-api-port", "kotlinforforge": "kotlin-for-forge",
    "owo": "owo-lib", "yet_another_config_lib_v3": "yacl", "puzzleslib": "puzzles-lib",
    "fabric-language-kotlin": "fabric-language-kotlin", "modmenu": "modmenu", "trinkets": "trinkets",
    "geckolib": "geckolib", "playeranimator": "playeranimator", "collective": "collective",
}


def _norm(mod_id: str) -> str:
    mod_id = mod_id.lower()
    if mod_id in ALIASES:
        return ALIASES[mod_id]
    if mod_id.startswith("fabric-") and mod_id != "fabric-language-kotlin":
        return "fabric-api"  # moduły Fabric API (fabric-resource-loader-v0 itd.)
    return mod_id.replace("_", "-")


def read_requirements(path: Path):
    """Zwraca (id modów dostarczanych przez plik, wymagane id zależności)."""
    provided, required = set(), set()
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "fabric.mod.json" in names:
                j = json.loads(z.read("fabric.mod.json").decode("utf-8-sig"))
                provided.add(j.get("id", ""))
                for p in j.get("provides", []) or []:
                    provided.add(p if isinstance(p, str) else p.get("id", ""))
                required |= set((j.get("depends") or {}).keys())
            elif "quilt.mod.json" in names:
                ql = json.loads(z.read("quilt.mod.json").decode("utf-8-sig")).get("quilt_loader", {})
                provided.add(ql.get("id", ""))
                for d in ql.get("depends", []) or []:
                    did = d if isinstance(d, str) else d.get("id", "")
                    if isinstance(d, str) or not d.get("optional"):
                        required.add(did)
            else:
                for toml in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                    if toml not in names:
                        continue
                    text = z.read(toml).decode("utf-8", "replace")
                    provided |= set(re.findall(r'^\s*modId\s*=\s*"([^"]+)"', text.split("[[dependencies", 1)[0], re.M))
                    try:
                        import tomllib
                        data = tomllib.loads(text)
                        for mid, deps in (data.get("dependencies") or {}).items():
                            for d in deps if isinstance(deps, list) else []:
                                typ = str(d.get("type", "required" if d.get("mandatory") else "optional")).lower()
                                if typ == "required" or d.get("mandatory") is True:
                                    required.add(d.get("modId", ""))
                    except Exception:  # noqa: BLE001
                        pass
                    break
    except Exception:  # noqa: BLE001
        pass
    provided.discard("")
    required.discard("")
    return provided, {r for r in required if r.lower() not in IGNORED_IDS}


def missing_dependencies(mods_dir: Path):
    """Zbiór nazw bibliotek (slugów Modrinth), których wymagają zainstalowane mody, a których brakuje."""
    provided_all, required_all = set(), set()
    for p in Path(mods_dir).glob("*.jar"):
        prov, req = read_requirements(p)
        provided_all |= {_norm(x) for x in prov}
        required_all |= req
    return sorted({_norm(r) for r in required_all} - provided_all)


def ensure_dependencies(mods_dir: Path, version: str, loader: str, log=None):
    """Pobiera brakujące wymagane biblioteki (Fabric API, Architectury, Cloth Config...). Do 3 rund.
    Zwraca (lista pobranych plików, lista zależności, których nie udało się znaleźć)."""
    log = log or (lambda _t: None)
    installed, unresolved, tried = [], set(), set()
    if loader not in LOADER_CATEGORIES:
        return installed, []
    for _ in range(3):
        todo = [s for s in missing_dependencies(mods_dir) if s not in unresolved and s not in tried]
        if not todo:
            break
        for slug in todo:
            try:
                log(f"Pobieram zależność: {slug}")
                tried.add(slug)            # raz wystarczy - nawet gdy id moda różni się od nazwy projektu
                installed += install(slug, version, loader, mods_dir)
            except urllib.error.HTTPError:
                unresolved.add(slug)       # taki projekt nie istnieje na Modrinth
            except OSError:
                return installed, sorted(unresolved | set(todo))   # brak sieci - nie męczymy dalej
            except Exception:  # noqa: BLE001
                unresolved.add(slug)
    return installed, sorted(unresolved)
