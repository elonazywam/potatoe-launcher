"""Proste zapytania HTTP (biblioteka standardowa, bez dodatkowych pakietów)."""
import json
import urllib.parse
import urllib.request

UA = "PotatoeLauncher/4.1 (launcher offline do Minecrafta)"


def get_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return r.read()


def get_json(url: str, params: dict | None = None, timeout: int = 20):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    raw = get_bytes(url, timeout)
    if not raw.strip():
        raise ValueError("Pusta odpowiedź serwera.")
    return json.loads(raw)


def post_json(url: str, body, timeout: int = 30):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"User-Agent": UA, "Content-Type": "application/json",
                                          "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def download(url: str, dest, progress=None, timeout: int = 60) -> None:
    """Pobiera duży plik strumieniowo. progress(pobrane_bajty, razem_bajtów lub 0)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:  # noqa: S310
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
