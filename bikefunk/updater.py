"""Update-Funktion: prüft GitHub-Releases und lädt die passende Version.

Wichtig: Lädt die App **selbst** über urllib herunter. Dadurch setzt macOS
*keine* Quarantäne – die neue Version startet ohne den sonst nötigen
`xattr`-Schritt. Funktioniert auf Mac, Windows und Linux.
"""

from __future__ import annotations

import json
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from . import __version__

REPO = "ziegemann83/Bike-Funk"
_API = f"https://api.github.com/repos/{REPO}/releases/latest"
_HEADERS = {"User-Agent": "BikeFunk-Updater", "Accept": "application/vnd.github+json"}


def _ssl_context() -> ssl.SSLContext:
    """SSL-Kontext mit gültigem CA-Speicher.

    Die in die App gepackte Python-Umgebung bringt keine System-Zertifikate mit
    (macOS meldet sonst CERTIFICATE_VERIFY_FAILED). certifi liefert einen
    aktuellen CA-Speicher; fehlt es, fällt es auf den Standard zurück.
    """
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def parse_version(tag: str) -> tuple[int, ...]:
    """'v0.1.3' -> (0, 1, 3). Robust gegen Präfixe und fehlende Teile."""
    nums = re.findall(r"\d+", tag or "")
    return tuple(int(n) for n in nums) or (0,)


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def platform_hint() -> str:
    if sys.platform == "darwin":
        return "macOS"
    if sys.platform.startswith("win"):
        return "Windows"
    return "Linux"


def asset_for_platform(assets: list[dict]) -> dict | None:
    """Wählt das zum laufenden System passende Release-Asset."""
    hint = platform_hint().lower()
    for a in assets:
        if hint in a.get("name", "").lower():
            return a
    return None


def fetch_latest(timeout: float = 10.0) -> dict:
    req = urllib.request.Request(_API, headers=_HEADERS)
    ctx = _ssl_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        data = json.load(resp)
    assets = [
        {"name": a["name"], "url": a["browser_download_url"], "size": a.get("size", 0)}
        for a in data.get("assets", [])
    ]
    tag = data.get("tag_name", "")
    return {
        "tag": tag,
        "version": tag.lstrip("vV"),
        "url": data.get("html_url", ""),
        "notes": (data.get("body") or "").strip(),
        "assets": assets,
    }


def check(current: str = __version__) -> dict | None:
    """Release-Info, falls eine neuere Version existiert – sonst ``None``."""
    latest = fetch_latest()
    if latest["tag"] and is_newer(latest["tag"], current):
        return latest
    return None


def download_and_extract(asset: dict, dest_dir: str | Path | None = None, progress=None) -> Path:
    """Lädt das Asset (ohne Quarantäne) und entpackt es in einen eigenen Ordner.
    Gibt den Ordner zurück, in dem die entpackte App liegt."""
    dest = Path(dest_dir) if dest_dir else (Path.home() / "Downloads")
    dest.mkdir(parents=True, exist_ok=True)

    label = asset["name"]
    m = re.search(r"(v?\d+\.\d+\.\d+)", label)
    version = m.group(1) if m else "neu"
    out_dir = dest / f"BikeFunk-{version}"
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)

    tmp = Path(tempfile.mkdtemp(prefix="bikefunk-update-"))
    archive = tmp / label
    req = urllib.request.Request(asset["url"], headers=_HEADERS)
    ctx = _ssl_context()
    with urllib.request.urlopen(req, timeout=120, context=ctx) as resp, open(archive, "wb") as f:
        total = int(resp.headers.get("Content-Length", 0))
        read = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            f.write(chunk)
            read += len(chunk)
            if progress and total:
                progress(read, total)

    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            z.extractall(out_dir)
    else:  # .tar.gz
        with tarfile.open(archive) as t:
            try:
                t.extractall(out_dir, filter="data")  # Python 3.12+: Pfad-Traversal verhindern
            except TypeError:
                t.extractall(out_dir)
    shutil.rmtree(tmp, ignore_errors=True)
    return out_dir


def reveal(path: str | Path) -> None:
    """Zeigt den Ordner/die Datei im Dateimanager des Systems an."""
    p = Path(path)
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", str(p)], check=False)
        elif sys.platform.startswith("win"):
            subprocess.run(["explorer", "/select,", str(p)], check=False)
        else:
            subprocess.run(["xdg-open", str(p.parent if p.is_file() else p)], check=False)
    except Exception:
        pass
