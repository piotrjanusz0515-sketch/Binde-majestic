# -*- coding: utf-8 -*-
"""Aktualizacje bindera z GitHuba - bez "Releases".

Jak to działa: program sprawdza plik binder_radial.py w repozytorium (główna gałąź),
czyta z niego APP_VERSION i porównuje z wersją, którą masz u siebie.
Żeby wypuścić aktualizację, wystarczy wrzucić nowe pliki na GitHuba
i podnieść APP_VERSION w binder_radial.py (np. "3.4" -> "3.5").
Opcjonalnie: plik ZMIANY.txt w repo = opis zmian pokazywany w ustawieniach.

Wersja .exe (zbudowana PyInstallerem) aktualizuje się inaczej: pobiera nowy plik .exe
z najnowszego wydania (Releases) na GitHubie i podmienia nim działający program.
Numer wersji bierze wtedy z tagu wydania (np. tag v1.2.Beta), a w wydaniu musi być dołączony plik .exe.
"""

import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

GITHUB_REPO = "piotrjanusz0515-sketch/Binde-majestic"

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "dane" / "backup_update"
MAIN_FILE = "binder_radial.py"
NOTES_FILE = "ZMIANY.txt"
ALLOWED_SUFFIXES = (".py", ".ico")   # pliki z głównego katalogu repo
UI_DIR_NAME = "ui"                    # wygląd programu
UI_SUFFIXES = (".html", ".css", ".js")
# folder "dane" (ustawienia, hasła, klucze) nigdy nie jest ruszany

RAW_URL = "https://raw.githubusercontent.com/{repo}/HEAD/{name}"
ZIP_URL = "https://github.com/{repo}/archive/HEAD.zip"
API_RELEASES = "https://api.github.com/repos/{repo}/releases?per_page=10"
MIN_EXE_SIZE = 1_000_000
VERSION_RE = rb'^APP_VERSION\s*=\s*["\']([^"\']+)["\']'


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "MajesticBinder-Updater"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError("Nie znaleziono pliku w repozytorium. Sprawdź nazwę repozytorium "
                               "i czy jest publiczne.")
        if e.code in (403, 429):
            raise RuntimeError("GitHub chwilowo ogranicza zapytania. Spróbuj za kilka minut.")
        raise RuntimeError(f"Błąd GitHub: HTTP {e.code}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Brak połączenia z GitHubem ({e.reason}).")


def _version(text: str) -> tuple:
    """'3.10' -> (3, 10, 0, 0)"""
    nums = [int(x) for x in re.findall(r"\d+", text or "")][:4]
    return tuple(nums + [0] * (4 - len(nums)))


def _version_of(code: bytes) -> str:
    m = re.search(VERSION_RE, code, re.M)
    if not m:
        raise RuntimeError(f"W {MAIN_FILE} w repozytorium nie ma linijki APP_VERSION.")
    return m.group(1).decode()


def check(current: str) -> dict:
    try:
        if _frozen():
            rel = _latest_release()
            tag = rel.get("tag_name", "")
            _pick_asset(rel)   # wydanie bez pliku .exe nie jest jeszcze gotowe do instalacji
            return {"ok": True, "current": current, "latest": _vtag(tag),
                    "newer": _version(tag) > _version(current), "notes": rel.get("body") or ""}
        latest = _version_of(_get(RAW_URL.format(repo=GITHUB_REPO, name=MAIN_FILE)))
        newer = _version(latest) > _version(current)
        notes = ""
        if newer:
            try:
                notes = _get(RAW_URL.format(repo=GITHUB_REPO, name=NOTES_FILE)).decode("utf-8", "replace")
            except Exception:
                notes = ""   # ZMIANY.txt jest opcjonalny
        return {"ok": True, "current": current, "latest": "v" + latest, "newer": newer, "notes": notes}
    except Exception as e:
        return {"ok": False, "current": current, "error": str(e)}


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _vtag(tag: str) -> str:
    return tag if tag[:1].lower() == "v" else "v" + tag


def _latest_release() -> dict:
    """Najnowsze wydanie (także oznaczone jako pre-release, bez szkiców)."""
    data = json.loads(_get(API_RELEASES.format(repo=GITHUB_REPO)).decode("utf-8"))
    for rel in data:
        if not rel.get("draft"):
            return rel
    raise RuntimeError("W repozytorium nie ma jeszcze żadnego wydania (Releases).")


def _pick_asset(rel: dict) -> dict:
    exes = [a for a in rel.get("assets", []) if a.get("name", "").lower().endswith(".exe")]
    if not exes:
        raise RuntimeError(f"Wydanie {rel.get('tag_name', '')} nie ma dołączonego pliku .exe.")
    mine = Path(sys.executable).name.lower()
    for a in exes:
        if a["name"].lower() == mine:
            return a
    return exes[0]


def _download(url: str, dest: Path, size: int, sha256: str):
    req = urllib.request.Request(url, headers={"User-Agent": "MajesticBinder-Updater"})
    h = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                total += len(chunk)
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"Nie udało się pobrać pliku .exe ({e}).")
    if total < MIN_EXE_SIZE or (size and total != size):
        raise RuntimeError("Pobrany plik jest niekompletny. Spróbuj ponownie.")
    with open(dest, "rb") as f:
        if f.read(2) != b"MZ":
            raise RuntimeError("Pobrany plik nie jest programem .exe.")
    if sha256 and h.hexdigest().lower() != sha256.lower():
        raise RuntimeError("Suma kontrolna pobranego pliku się nie zgadza. Nic nie zmieniono.")


def _install_exe(current: str) -> str:
    rel = _latest_release()
    tag = rel.get("tag_name", "")
    if _version(tag) <= _version(current):
        raise RuntimeError("Masz już najnowszą wersję.")
    asset = _pick_asset(rel)
    digest = asset.get("digest") or ""
    sha = digest.split(":", 1)[1] if digest.lower().startswith("sha256:") else ""

    exe = Path(sys.executable).resolve()
    new = exe.with_name(exe.name + ".new")
    old = exe.with_name(exe.name + ".old")
    try:
        _download(asset["browser_download_url"], new, int(asset.get("size") or 0), sha)
        try:
            old.unlink(missing_ok=True)
        except OSError:
            pass
        # Działającego .exe nie da się nadpisać, ale można zmienić mu nazwę.
        try:
            os.replace(exe, old)
        except OSError as e:
            raise RuntimeError(f"Nie można podmienić programu ({e}). Zainstaluj w innym folderze "
                               "niż Program Files albo uruchom bindera jako administrator.")
        try:
            os.replace(new, exe)
        except OSError:
            os.replace(old, exe)   # wycofanie
            raise
    finally:
        new.unlink(missing_ok=True)
    return _vtag(tag)


def cleanup():
    """Po aktualizacji usuwa stary plik .exe (czeka aż poprzednia kopia się zamknie)."""
    if not _frozen():
        return
    exe = Path(sys.executable).resolve()
    old = exe.with_name(exe.name + ".old")

    def work():
        for _ in range(15):
            try:
                old.unlink(missing_ok=True)
                return
            except OSError:
                time.sleep(2)
    import threading
    threading.Thread(target=work, daemon=True, name="upd-cleanup").start()


def _replace(path: Path, data: bytes):
    tmp = path.with_name(path.name + ".new")
    tmp.write_bytes(data)
    for attempt in range(5):   # OneDrive / antywirus potrafią chwilowo blokować plik
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.1 * (attempt + 1))
    tmp.unlink(missing_ok=True)
    raise RuntimeError(f"Plik {path.name} jest zablokowany.")


def _ui_target(name: str):
    """Ścieżka pliku z archiwum repo -> 'ui/plik' (albo None, jeśli to nie plik interfejsu)."""
    parts = name.split("/")
    if len(parts) == 3 and parts[1] == UI_DIR_NAME and parts[2].lower().endswith(UI_SUFFIXES) \
            and "\\" not in parts[2] and ":" not in parts[2]:
        return f"{UI_DIR_NAME}/{parts[2]}"
    return None


def ensure_ui() -> bool:
    """Gdy brakuje folderu ui (np. po aktualizacji starszą wersją programu), pobiera go z repozytorium."""
    marker = BASE_DIR / UI_DIR_NAME / "main.html"
    if _frozen() or marker.exists():
        return marker.exists() or _frozen()
    try:
        with zipfile.ZipFile(io.BytesIO(_get(ZIP_URL.format(repo=GITHUB_REPO)))) as z:
            for name in z.namelist():
                target = _ui_target(name)
                if target:
                    (BASE_DIR / target).parent.mkdir(parents=True, exist_ok=True)
                    _replace(BASE_DIR / target, z.read(name))
    except Exception:
        return False
    return marker.exists()


def install(current: str) -> str:
    """Pobiera i instaluje najnowszą wersję. Zwraca jej numer (np. 'v3.5')."""
    if _frozen():
        return _install_exe(current)

    files = {}
    with zipfile.ZipFile(io.BytesIO(_get(ZIP_URL.format(repo=GITHUB_REPO)))) as z:
        for name in z.namelist():
            parts = name.split("/")
            # pliki z głównego katalogu repo oraz z folderu ui/ (pierwszy człon to folder z archiwum)
            if any("\\" in p or ":" in p for p in parts[1:]):
                continue
            if len(parts) == 2 and parts[1].lower().endswith(ALLOWED_SUFFIXES):
                files[parts[1]] = z.read(name)
            elif _ui_target(name):
                files[_ui_target(name)] = z.read(name)

    if MAIN_FILE not in files:
        raise RuntimeError(f"W repozytorium brakuje pliku {MAIN_FILE}.")
    if not any(n.startswith(UI_DIR_NAME + "/") for n in files) and not (BASE_DIR / UI_DIR_NAME).is_dir():
        raise RuntimeError("W repozytorium brakuje folderu ui (wygląd programu).")

    latest = _version_of(files[MAIN_FILE])
    if _version(latest) <= _version(current):
        raise RuntimeError("Masz już najnowszą wersję.")

    # najpierw sprawdzamy wszystko, dopiero potem cokolwiek podmieniamy
    for name, data in files.items():
        if name.endswith(".py"):
            try:
                compile(data, name, "exec")
            except (SyntaxError, ValueError) as e:
                raise RuntimeError(f"Błąd składni w {name}: {e}. Nic nie zmieniono.")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    existed = [n for n in files if (BASE_DIR / n).exists()]
    for name in existed:
        (BACKUP_DIR / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(BASE_DIR / name, BACKUP_DIR / name)

    done = []
    try:
        for name, data in files.items():
            (BASE_DIR / name).parent.mkdir(parents=True, exist_ok=True)
            _replace(BASE_DIR / name, data)
            done.append(name)
    except Exception:
        for name in done:
            if name in existed:
                shutil.copy2(BACKUP_DIR / name, BASE_DIR / name)
            else:
                (BASE_DIR / name).unlink(missing_ok=True)
        raise
    return "v" + latest
