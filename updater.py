"""Automatyczne aktualizacje z GitHub Releases."""
import io
import re
import sys
import zipfile
from pathlib import Path

import net


def parse(tag: str):
    return tuple(int(x) for x in re.findall(r"\d+", tag or "")[:4]) or (0,)


def check(repo: str, current: str):
    """Zwraca informacje o nowszym wydaniu albo None. repo = 'wlasciciel/repozytorium'."""
    repo = (repo or "").strip().strip("/")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return None
    data = net.get_json(f"https://api.github.com/repos/{repo}/releases/latest", timeout=10)
    tag = data.get("tag_name", "")
    if parse(tag) <= parse(current):
        return None
    return {"tag": tag, "name": data.get("name") or tag, "notes": data.get("body") or "",
            "url": data.get("html_url", ""),
            "assets": [{"name": a["name"], "url": a["browser_download_url"]} for a in data.get("assets", [])]}


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def source_asset(info: dict):
    """Archiwum ze źródłami launchera (dla instalacji z Pythona), np. PotatoeLauncher-src.zip."""
    for a in info.get("assets", []):
        if a["name"].lower().endswith(".zip") and "src" in a["name"].lower():
            return a
    return None


def apply_source_update(info: dict, app_dir) -> int:
    """Podmienia pliki .py i assets w folderze aplikacji. Zwraca liczbę zapisanych plików."""
    asset = source_asset(info)
    if not asset:
        raise RuntimeError("To wydanie nie zawiera archiwum ze źródłami (…-src.zip).")
    zf = zipfile.ZipFile(io.BytesIO(net.get_bytes(asset["url"], timeout=120)))
    names = [n for n in zf.namelist() if not n.endswith("/") and ".." not in n.split("/")]
    top = ""
    if names and all(n.split("/")[0] == names[0].split("/")[0] for n in names) and "launcher.py" not in names:
        top = names[0].split("/")[0] + "/"
    app_dir = Path(app_dir).resolve()
    count = 0
    for n in names:
        rel = n[len(top):]
        if any(part.startswith(".") for part in rel.split("/")):
            continue   # np. .venv, .git
        if not (rel.endswith(".py") or rel.startswith("assets/") or rel in ("requirements.txt", "README.md")):
            continue
        dest = (app_dir / rel).resolve()
        if not str(dest).startswith(str(app_dir)):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(zf.read(n))
        count += 1
    if not count:
        raise RuntimeError("Archiwum nie zawierało plików launchera.")
    return count
