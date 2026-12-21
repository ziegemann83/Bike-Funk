"""Update-Funktion: prüft GitHub-Releases und lädt die passende Version.

Wichtig: Lädt die App **selbst** über urllib herunter. Dadurch setzt macOS
*keine* Quarantäne – die neue Version startet ohne den sonst nötigen
`xattr`-Schritt. Funktioniert auf Mac, Windows und Linux.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import __version__

REPO = "ziegemann83/Bike-Funk"
_API = f"https://api.github.com/repos/{REPO}/releases/latest"
_HEADERS = {"User-Agent": "BikeFunk-Updater", "Accept": "application/vnd.github+json"}

RELEASES_PAGE = f"https://github.com/{REPO}/releases"


class UpdateError(Exception):
    """Trägt eine verständliche Meldung für die Oberfläche."""


def token_file() -> Path:
    from .garage import data_dir
    return data_dir() / "github-token.txt"


def read_token() -> str | None:
    """Optionaler GitHub-Token aus einer eigenen Datei (nie in die App gepackt).

    Für ein privates Repo nötig, damit die App Releases sehen und laden darf –
    genau wie bei K-Line Studio. Ohne Token bleibt die Update-Prüfung ohne
    Anmeldung und scheitert bei einem privaten Repo mit „Not Found"."""
    try:
        f = token_file()
        return f.read_text().strip() or None if f.exists() else None
    except Exception:
        return None


def save_token(token: str) -> None:
    f = token_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text((token or "").strip())
    try:
        os.chmod(f, 0o600)  # nur für den Nutzer lesbar
    except Exception:
        pass


def _headers(token: str | None = None, accept: str | None = None) -> dict:
    h = dict(_HEADERS)
    if accept:
        h["Accept"] = accept
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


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


def fetch_latest(token: str | None = None, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(_API, headers=_headers(token))
    ctx = _ssl_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            if token:
                raise UpdateError(
                    "GitHub findet das Repository nicht. Hat der Token Lesezugriff "
                    "auf „Bike-Funk\"?") from exc
            raise UpdateError(
                "Das Repository ist privat. Lege dafür einen GitHub-Token an "
                "(Menü „Hilfe → GitHub-Token hinterlegen\")."
            ) from exc
        if exc.code in (401, 403):
            raise UpdateError(
                "GitHub hat den Zugriff abgelehnt (Token ungültig/abgelaufen oder "
                "zu viele Anfragen). Später erneut versuchen.") from exc
        raise UpdateError(f"GitHub-Fehler HTTP {exc.code}.") from exc
    assets = [
        {"name": a["name"], "url": a["browser_download_url"],
         "api_url": a.get("url"), "size": a.get("size", 0)}
        for a in data.get("assets", [])
    ]
    tag = data.get("tag_name", "")
    return {
        "tag": tag,
        "version": tag.lstrip("vV"),
        "url": data.get("html_url", "") or RELEASES_PAGE,
        "notes": (data.get("body") or "").strip(),
        "assets": assets,
    }


def check(current: str = __version__, token: str | None = None) -> dict | None:
    """Release-Info, falls eine neuere Version existiert – sonst ``None``.
    Wirft ``UpdateError`` mit verständlichem Text bei Zugriffsproblemen."""
    latest = fetch_latest(token=token)
    if latest["tag"] and is_newer(latest["tag"], current):
        return latest
    return None


def download_and_extract(asset: dict, token: str | None = None,
                         dest_dir: str | Path | None = None, progress=None) -> Path:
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
    # Privates Repo: das Asset nur über die API-URL mit Token und
    # Accept: application/octet-stream ladbar. Ohne Token die öffentliche URL.
    if token and asset.get("api_url"):
        req = urllib.request.Request(
            asset["api_url"], headers=_headers(token, accept="application/octet-stream"))
    else:
        req = urllib.request.Request(asset["url"], headers=_headers(token))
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
        if sys.platform == "darwin":
            # WICHTIG: zipfile.extractall verliert unter macOS die Ausführbar-Rechte
            # und die Signatur -> die App startet dann nicht ("kann nicht geöffnet
            # werden"). ditto behält Rechte, xattrs und Code-Signatur.
            try:
                subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), str(out_dir)],
                               check=True, capture_output=True)
            except (subprocess.CalledProcessError, OSError):
                with zipfile.ZipFile(archive) as z:
                    z.extractall(out_dir)
        else:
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


def _is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS"))


def current_macos_bundle() -> Path | None:
    """Pfad der gerade laufenden .app (nur macOS, nur als gepackte App)."""
    if sys.platform != "darwin" or not _is_frozen():
        return None
    exe = Path(sys.executable).resolve()
    for p in exe.parents:
        if p.suffix == ".app":
            return p
    return None


def find_app(out_dir: str | Path) -> Path | None:
    hits = list(Path(out_dir).rglob("BikeFunk.app"))
    return hits[0] if hits else None


def install_in_place(out_dir: str | Path) -> Path | None:
    """Ersetzt auf macOS die laufende App durch die neue – am selben Ort – und
    gibt deren Pfad zurück. ``None``, wenn kein In-Place-Ersatz möglich ist
    (dann bleibt der heruntergeladene Ordner wie bisher liegen)."""
    target = current_macos_bundle()
    if target is None:
        return None
    new_app = find_app(out_dir)
    if new_app is None or not os.access(target.parent, os.W_OK):
        return None
    backup = target.with_name(target.name + ".old")
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    os.rename(target, backup)  # laufende App: offene Dateien bleiben über den Inode gültig
    try:
        shutil.move(str(new_app), str(target))
    except Exception:
        if not target.exists():  # zurückrollen
            os.rename(backup, target)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    _bless_macos_app(target)
    return target


def _bless_macos_app(app: Path) -> None:
    """Sicherheitsnetz nach dem Einsetzen: Ausführbar-Rechte setzen und ad-hoc
    neu signieren. Fängt den Fall ab, dass das Entpacken doch Rechte/Signatur
    verloren hat – sonst startet die App nicht ("kann nicht geöffnet werden").
    Best effort: Fehler werden geschluckt, der Start wird dadurch nicht verhindert.
    """
    if sys.platform != "darwin":
        return
    macos_dir = app / "Contents" / "MacOS"
    try:
        for f in macos_dir.iterdir():
            if f.is_file():
                f.chmod(0o755)
    except OSError:
        pass
    try:
        subprocess.run(["/usr/bin/xattr", "-dr", "com.apple.quarantine", str(app)],
                       check=False, capture_output=True)
        subprocess.run(["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(app)],
                       check=False, capture_output=True)
    except OSError:
        pass


def relaunch(app_path: str | Path) -> None:
    """Startet die (ersetzte) App neu, nachdem dieser Prozess beendet ist."""
    p = str(app_path)
    if sys.platform == "darwin":
        subprocess.Popen(["/bin/sh", "-c", f'sleep 1; open -n "{p}"'])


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
