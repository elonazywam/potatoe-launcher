"""Wbudowany instalator Javy (Eclipse Temurin przez Adoptium API): tar.gz na Linuksie, zip na Windowsie."""
import os
import platform
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

import net

API = "https://api.adoptium.net/v3/binary/latest/{major}/ga/{os}/{arch}/jre/hotspot/normal/eclipse"
SUPPORTED = (8, 17, 21)


def is_windows() -> bool:
    return sys.platform.startswith("win")


def tags():
    osn = "windows" if is_windows() else ("mac" if sys.platform == "darwin" else "linux")
    m = platform.machine().lower()
    arch = "aarch64" if m in ("aarch64", "arm64") else "x64"
    return osn, arch


def archive_ext() -> str:
    return "zip" if is_windows() else "tar.gz"


def api_url(major: int) -> str:
    osn, arch = tags()
    return API.format(major=major, os=osn, arch=arch)


def map_major(required: int) -> int:
    """Wersja Javy wymagana przez grę -> wydanie Temurin, które na pewno istnieje (8, 17, 21 albo nowsze LTS)."""
    if required <= 8:
        return 8
    if required <= 17:
        return 17
    if required <= 21:
        return 21
    return required


def java_exe(root: Path, major: int):
    base = Path(root) / str(major)
    name = "java.exe" if is_windows() else "java"
    if not base.exists():
        return None
    for p in [base / "bin" / name] + sorted(base.glob(f"*/bin/{name}")) + sorted(base.glob(f"*/Contents/Home/bin/{name}")):
        if p.exists():
            return p
    return None


def _safe_extract_tar(tf: tarfile.TarFile, dest: Path):
    dest = dest.resolve()
    for m in tf.getmembers():
        target = (dest / m.name).resolve()
        if not str(target).startswith(str(dest)):
            raise RuntimeError("Archiwum zawiera niebezpieczną ścieżkę.")
        if m.issym() or m.islnk():
            link = (target.parent / m.linkname).resolve() if m.issym() else (dest / m.linkname).resolve()
            if not str(link).startswith(str(dest)):
                raise RuntimeError("Archiwum zawiera niebezpieczne dowiązanie.")
    tf.extractall(dest)  # noqa: S202 - ścieżki sprawdzone wyżej


def _safe_extract_zip(zf: zipfile.ZipFile, dest: Path):
    dest = dest.resolve()
    for n in zf.namelist():
        if not str((dest / n).resolve()).startswith(str(dest)):
            raise RuntimeError("Archiwum zawiera niebezpieczną ścieżkę.")
    zf.extractall(dest)


def ensure(major: int, root: Path, callback: dict | None = None) -> str:
    """Zwraca ścieżkę do java(.exe) w folderze launchera; w razie braku pobiera i rozpakowuje JRE Temurin."""
    callback = callback or {}
    root = Path(root)
    exe = java_exe(root, major)
    if exe:
        return str(exe)
    root.mkdir(parents=True, exist_ok=True)
    say = callback.get("setStatus") or (lambda _t: None)
    set_max = callback.get("setMax") or (lambda _m: None)
    set_prog = callback.get("setProgress") or (lambda _v: None)
    archive = root / f"temurin-{major}.{archive_ext()}"
    part = root / f"{major}.part"
    say(f"Pobieram Javę {major} (Eclipse Temurin)...")
    try:
        state = {"max": 0}

        def prog(done, total):
            if total and total != state["max"]:
                state["max"] = total
                set_max(total)
            set_prog(done)
        net.download(api_url(major), archive, prog)
        say(f"Rozpakowuję Javę {major}...")
        if part.exists():
            shutil.rmtree(part)
        part.mkdir()
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as zf:
                _safe_extract_zip(zf, part)
        else:
            with tarfile.open(archive, "r:gz") as tf:
                _safe_extract_tar(tf, part)
        final = root / str(major)
        if final.exists():
            shutil.rmtree(final)
        part.rename(final)
    finally:
        archive.unlink(missing_ok=True)
        if part.exists():
            shutil.rmtree(part, ignore_errors=True)
    exe = java_exe(root, major)
    if not exe:
        raise RuntimeError("Po rozpakowaniu nie znaleziono pliku java.")
    if not is_windows():
        os.chmod(exe, 0o755)
    return str(exe)
