# -*- coding: utf-8 -*-
"""
Binder PFN (Majestic RP) - główny plik programu.
================================================
Pliki projektu:
  binder_radial.py  - ten plik: logika, okna, nakładka HUD, API dla interfejsu
  ui/               - wygląd programu: main.html/.css/.js (okno główne), ai_popup.* (okienko AI nad grą)
  uid_catcher.py    - Łapacz UID (OCR przez Tesseract)
  updater.py        - aktualizacje z GitHuba
  dane/             - ustawienia, hasła i baza wiedzy użytkownika (tworzone przy pierwszym uruchomieniu)

Najważniejsze funkcje: bindy i nakładka HUD, Łapacz UID, Asystent AI (Gemini) z bazą wiedzy
(z importem i eksportem do pliku .json), statystyki, ubrania, aktualizacje.
"""

import base64
import ctypes
import html as html_lib
import json
import logging
import mimetypes
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from ctypes import wintypes
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urljoin, urlparse

if sys.platform != "win32":
    print("Ten binder działa tylko na Windowsie.")
    sys.exit(1)

import keyboard
import webview
import winsound
import uid_catcher
import updater

# Przy każdym wydaniu podbij tę wartość (tag na GitHubie: v + ten numer)
APP_VERSION = "1.5.Beta"

try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# ============================================================
# BLOKADA WIELOKROTNEGO URUCHOMIENIA (SINGLE INSTANCE)
# ============================================================

_instance_mutex = None


def ensure_single_instance():
    global _instance_mutex
    kernel32 = ctypes.windll.kernel32
    _instance_mutex = kernel32.CreateMutexW(None, False, "Global\\MajesticRP_Binder_Mutex_v3")
    if kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(
            0,
            "Binder jest już uruchomiony w tle!",
            "Binder - Pietera",
            0x40,
        )
        sys.exit(0)


# ============================================================
# ŚCIEŻKI I KONFIGURACJA
# ============================================================

if getattr(sys, "frozen", False):          # uruchomiony jako exe
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent

# Wszystko, co program zapisuje (ustawienia, statystyki, hasła, logi), leży w podfolderze "dane".
DATA_DIR = BASE_DIR / "dane"
DATA_DIR.mkdir(exist_ok=True)

DATA_FILE = DATA_DIR / "binds.json"
STATS_FILE = DATA_DIR / "stats.json"
CREDS_FILE = DATA_DIR / "login.bin"
AI_KEY_FILE = DATA_DIR / "gemini_key.bin"
BG_FILE = DATA_DIR / "background.txt"
LOG_FILE = DATA_DIR / "binder.log"
CLOTHES_FILE = DATA_DIR / "clothes.json"
ICON_FILE = Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "binder_icon.ico"   # ikona zostaje obok programu
UI_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "ui"                  # wygląd programu: folder ui/ (HTML, CSS, JS)


def load_ui(name: str) -> str:
    """Składa stronę z plików ui/<name>.html + .css + .js w jeden tekst HTML.

    Okna działają z html=..., bez serwera plików, więc <link rel="stylesheet" href="x.css">
    i <script src="x.js"> wklejamy do strony na miejscu.
    """
    def read(file: str) -> str:
        return (UI_DIR / file).read_text(encoding="utf-8")

    page = read(f"{name}.html")
    page = re.sub(r'<link rel="stylesheet" href="(?!https?:)([^"]+)">',
                  lambda m: "<style>\n" + read(m.group(1)) + "</style>", page)
    page = re.sub(r'<script src="([^"]+)"></script>',
                  lambda m: "<script>\n" + read(m.group(1)) + "</script>", page)
    return page


def _migrate_old_data():
    """Jednorazowo przenosi pliki ze starego układu (obok programu) do folderu dane."""
    names = [
        "binds.json", "stats.json", "login.bin", "gemini_key.bin", "background.txt",
        "clothes.json", "uid_history.json", "uid_panel.json",
        "binder.log", "binder.log.1", "binder.log.2", "binder.log.3"
    ]
    for name in names:
        old, new = BASE_DIR / name, DATA_DIR / name
        try:
            if old.exists() and not new.exists():
                old.replace(new)
        except OSError:
            pass


_migrate_old_data()

GAME_PROCESSES = ("gta5.exe", "ragemp_v.exe", "altv.exe")
DEFAULT_PANEL = "https://admin.majestic-files.net/panel/support/38248"

START_BINDS = [
    ("r", "Rozpatruje, prosze czekać"),
    ("u", "Ukarany"),
    ("w", "Witam"),
    ("zm", "Zamykam, Miłej gry :3"),
    ("m", "Miłej gry :p"),
    ("c", "Czy to wszystko?"),
    ("a", "Aktualne?"),
    ("ttor", "/ctp 7400 3988 1124"),
]

DEFAULT_INSTANT = [
    {"k": "Numpad3", "t": ["/zzdebug"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad4", "t": ["/delveh"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad7", "t": ["/chide"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad8", "t": ["/gm"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad6", "t": ["/dl"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad9", "t": ["/esp 3"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad2", "t": ["/rid 100"], "enter": True, "seq": False, "delay": 700},
    {"k": "Numpad1", "t": ["/setdim 129480 0"], "enter": True, "seq": False, "delay": 700},
]

WIDGET_DEFS = {
    "w_today":  {"label": "Reporty + cel",     "w": 350, "h": 46, "dx": 24,  "dy": 24},
    "w_time":   {"label": "Czas pracy",        "w": 122, "h": 46, "dx": 384, "dy": 24},
    "w_ai":     {"label": "Asystent AI",       "w": 156, "h": 46, "dx": 516, "dy": 24},
    "w_left":   {"label": "Pozostało do celu", "w": 235, "h": 44, "dx": 24,  "dy": 80},
    "w_prog":   {"label": "Pasek postępu",     "w": 265, "h": 42, "dx": 268, "dy": 80},
    "w_status": {"label": "Status bindów",     "w": 142, "h": 42, "dx": 24,  "dy": 132},
    "w_total":  {"label": "Łącznie reportów",  "w": 154, "h": 42, "dx": 176, "dy": 132},
    "w_uid":    {"label": "Łapacz UID",        "w": 290, "h": 98, "dx": 24,  "dy": 190},
    "notify":   {"label": "Powiadomienie +1",  "w": 340, "h": 68, "dx": 780, "dy": 40},
}

# ============================================================
# LOGOWANIE
# ============================================================


def setup_logging():
    logger = logging.getLogger("binder")
    logger.setLevel(logging.DEBUG)
    if logger.handlers:
        return logger

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(threadName)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    fh = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    return logger


log = setup_logging()

# ============================================================
# POMOCNICZE FUNKCJE (ODPORNE NA ONEDRIVE)
# ============================================================


def atomic_json_write(path: Path, data: dict):
    tmp = path.with_suffix(f"{path.suffix}.{os.getpid()}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=1)

    for attempt in range(5):
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (attempt + 1))
        except Exception as e:
            log.exception("Błąd zapisu %s: %s", path, e)
            break

    log.error("Nie udało się zapisać %s po kilku próbach (blokada pliku).", path)
    if tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass


def safe_json_load(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        log.exception("Błąd odczytu %s: %s", path, e)
        return default


# ============================================================
# SCHOWEK SYSTEMOWY (SZYBKIE WKLEJANIE POLSKICH ZNAKÓW)
# ============================================================

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]


def _get_clipboard_text():
    if not user32.OpenClipboard(None):
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def _set_clipboard_text(text: str) -> bool:
    data = (text + "\0").encode("utf-16-le")
    h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not h:
        return False
    ptr = kernel32.GlobalLock(h)
    if not ptr:
        kernel32.GlobalFree(h)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(h)

    for _ in range(5):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                if user32.SetClipboardData(CF_UNICODETEXT, h):
                    return True
            finally:
                user32.CloseClipboard()
        time.sleep(0.01)

    kernel32.GlobalFree(h)
    return False


def paste_text(text: str):
    old_clip = _get_clipboard_text()
    if _set_clipboard_text(text):
        time.sleep(0.02)
        keyboard.send("ctrl+v")
        time.sleep(0.05)
        if old_clip is not None:
            _set_clipboard_text(old_clip)
    else:
        keyboard.write(text, delay=0.004)


# ============================================================
# WINDOWS DPAPI (szyfrowanie haseł i klucza API)
# ============================================================


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def dpapi(data: bytes, encrypt: bool) -> bytes:
    src = ctypes.create_string_buffer(data, len(data))
    inp = Blob(len(data), ctypes.cast(src, ctypes.c_void_p))
    out = Blob()
    crypt32 = ctypes.windll.crypt32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Błąd DPAPI")
    result = ctypes.string_at(out.data, out.size)
    ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.data))
    return result


def load_login():
    try:
        raw = CREDS_FILE.read_bytes()
        return json.loads(dpapi(raw, False))
    except Exception:
        return None


def save_login(email: str, password: str):
    payload = json.dumps({"email": email, "password": password}).encode()
    CREDS_FILE.write_bytes(dpapi(payload, True))


def clear_login():
    if CREDS_FILE.exists():
        CREDS_FILE.unlink(missing_ok=True)


def load_ai_key() -> str:
    try:
        raw = AI_KEY_FILE.read_bytes()
        return dpapi(raw, False).decode("utf-8").strip()
    except Exception:
        return ""


def save_ai_key(key: str):
    k = (key or "").strip()
    if not k:
        clear_ai_key()
        return
    AI_KEY_FILE.write_bytes(dpapi(k.encode("utf-8"), True))


def clear_ai_key():
    if AI_KEY_FILE.exists():
        AI_KEY_FILE.unlink(missing_ok=True)


# ============================================================
# STAN APLIKACJI
# ============================================================

lock = threading.RLock()
busy_lock = threading.Lock()


def default_widgets():
    out = {}
    for k, d in WIDGET_DEFS.items():
        out[k] = {
            "on": k in ("w_today", "w_time", "w_ai", "w_uid", "notify"),
            "x": d["dx"],
            "y": d["dy"],
            "scale": 100,
        }
    return out


def default_state():
    return {
        "on": True,
        "gameOnly": True,
        "binds": [{"p": ".", "c": c, "t": [t], "seq": False, "delay": 700} for c, t in START_BINDS],
        "instant": [b.copy() for b in DEFAULT_INSTANT],
        "kb": [],
        "ai": {
            "model": "gemini-3.8-flash",
            "prompt": (
                "Jesteś szybkim asystentem administratora na serwerze Majestic RP (GTA V). "
                "Odpowiadaj zwięźle po polsku na podstawie przekazanej Bazy Wiedzy / regulaminu oraz załączonych zrzutów ekranu. "
                "Zawsze podawaj konkretny punkt regulaminu, wymiar kary oraz gotową komendę do wpisania na czacie "
                "(np. /ajail [UID] [czas] [powód] lub /ban [UID] [dni] [powód]), jeśli dotyczy kary."
            ),
        },
        "panel": DEFAULT_PANEL,
        "panelMode": "inside",
        "goal": 30,
        "hud": True,
        "hudcfg": {
            "opacity": 235,
            "acc": "#ff2d6a",
            "bg": "#140b10",
            "radius": 100,
            "notify": True,
            "ntime": 3,
            "ntext": "Dostałeś report!",
            "nsound": False,
            "nacc": "#ff2d6a",
            "nbg": "#140b10",
            "sync": True,
            "widgets": default_widgets(),
        },
        "counters": [
            {"id": "rep", "name": "Reporty", "binds": [".zm", ".bo", ".off"]}
        ],
        "theme": {
            "acc": "#ff2d6a",
            "bg": "#07060c",
            "panel": "#14121c",
            "dim": 40,
            "op": 75,
        },
    }


state = safe_json_load(DATA_FILE, default_state())
if not isinstance(state, dict):
    state = default_state()

_defaults = default_state()
for k, v in _defaults.items():
    state.setdefault(k, v)
state["hudcfg"] = {**_defaults["hudcfg"], **state.get("hudcfg", {})}
state["theme"] = {**_defaults["theme"], **state.get("theme", {})}
state["ai"] = {**_defaults["ai"], **state.get("ai", {})}
if str(state["ai"].get("model", "")).startswith("gemini-2."):
    state["ai"]["model"] = "gemini-3.8-flash"

_w_def = default_widgets()
_w_cur = state["hudcfg"].get("widgets")
if not isinstance(_w_cur, dict):
    _w_cur = {}
for wk, wv in _w_def.items():
    if wk not in _w_cur or not isinstance(_w_cur[wk], dict):
        _w_cur[wk] = wv.copy()
    else:
        for fk, fv in wv.items():
            _w_cur[wk].setdefault(fk, fv)
state["hudcfg"]["widgets"] = _w_cur

for b in state.get("binds", []):
    if isinstance(b.get("t"), str):
        b["t"] = [b["t"]]
    b.setdefault("seq", False)
    b.setdefault("delay", 700)

for b in state.get("instant", []):
    b["k"] = b["k"].replace("num ", "Numpad")
    if b["k"].startswith("f"):
        b["k"] = b["k"].upper()
    if isinstance(b.get("t"), str):
        b["t"] = [b["t"]]
    b.setdefault("seq", False)
    b.setdefault("delay", 700)

ST = {"log": {}, "use": {}, "time": {}}
_loaded_stats = safe_json_load(STATS_FILE, {})
if isinstance(_loaded_stats, dict):
    ST.update(_loaded_stats)
for _k in ("log", "use", "time"):
    if not isinstance(ST.get(_k), dict):
        ST[_k] = {}

# ============================================================
# ZMIENNE RUNTIME
# ============================================================

panel_window = None
ai_popup_window = None
last_game_hwnd = None
view = [False, 0]
capturing = False
busy = False
buf = ""
buf_last_time = 0.0
chat_open = False

edit_mode = False
notify_info = {"seq": 0, "name": "", "today": 0, "goal": 0, "ts": 0.0}
BUF_TIMEOUT = 2.0


def set_busy(val: bool):
    global busy
    with busy_lock:
        busy = val


def is_busy() -> bool:
    with busy_lock:
        return busy


# ============================================================
# ASYSTENT AI (GEMINI + BAZA WIEDZY + ZDJĘCIA)
# ============================================================


def build_knowledge_context() -> str:
    with lock:
        kb_items = list(state.get("kb", []))
        base_prompt = state.get("ai", {}).get("prompt", _defaults["ai"]["prompt"])

    sections = [base_prompt]
    if kb_items:
        sections.append("\n=== BAZA WIEDZY / ZASADY SERWERA ===")
        for item in kb_items:
            title = (item.get("title") or "Notatka").strip()
            text = (item.get("text") or "").strip()
            if text:
                sections.append(f"\n--- {title} ---\n{text}")
    else:
        sections.append(
            "\n(Brak dodatkowych notatek w Bazie Wiedzy – oprzyj się na ogólnej wiedzy o serwerach "
            "Majestic RP / GTA V RP i zaznacz, jeśli brakuje konkretnego taryfikatora)."
        )

    return "\n".join(sections)


KB_FILE_FORMAT = "binder-kb"


class KbFileError(Exception):
    """Plik wybrany do importu nie wygląda na bazę wiedzy."""


def kb_parse(raw) -> list:
    """Z wczytanego JSON-a (plik eksportu, baza_wiedzy_start.json albo cały binds.json) wyciąga notatki."""
    items = raw.get("kb") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise KbFileError("To nie jest plik z bazą wiedzy (brak listy notatek).")
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "")
        if text.strip():
            out.append({**it, "title": (str(it.get("title") or "").strip() or "Notatka"), "text": text})
    return out


def kb_merge(new_items: list) -> dict:
    """Dodaje notatki do bazy. Taka sama treść (pod dowolnym tytułem) = pomijamy.
    Ten sam tytuł, ale inna treść = dopisujemy jako 'Tytuł (import)'. Własnych notatek nic nie nadpisuje."""
    with lock:
        kb = state.setdefault("kb", [])
        seen_text = {(x.get("text") or "").strip() for x in kb}
        titles = {(x.get("title") or "").strip().lower() for x in kb}
        added = renamed = skipped = 0
        for it in new_items:
            body = it["text"].strip()
            if body in seen_text:
                skipped += 1
                continue
            title = it["title"]
            if title.lower() in titles:
                n, candidate = 1, f"{title} (import)"
                while candidate.lower() in titles:
                    n += 1
                    candidate = f"{title} (import {n})"
                title = candidate
                renamed += 1
            kb.append({**it, "title": title})
            seen_text.add(body)
            titles.add(title.lower())
            added += 1
        if added:
            if DATA_FILE.exists():   # kopia na wszelki wypadek, jedna, nadpisywana przy kolejnym imporcie
                shutil.copy2(DATA_FILE, DATA_DIR / "binds.przed_importem.json")
            atomic_json_write(DATA_FILE, state)
    return {"added": added, "renamed": renamed, "skipped": skipped}


def _decode_image_part(image_data_url: str):
    if not image_data_url or not HAS_GENAI:
        return None
    raw = image_data_url.strip()
    mime = "image/png"
    b64_part = raw
    if raw.startswith("data:"):
        header, _, b64_part = raw.partition(",")
        m = re.match(r"data:([a-zA-Z0-9/+.-]+);base64", header)
        if m:
            mime = m.group(1)
    img_bytes = base64.b64decode(b64_part)
    if not img_bytes:
        return None
    return types.Part.from_bytes(data=img_bytes, mime_type=mime)


def ask_gemini(question: str, include_uid: bool = True, image_data_url: str = "") -> dict:
    if not HAS_GENAI:
        return {
            "ok": False,
            "error": "Brak biblioteki google-genai. Wpisz w terminalu: py -m pip install google-genai",
        }

    api_key = load_ai_key()
    if not api_key:
        return {
            "ok": False,
            "error": "Brak klucza API Gemini. Ustaw go w zakładce Ustawienia -> Asystent AI.",
        }

    q = (question or "").strip()
    img_part = _decode_image_part(image_data_url) if image_data_url else None
    if not q and not img_part:
        return {"ok": False, "error": "Wpisz pytanie lub załącz zdjęcie."}

    uid_ctx = ""
    if include_uid:
        uinfo = uid_catcher.info()
        scanned_at = uinfo.get("scanned", 0)
        if scanned_at and (time.time() - scanned_at) <= 60.0 and uinfo.get("uid"):
            uid_ctx = (
                f"\n[Kontekst z Łapacza UID: aktualnie namierzony gracz ma UID {uinfo.get('uid')} "
                f"(nick: {uinfo.get('nick') or 'nieznany'}). Jeśli odpowiedź zawiera komendę kary, podstaw to UID.]"
            )

    with lock:
        model_name = state.get("ai", {}).get("model", "gemini-3.8-flash") or "gemini-3.8-flash"
    if model_name.startswith("gemini-2."):
        model_name = "gemini-3.8-flash"

    sys_inst = build_knowledge_context()
    prompt_text = (q or "Przeanalizuj załączony obraz pod kątem regulaminu serwera i ewentualnych kar.") + uid_ctx
    contents = [img_part, prompt_text] if img_part else prompt_text

    try:
        client = genai.Client(api_key=api_key)
        cfg = types.GenerateContentConfig(system_instruction=sys_inst, temperature=0.2)
        attempts = [model_name, model_name, "gemini-3.5-flash-lite"]
        resp = None
        for i, name in enumerate(attempts):
            try:
                resp = client.models.generate_content(model=name, contents=contents, config=cfg)
                break
            except Exception as e:
                if "503" not in str(e) or i == len(attempts) - 1:
                    raise
                log.warning("Gemini przeciążony (%s), ponawiam", name)
                time.sleep(1.5)
        answer = ((resp.text if resp else "") or "").strip()
        if not answer:
            return {"ok": False, "error": "Model zwrócił pustą odpowiedź."}

        cmds = []
        for m in re.finditer(r"`(/[a-zA-Z0-9_]+[^`\n]*)`", answer):
            c = m.group(1).strip()
            if c not in cmds:
                cmds.append(c)
        for line in answer.splitlines():
            clean = line.strip().lstrip("-*•> ").strip("`")
            if clean.startswith("/") and len(clean) > 2 and clean not in cmds:
                cmds.append(clean)

        return {"ok": True, "text": answer, "commands": cmds[:4]}
    except Exception as e:
        log.exception("ask_gemini error")
        return {"ok": False, "error": f"Błąd API Gemini: {e}"}


# ============================================================
# STATYSTYKI
# ============================================================


def keep_stats():
    with lock:
        atomic_json_write(STATS_FILE, ST)


def push_notify(c=None):
    with lock:
        counters = state.get("counters") or []
        if c is None:
            c = next(
                (x for x in counters if x.get("id") == "rep"),
                counters[0] if counters else {"id": "rep", "name": "Reporty"},
            )
        today = time.strftime("%Y-%m-%d")
        n = sum(
            1 for t in ST["log"].get(c.get("id", ""), [])
            if time.strftime("%Y-%m-%d", time.localtime(t)) == today
        )
        main_id = (next((x for x in counters if x.get("id") == "rep"), counters[0]) if counters else {}).get("id")
        is_main = bool(main_id) and c.get("id") == main_id
        notify_info.update(
            seq=notify_info["seq"] + 1,
            name=c.get("name", "Report"),
            today=n,
            goal=max(1, int(state.get("goal", 30))) if is_main else 0,
            ts=time.time(),
        )
    if state["hudcfg"].get("nsound"):
        threading.Thread(
            target=lambda: winsound.MessageBeep(winsound.MB_ICONASTERISK),
            daemon=True,
        ).start()


def record(trig: str):
    with lock:
        ST["use"][trig] = ST["use"].get(trig, 0) + 1
        hit = None
        for c in state["counters"]:
            if trig.lower() in [x.lower() for x in c.get("binds", [])]:
                ST["log"].setdefault(c["id"], []).append(time.time())
                if hit is None:
                    hit = c
        keep_stats()
        if hit is not None:
            push_notify(hit)


def clock_loop():
    ticks = 0
    while True:
        time.sleep(1)
        try:
            with lock:
                d = time.strftime("%Y-%m-%d")
                ST["time"][d] = ST["time"].get(d, 0) + 1
                ticks += 1
                if ticks >= 30:
                    ticks = 0
                    keep_stats()
        except Exception:
            log.exception("clock_loop")


# ============================================================
# DETEKCJA GRY
# ============================================================


def in_game() -> bool:
    global last_game_hwnd
    try:
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        fg = u.GetForegroundWindow()
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        h = k.OpenProcess(0x1000, False, pid.value)
        if not h:
            return False
        name = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(520)
        k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size))
        k.CloseHandle(h)
        low = name.value.lower()
        matched = any(low.endswith(proc) for proc in GAME_PROCESSES)
        if matched:
            last_game_hwnd = fg
        return matched
    except Exception:
        log.exception("in_game")
        return False


def own_window() -> bool:
    try:
        u = ctypes.windll.user32
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        return pid.value == os.getpid()
    except Exception:
        return False


def focus_game_and_paste(cmd: str, send_enter: bool = False):
    """Przełącza fokus na okno gry (jeśli jest otwarte), otwiera czat i wkleja komendę."""
    def _worker():
        try:
            if last_game_hwnd and user32.IsWindow(last_game_hwnd):
                user32.ShowWindow(last_game_hwnd, 9)
                user32.SetForegroundWindow(last_game_hwnd)
                time.sleep(0.18)
                keyboard.send("t")
                time.sleep(0.16)
                paste_text(cmd)
                if send_enter:
                    time.sleep(0.05)
                    keyboard.send("enter")
            else:
                _set_clipboard_text(cmd)
        except Exception:
            log.exception("focus_game_and_paste")

    threading.Thread(target=_worker, daemon=True).start()


# ============================================================
# SZYBKIE OKIENKO ASYSTENTA AI NAD GRĄ (POPUP Z NAKŁADKI HUD)
# ============================================================



def open_ai_popup():
    global ai_popup_window
    if ai_popup_window:
        try:
            ai_popup_window.restore()
            ai_popup_window.show()
            return
        except Exception:
            ai_popup_window = None

    with lock:
        wc = state["hudcfg"]["widgets"].get("w_ai", {"x": 516, "y": 24})
        px = int(wc.get("x", 516))
        py = int(wc.get("y", 24)) + 54

    sw = max(800, user32.GetSystemMetrics(78))
    sh = max(600, user32.GetSystemMetrics(79))
    vx = user32.GetSystemMetrics(76)
    vy = user32.GetSystemMetrics(77)

    w, h = 450, 330
    px = max(vx + 10, min(vx + sw - w - 10, px))
    py = max(vy + 10, min(vy + sh - h - 10, py))

    def _create():
        global ai_popup_window
        try:
            win = webview.create_window(
                "Asystent AI",
                html=load_ui("ai_popup"),
                js_api=Api(),
                width=w,
                height=h,
                x=px,
                y=py,
                frameless=True,
                on_top=True,
                transparent=True,
                easy_drag=True,
            )

            def _on_closed():
                global ai_popup_window
                ai_popup_window = None

            win.events.closed += _on_closed
            ai_popup_window = win
        except Exception:
            log.exception("open_ai_popup")

    threading.Thread(target=_create, daemon=True).start()


def close_ai_popup():
    global ai_popup_window
    if ai_popup_window:
        try:
            ai_popup_window.destroy()
        except Exception:
            pass
        ai_popup_window = None


# ============================================================
# NATYWNY SILNIK NAKŁADKI GDI+ (WIN32 PER-PIXEL ALPHA OVERLAY)
# ============================================================

gdi32 = ctypes.windll.gdi32
gdiplus = ctypes.windll.gdiplus

WNDPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", wintypes.UINT),
        ("DebugEventCallback", ctypes.c_void_p),
        ("SuppressBackgroundThread", wintypes.BOOL),
        ("SuppressExternalCodecs", ctypes.c_void_p),
    ]


class RectF(ctypes.Structure):
    _fields_ = [
        ("X", ctypes.c_float),
        ("Y", ctypes.c_float),
        ("Width", ctypes.c_float),
        ("Height", ctypes.c_float),
    ]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(POINT), wintypes.COLORREF,
    ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
user32.UpdateLayeredWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
]
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

gdiplus.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(GdiplusStartupInput), ctypes.c_void_p]
gdiplus.GdipCreateFromHDC.argtypes = [wintypes.HDC, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteGraphics.argtypes = [ctypes.c_void_p]
gdiplus.GdipSetSmoothingMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetTextRenderingHint.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipGraphicsClear.argtypes = [ctypes.c_void_p, wintypes.DWORD]
gdiplus.GdipCreateSolidFill.argtypes = [wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteBrush.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreatePen1.argtypes = [wintypes.DWORD, ctypes.c_float, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeletePen.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreatePath.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeletePath.argtypes = [ctypes.c_void_p]
gdiplus.GdipAddPathArc.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipAddPathRectangle.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipClosePathFigure.argtypes = [ctypes.c_void_p]
gdiplus.GdipFillPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
gdiplus.GdipDrawPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
gdiplus.GdipFillEllipse.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float]
gdiplus.GdipSetClipPath.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipResetClip.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateFontFamilyFromName.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteFontFamily.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateFont.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteFont.argtypes = [ctypes.c_void_p]
gdiplus.GdipCreateStringFormat.argtypes = [ctypes.c_int, wintypes.LANGID, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipDeleteStringFormat.argtypes = [ctypes.c_void_p]
gdiplus.GdipSetStringFormatAlign.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetStringFormatLineAlign.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipSetStringFormatFlags.argtypes = [ctypes.c_void_p, ctypes.c_int]
gdiplus.GdipDrawString.argtypes = [
    ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p,
    ctypes.POINTER(RectF), ctypes.c_void_p, ctypes.c_void_p,
]


def _argb(hex_color: str, alpha: int = 255) -> int:
    s = (hex_color or "#140b10").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        s = "140b10"
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
    except ValueError:
        r, g, b = 20, 11, 16
    a = max(0, min(255, int(alpha)))
    return ((a & 0xFF) << 24) | ((r & 0xFF) << 16) | ((g & 0xFF) << 8) | (b & 0xFF)


def _tint(hex_color: str, f: float = 0.5) -> str:
    """Jaśniejszy odcień koloru (domieszka bieli)."""
    v = _argb(hex_color)
    return "#" + "".join(f"{int(c + (255 - c) * f):02x}" for c in ((v >> 16) & 255, (v >> 8) & 255, v & 255))


def _round_rect_path(x: float, y: float, w: float, h: float, r: float):
    path = ctypes.c_void_p()
    gdiplus.GdipCreatePath(0, ctypes.byref(path))
    r = max(0.0, min(r, w / 2.0 - 0.5, h / 2.0 - 0.5))
    if r < 1.0:
        gdiplus.GdipAddPathRectangle(path, x, y, w, h)
    else:
        d = r * 2.0
        gdiplus.GdipAddPathArc(path, x, y, d, d, 180.0, 90.0)
        gdiplus.GdipAddPathArc(path, x + w - d, y, d, d, 270.0, 90.0)
        gdiplus.GdipAddPathArc(path, x + w - d, y + h - d, d, d, 0.0, 90.0)
        gdiplus.GdipAddPathArc(path, x, y + h - d, d, d, 90.0, 90.0)
        gdiplus.GdipClosePathFigure(path)
    return path


def _draw_text(g, text: str, font, brush, x: float, y: float, w: float, h: float, align: int = 1, valign: int = 1):
    fmt = ctypes.c_void_p()
    gdiplus.GdipCreateStringFormat(0, 0, ctypes.byref(fmt))
    gdiplus.GdipSetStringFormatAlign(fmt, align)
    gdiplus.GdipSetStringFormatLineAlign(fmt, valign)
    gdiplus.GdipSetStringFormatFlags(fmt, 0x00001000)
    rect = RectF(float(x), float(y), float(w), float(h))
    gdiplus.GdipDrawString(g, text, -1, font, ctypes.byref(rect), fmt, brush)
    gdiplus.GdipDeleteStringFormat(fmt)


def _words_left(n: int) -> str:
    if n == 1:
        return "został jeszcze 1 report"
    few = (n % 10 >= 2) and (n % 10 <= 4) and (n % 100 < 12 or n % 100 > 14)
    return f"zostały jeszcze {n} reporty" if few else f"zostało jeszcze {n} reportów"


def _fill(g, x, y, w, h, r, color):
    path = _round_rect_path(x, y, w, h, r)
    brush = ctypes.c_void_p()
    gdiplus.GdipCreateSolidFill(color, ctypes.byref(brush))
    gdiplus.GdipFillPath(g, brush, path)
    gdiplus.GdipDeleteBrush(brush)
    gdiplus.GdipDeletePath(path)


def _text(g, fam, text, size, color, x, y, w, h, bold=1, align=0):
    font, brush = ctypes.c_void_p(), ctypes.c_void_p()
    gdiplus.GdipCreateFont(fam, size, bold, 2, ctypes.byref(font))
    gdiplus.GdipCreateSolidFill(color, ctypes.byref(brush))
    _draw_text(g, text, font, brush, x, y, w, h, align=align, valign=1)
    gdiplus.GdipDeleteBrush(brush)
    gdiplus.GdipDeleteFont(font)


def _draw_uid(g, fam, info, x, y, w, h, s, acc, op, hover):
    """Karta Łapacza UID z animacjami; hover to 'uid', 'nick' albo None."""
    now = time.time()
    a = lambda color, f=1.0: _argb(color, int(op * f))

    scanned_at = info.get("scanned", 0)
    age = now - scanned_at
    expired = (scanned_at > 0 and age > 30.0)

    warn = info.get("unsure") and not expired
    tone = "#ffb224" if warn else acc

    if age < 1.6:
        pen = ctypes.c_void_p()
        fade = (1 - age / 1.6) * (0.6 + 0.4 * abs(((age * 3) % 2) - 1))
        gdiplus.GdipCreatePen1(a(tone, fade), 6 * s, 2, ctypes.byref(pen))
        path = _round_rect_path(x + s, y + s, w - 2 * s, h - 2 * s, 20 * s)
        gdiplus.GdipDrawPath(g, pen, path)
        gdiplus.GdipDeletePath(path)
        gdiplus.GdipDeletePen(pen)

    pulse = abs(((now * 0.9) % 2) - 1)
    for d, f in ((13 + 5 * pulse, 0.25), (7, 1.0)):
        _fill(g, x + (19 - d / 2) * s, y + (16 - d / 2) * s, d * s, d * s, d * s / 2, a(tone, f))
    title = "SKANUJĘ…" if info.get("busy") else ("SPRAWDŹ W GRZE" if warn else "ŁAPACZ UID")
    _text(g, fam, title, 11 * s, a(tone), x + 30 * s, y + 7 * s, 160 * s, 18 * s)
    scan_time = "" if expired else info.get("time", "")
    _text(g, fam, scan_time, 11 * s, a("#a59fb8"), x + w - 90 * s, y + 7 * s, 76 * s, 18 * s, 0, 2)
    if info.get("busy"):
        pos = (now * 1.4) % 1
        _fill(g, x + (12 + pos * 200) * s, y + 27 * s, 60 * s, 2.5 * s, s, a(acc))

    copied_key, copied_at = info.get("copied") or ("", 0)
    for i, (key, label, top, hh, size) in enumerate((("uid", "UID", 32, 33, 20), ("nick", "NICK", 69, 24, 14))):
        t = max(0.0, min(1.0, (age - i * 0.12) / 0.45))
        dx = (1 - t) ** 3 * 46 * s
        alpha = 0.2 + 0.8 * t
        rx, ry, rw, rh = x + 10 * s + dx, y + top * s, w - 20 * s - dx, hh * s
        since = now - copied_at
        done = copied_key == key and since < 1.4
        raw_val = None if expired else info.get(key)
        _fill(g, rx, ry, rw, rh, 10 * s, a("#ffffff", (0.17 if hover == key and raw_val else 0.07) * alpha))
        if done:
            _fill(g, rx, ry, rw * min(1.0, since / 0.3), rh, 10 * s, a("#2fbf87", 0.75 * min(1.0, (1.4 - since) / 0.5)))
        if hover == key and raw_val:
            _fill(g, rx + 3 * s, ry + 6 * s, 3 * s, rh - 12 * s, 1.5 * s, a(acc))
        _text(g, fam, label, 10 * s, a(acc, alpha), rx + 12 * s, ry, 34 * s, rh)
        value = raw_val or ("—" if key == "uid" else "brak skanu")
        _text(g, fam, value, size * s, a("#ffffff", alpha), rx + 48 * s, ry, rw - 56 * s, rh)
        note = "✓ skopiowano" if done else ("kliknij, by kopiować" if hover == key and raw_val else "")
        if note:
            _text(g, fam, note, 10 * s, a("#ffffff"), rx, ry, rw - 10 * s, rh, 0, 2)


gdiplus.GdipCreatePen2.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
gdiplus.GdipCreateLineBrushFromRect.argtypes = [
    ctypes.POINTER(RectF), wintypes.DWORD, wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
]


def _shine(g, path, x, y, w, h, s, acc, op, now, index):
    """Płynąca gradientowa ramka i przelatujący błysk."""
    span = max(40.0, w * 0.6)
    rect = RectF(x + (now * 90 * s) % (span * 2), y, span, h)
    for width, strength in ((7.0, 0.16), (4.0, 0.3), (1.8, 1.0)):
        brush, pen = ctypes.c_void_p(), ctypes.c_void_p()
        gdiplus.GdipCreateLineBrushFromRect(
            ctypes.byref(rect),
            _argb(acc, int(op * strength)),
            _argb(_tint(acc, 0.85), int(op * strength)),
            0,
            3,
            ctypes.byref(brush),
        )
        gdiplus.GdipCreatePen2(brush, width * s, 2, ctypes.byref(pen))
        gdiplus.GdipDrawPath(g, pen, path)
        gdiplus.GdipDeletePen(pen)
        gdiplus.GdipDeleteBrush(brush)

    pos = ((now + index * 0.35) % 4.0) / 0.9
    if pos < 1:
        gdiplus.GdipSetClipPath(g, path, 0)
        sx = x - 40 * s + (w + 80 * s) * pos
        for i in range(-4, 5):
            _fill(g, sx + i * 4 * s, y, 4 * s, h, 0, _argb("#ffffff", int(op * 0.13 * (1 - abs(i) / 5))))
        gdiplus.GdipResetClip(g)


class NativeHudEngine:
    """Pojedyncze, natywne okno GDI+ z obsługą przeciągania i klikania widżetów na żywo."""

    def __init__(self):
        self.hwnd = None
        self._wndproc_ref = None
        self._drag_wkey = None
        self._drag_start_pt = (0, 0)
        self._drag_orig_xy = (0, 0)
        self._widget_rects = {}
        self._visible = False
        self._last_render_sig = None
        self._shown_at = 0.0
        self._count, self._bump_at, self._prog = None, 0.0, 0.0

    def _hit_test(self, sx: int, sy: int):
        for wkey in reversed(list(WIDGET_DEFS.keys())):
            rc = self._widget_rects.get(wkey)
            if rc:
                rx, ry, rw, rh = rc
                if rx <= sx <= rx + rw and ry <= sy <= ry + rh:
                    return wkey
        return None

    def _uid_zone(self, sx, sy):
        rc = self._widget_rects.get("w_uid")
        if not rc:
            return None
        info = uid_catcher.info()
        if not info.get("scanned") or (time.time() - info.get("scanned", 0)) > 30.0:
            return None
        rx, ry, rw, rh = rc
        k = rh / 98.0
        if not rx + 10 * k <= sx <= rx + rw - 10 * k:
            return None
        row = (sy - ry) / k
        return "uid" if 32 <= row <= 65 else ("nick" if 69 <= row <= 93 else None)

    def _ai_hover(self, sx: int, sy: int) -> bool:
        rc = self._widget_rects.get("w_ai")
        if not rc:
            return False
        rx, ry, rw, rh = rc
        return rx <= sx <= rx + rw and ry <= sy <= ry + rh

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        WM_LBUTTONDOWN = 0x0201
        WM_MOUSEMOVE = 0x0200
        WM_LBUTTONUP = 0x0202
        WM_CAPTURECHANGED = 0x0215

        if msg == WM_LBUTTONDOWN and not edit_mode:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            if self._ai_hover(pt.x, pt.y):
                open_ai_popup()
                return 0
            key = self._uid_zone(pt.x, pt.y)
            if key:
                uid_catcher.copy(key)
                return 0

        if msg == WM_LBUTTONDOWN and edit_mode:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            hit = self._hit_test(pt.x, pt.y)
            if hit:
                self._drag_wkey = hit
                self._drag_start_pt = (pt.x, pt.y)
                with lock:
                    wc = state["hudcfg"]["widgets"].get(hit, {})
                    self._drag_orig_xy = (int(wc.get("x", 0)), int(wc.get("y", 0)))
                user32.SetCapture(hwnd)
                return 0

        elif msg == WM_MOUSEMOVE and self._drag_wkey:
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx = pt.x - self._drag_start_pt[0]
            dy = pt.y - self._drag_start_pt[1]
            with lock:
                w = state["hudcfg"]["widgets"].get(self._drag_wkey)
                if w:
                    w["x"] = self._drag_orig_xy[0] + dx
                    w["y"] = self._drag_orig_xy[1] + dy
            self._last_render_sig = None
            return 0

        elif msg in (WM_LBUTTONUP, WM_CAPTURECHANGED) and self._drag_wkey:
            self._drag_wkey = None
            user32.ReleaseCapture()
            with lock:
                atomic_json_write(DATA_FILE, state)
            self._last_render_sig = None
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def create_window(self):
        token = ctypes.c_void_p()
        si = GdiplusStartupInput(1, None, False, False)
        gdiplus.GdiplusStartup(ctypes.byref(token), ctypes.byref(si), None)

        hinst = kernel32.GetModuleHandleW(None)
        cls_name = "MajesticNativeHudOverlay_v3"
        self._wndproc_ref = WNDPROC(self._wnd_proc)

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.style = 0
        wc.lpfnWndProc = self._wndproc_ref
        wc.hInstance = hinst
        wc.hCursor = user32.LoadCursorW(None, 32646)
        wc.lpszClassName = cls_name
        user32.RegisterClassExW(ctypes.byref(wc))

        WS_POPUP = 0x80000000
        WS_EX_LAYERED = 0x00080000
        WS_EX_TOPMOST = 0x00000008
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TRANSPARENT = 0x00000020

        vx = user32.GetSystemMetrics(76)
        vy = user32.GetSystemMetrics(77)
        vw = max(800, user32.GetSystemMetrics(78))
        vh = max(600, user32.GetSystemMetrics(79))

        ex_style = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT
        self.hwnd = user32.CreateWindowExW(
            ex_style,
            cls_name,
            "MajesticHUD",
            WS_POPUP,
            vx,
            vy,
            vw,
            vh,
            None,
            None,
            hinst,
            None,
        )

    def render_frame(self):
        if not self.hwnd:
            return

        with lock:
            c = state["hudcfg"]
            widgets = {k: v.copy() for k, v in c.get("widgets", {}).items()}
            hud_on = bool(state.get("hud", True))
            binds_on = bool(state.get("on", True))
            goal = max(1, int(state.get("goal", 30)))
            game_only = bool(state.get("gameOnly", True))
            opacity = max(40, min(255, int(c.get("opacity", 235))))
            radius_pct = max(0, min(100, int(c.get("radius", 100))))
            acc_hex = c.get("acc", "#ff2d6a")
            bg_hex = c.get("bg", "#140b10")
            n_enabled = bool(c.get("notify", True))
            n_dur = max(1.0, float(c.get("ntime", 3)))
            n_text = str(c.get("ntext", "Dostałeś report!") or "Dostałeś report!")
            n_acc = c.get("nacc", "#ff2d6a")
            n_bg = c.get("nbg", "#140b10")

            counters = state.get("counters") or []
            counter = next(
                (x for x in counters if x.get("id") == "rep"),
                counters[0] if counters else {"id": "rep", "name": "Reporty"},
            )
            log_list = ST["log"].get(counter.get("id", ""), [])
            today_str = time.strftime("%Y-%m-%d")
            today_cnt = sum(1 for t in log_list if time.strftime("%Y-%m-%d", time.localtime(t)) == today_str)
            total_cnt = len(log_list)
            sec_today = int(ST["time"].get(today_str, 0))

        now_t = time.time()
        game_ok = (not game_only) or in_game()
        is_edit = bool(edit_mode)

        active_widgets = []
        for wkey, wdef in WIDGET_DEFS.items():
            wc = widgets.get(wkey, {"on": True, "x": wdef["dx"], "y": wdef["dy"], "scale": 100})
            if not wc.get("on", True):
                continue
            if wkey == "notify":
                age = now_t - notify_info["ts"] if notify_info["seq"] else 999.0
                if is_edit or (n_enabled and notify_info["seq"] > 0 and age < n_dur and game_ok):
                    active_widgets.append((wkey, wdef, wc))
            else:
                if is_edit or (hud_on and game_ok):
                    active_widgets.append((wkey, wdef, wc))

        if not active_widgets:
            if self._visible:
                user32.ShowWindow(self.hwnd, 0)
                self._visible = False
                self._widget_rects.clear()
                self._last_render_sig = None
            return

        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        ex = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
        cursor = POINT()
        user32.GetCursorPos(ctypes.byref(cursor))
        hover = None if is_edit else self._uid_zone(cursor.x, cursor.y)
        ai_hov = False if is_edit else self._ai_hover(cursor.x, cursor.y)
        want_ex = (ex & ~WS_EX_TRANSPARENT) if (is_edit or hover or ai_hov) else (ex | WS_EX_TRANSPARENT)
        if want_ex != ex:
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, want_ex)

        vx = user32.GetSystemMetrics(76)
        vy = user32.GetSystemMetrics(77)
        vw = max(800, user32.GetSystemMetrics(78))
        vh = max(600, user32.GetSystemMetrics(79))

        rects = {}
        min_x, min_y = vx + vw, vy + vh
        max_x, max_y = vx, vy

        for wkey, wdef, wc in active_widgets:
            scl = max(50, min(220, int(wc.get("scale", 100)))) / 100.0
            w = max(32, int(round(wdef["w"] * scl)))
            h = max(24, int(round(wdef["h"] * scl)))
            px = max(vx, min(vx + vw - w, int(wc.get("x", wdef["dx"]))))
            py = max(vy, min(vy + vh - h, int(wc.get("y", wdef["dy"]))))
            rects[wkey] = (px, py, w, h, scl)
            min_x = min(min_x, px - 4)
            min_y = min(min_y, py - 4)
            max_x = max(max_x, px + w + 4)
            max_y = max(max_y, py + h + 4)

        self._widget_rects = {k: (v[0], v[1], v[2], v[3]) for k, v in rects.items()}

        box_w = max(16, max_x - min_x)
        box_h = max(16, max_y - min_y)

        n_age_step = int((now_t - notify_info["ts"]) * 20) if notify_info["seq"] else -1
        uid_info = uid_catcher.info()
        uid_expired = bool(uid_info.get("scanned", 0) > 0 and (now_t - uid_info.get("scanned", 0)) > 30.0)
        if not self._visible:
            self._shown_at = now_t
        if self._count is not None and today_cnt != self._count:
            self._bump_at = now_t
        self._count = today_cnt
        target = min(1.0, today_cnt / float(goal))
        self._prog += (target - self._prog) * 0.12
        moving = now_t - self._shown_at < 0.9 or now_t - self._bump_at < 1.2 or abs(target - self._prog) > 0.004
        sig = (
            int(now_t * (30 if moving else 10)),
            tuple(sorted(uid_info.items())),
            uid_expired,
            hover,
            ai_hov,
            int(now_t * (30 if uid_info.get("busy") or now_t - max(uid_info.get("scanned", 0), (uid_info.get("copied") or ("", 0))[1]) < 2 else 12)),
            min_x,
            min_y,
            box_w,
            box_h,
            tuple((k, v) for k, v in sorted(rects.items())),
            today_cnt,
            total_cnt,
            goal,
            binds_on,
            sec_today,
            opacity,
            radius_pct,
            acc_hex,
            bg_hex,
            n_text,
            n_acc,
            n_bg,
            notify_info["seq"],
            n_age_step if not is_edit else 0,
            is_edit,
            self._drag_wkey,
            int(now_t * 20),
        )

        if not self._visible:
            user32.ShowWindow(self.hwnd, 8)
            self._visible = True

        user32.SetWindowPos(self.hwnd, -1, min_x, min_y, box_w, box_h, 0x0010 | 0x0040)

        if sig == self._last_render_sig:
            return
        self._last_render_sig = sig

        hdc_screen = user32.GetDC(None)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = box_w
        bmi.biHeight = -box_h
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

        g = ctypes.c_void_p()
        gdiplus.GdipCreateFromHDC(hdc_mem, ctypes.byref(g))
        gdiplus.GdipSetSmoothingMode(g, 4)
        gdiplus.GdipSetTextRenderingHint(g, 5)
        gdiplus.GdipGraphicsClear(g, 0x00000000)

        fam = ctypes.c_void_p()
        gdiplus.GdipCreateFontFamilyFromName("Segoe UI", None, ctypes.byref(fam))

        for index, (wkey, wdef, wc) in enumerate(active_widgets):
            px, py, w, h, scl = rects[wkey]
            lx = float(px - min_x)
            ly = float(py - min_y)
            fw = float(w)
            fh = float(h)

            is_notif = (wkey == "notify")
            cur_acc = n_acc if is_notif else acc_hex
            cur_bg = n_bg if is_notif else bg_hex

            alpha_mult = 1.0
            if is_notif and not is_edit and notify_info["seq"] > 0:
                age = now_t - notify_info["ts"]
                if age < 0.25:
                    alpha_mult = max(0.05, age / 0.25)
                elif age > n_dur - 0.35:
                    alpha_mult = max(0.0, (n_dur - age) / 0.35)

            slide = 0.0
            intro = max(0.0, min(1.0, (now_t - self._shown_at - index * 0.07) / 0.4))
            if not is_edit:
                alpha_mult *= intro
                ly += (1 - intro) ** 3 * 16
                if is_notif:
                    slide = (1 - min(1.0, (now_t - notify_info["ts"]) / 0.4)) ** 3 * fw * 0.3
                    lx += slide
            eff_opacity = int(opacity * alpha_mult)
            rad = (fh / 2.0) * (radius_pct / 100.0)
            if wkey == "w_uid":
                rad = 22.0 * scl * (radius_pct / 100.0)

            for grow, strength in ((4.0, 0.12), (2.0, 0.22)):
                _fill(g, lx - grow / 2, ly + grow, fw + grow, fh, rad + grow / 2, _argb("#000000", int(eff_opacity * strength)))
            _fill(g, lx - 1.5 * scl, ly - 1.5 * scl, fw + 3.0 * scl, fh + 3.0 * scl, rad + 1.5 * scl, _argb(cur_acc, int(eff_opacity * 0.14)))
            path_bg = _round_rect_path(lx, ly, fw, fh, rad)
            brush_bg = ctypes.c_void_p()
            gdiplus.GdipCreateSolidFill(_argb(cur_bg, eff_opacity), ctypes.byref(brush_bg))
            gdiplus.GdipFillPath(g, brush_bg, path_bg)
            gdiplus.GdipDeleteBrush(brush_bg)

            gdiplus.GdipSetClipPath(g, path_bg, 0)
            _fill(g, lx, ly, fw, fh * 0.48, 0, _argb("#ffffff", int(eff_opacity * (0.14 if (wkey == "w_ai" and ai_hov) else 0.065))))
            _fill(g, lx, ly, fw * 0.55, fh, 0, _argb(cur_acc, int(eff_opacity * (0.22 if (wkey == "w_ai" and ai_hov) else 0.09))))
            if wkey == "w_today":
                _fill(g, lx, ly + fh - 4 * scl, fw * self._prog, 4 * scl, 0, _argb(cur_acc, eff_opacity))
                shine = (now_t * 0.45) % 1.6
                if shine < 1:
                    _fill(
                        g,
                        lx + fw * self._prog * shine - 12 * scl,
                        ly + fh - 4 * scl,
                        24 * scl,
                        4 * scl,
                        2 * scl,
                        _argb("#ffffff", int(eff_opacity * 0.7)),
                    )
            if wkey in ("w_today", "w_prog", "w_left", "w_total") and now_t - self._bump_at < 1.2:
                _fill(g, lx, ly, fw, fh, 0, _argb(cur_acc, int(eff_opacity * 0.5 * (1 - (now_t - self._bump_at) / 1.2))))
            gdiplus.GdipResetClip(g)

            if wkey == "w_prog":
                pct_val = self._prog
                fill_w = fw * pct_val
                if fill_w > 1.0:
                    gdiplus.GdipSetClipPath(g, path_bg, 0)
                    brush_fill = ctypes.c_void_p()
                    gdiplus.GdipCreateSolidFill(_argb(cur_acc, int(eff_opacity * 0.42)), ctypes.byref(brush_fill))
                    path_fill = _round_rect_path(lx, ly, fill_w, fh, 0)
                    gdiplus.GdipFillPath(g, brush_fill, path_fill)
                    gdiplus.GdipDeletePath(path_fill)
                    gdiplus.GdipDeleteBrush(brush_fill)

                    pen_bar = ctypes.c_void_p()
                    gdiplus.GdipCreatePen1(_argb(cur_acc, eff_opacity), 2.5 * scl, 2, ctypes.byref(pen_bar))
                    path_line = _round_rect_path(lx + fill_w - 1.5 * scl, ly, 2.5 * scl, fh, 0)
                    gdiplus.GdipDrawPath(g, pen_bar, path_line)
                    gdiplus.GdipDeletePath(path_line)
                    gdiplus.GdipDeletePen(pen_bar)
                    gdiplus.GdipResetClip(g)

            if is_edit:
                border_color = _argb("#ffffff", 240)
            elif wkey == "w_ai" and ai_hov:
                border_color = _argb("#ffffff", 230)
            else:
                border_color = _argb(cur_acc, eff_opacity)

            border_w = (2.0 if (self._drag_wkey == wkey or (wkey == "w_ai" and ai_hov)) else 1.35) * scl
            pen_border = ctypes.c_void_p()
            gdiplus.GdipCreatePen1(border_color, border_w, 2, ctypes.byref(pen_border))
            gdiplus.GdipDrawPath(g, pen_border, path_bg)
            if not is_edit:
                _shine(g, path_bg, lx, ly, fw, fh, scl, cur_acc, eff_opacity, now_t, index)
            gdiplus.GdipDeletePen(pen_border)
            gdiplus.GdipDeletePath(path_bg)

            f_bold = ctypes.c_void_p()
            f_big = ctypes.c_void_p()
            f_small = ctypes.c_void_p()
            gdiplus.GdipCreateFont(fam, 15.0 * scl, 1, 2, ctypes.byref(f_bold))
            gdiplus.GdipCreateFont(fam, 16.5 * scl, 1, 2, ctypes.byref(f_big))
            gdiplus.GdipCreateFont(fam, 13.0 * scl, 0, 2, ctypes.byref(f_small))

            br_white = ctypes.c_void_p()
            br_mute = ctypes.c_void_p()
            br_acc = ctypes.c_void_p()
            br_soft_acc = ctypes.c_void_p()
            gdiplus.GdipCreateSolidFill(_argb("#ffffff", eff_opacity), ctypes.byref(br_white))
            gdiplus.GdipCreateSolidFill(_argb("#d8d2e0", eff_opacity), ctypes.byref(br_mute))
            gdiplus.GdipCreateSolidFill(_argb(cur_acc, eff_opacity), ctypes.byref(br_acc))
            gdiplus.GdipCreateSolidFill(_argb(_tint(cur_acc), eff_opacity), ctypes.byref(br_soft_acc))

            if wkey == "w_today":
                left = goal - today_cnt
                rest_txt = _words_left(left) if left > 0 else "cel osiągnięty!"
                cnt_str = str(today_cnt)
                pad = 16.0 * scl
                w_rep = 66.0 * scl
                w_num = max(22.0, len(cnt_str) * 12.5 + 8.0) * scl
                _draw_text(g, "Reporty", f_bold, br_white, lx + pad, ly, w_rep, fh, align=0, valign=1)
                _draw_text(g, cnt_str, f_bold, br_soft_acc, lx + pad + w_rep, ly, w_num, fh, align=1, valign=1)
                _draw_text(
                    g,
                    rest_txt,
                    f_small,
                    br_soft_acc,
                    lx + pad + w_rep + w_num + 4 * scl,
                    ly,
                    max(40.0 * scl, fw - pad * 2 - w_rep - w_num - 4 * scl),
                    fh,
                    align=0,
                    valign=1,
                )

            elif wkey == "w_ai":
                badge_d = 24.0 * scl
                bx = lx + 11.0 * scl
                by = ly + (fh - badge_d) / 2.0
                gdiplus.GdipFillEllipse(g, br_acc, bx, by, badge_d, badge_d)
                _draw_text(g, "AI", f_small, br_white, bx, by, badge_d, badge_d, align=1, valign=1)
                _draw_text(
                    g,
                    "Asystent AI",
                    f_bold,
                    br_white,
                    bx + badge_d + 8 * scl,
                    ly,
                    fw - badge_d - 24 * scl,
                    fh,
                    align=0,
                    valign=1,
                )

            elif wkey == "w_left":
                left = goal - today_cnt
                txt = _words_left(left) if left > 0 else "Cel zrobiony!"
                _draw_text(g, txt, f_bold, br_soft_acc, lx + 10 * scl, ly, fw - 20 * scl, fh, align=1, valign=1)

            elif wkey == "w_prog":
                pct_int = min(100, int(round(today_cnt / float(goal) * 100)))
                _draw_text(g, f"Cel: {today_cnt}/{goal}", f_small, br_mute, lx + 14 * scl, ly, fw * 0.65, fh, align=0, valign=1)
                _draw_text(g, f"{pct_int}%", f_bold, br_white, lx + fw * 0.55, ly, fw * 0.45 - 14 * scl, fh, align=2, valign=1)

            elif wkey == "w_status":
                dot_d = 9.0 * scl
                dot_x = lx + 16 * scl
                dot_y = ly + (fh - dot_d) / 2.0
                br_dot = ctypes.c_void_p()
                gdiplus.GdipCreateSolidFill(_argb("#43d9a3" if binds_on else "#ff6b5e", eff_opacity), ctypes.byref(br_dot))
                gdiplus.GdipFillEllipse(g, br_dot, dot_x, dot_y, dot_d, dot_d)
                gdiplus.GdipDeleteBrush(br_dot)
                _draw_text(
                    g,
                    "Bindy ON" if binds_on else "Bindy OFF",
                    f_bold,
                    br_white,
                    dot_x + dot_d + 8 * scl,
                    ly,
                    fw - dot_d - 28 * scl,
                    fh,
                    align=0,
                    valign=1,
                )

            elif wkey == "w_uid":
                _draw_uid(g, fam, uid_info, lx, ly, fw, fh, scl, cur_acc, eff_opacity, hover)

            elif wkey == "w_total":
                _draw_text(g, "Łącznie:", f_small, br_mute, lx + 14 * scl, ly, fw * 0.55, fh, align=0, valign=1)
                _draw_text(g, str(total_cnt), f_bold, br_white, lx + fw * 0.45, ly, fw * 0.55 - 14 * scl, fh, align=2, valign=1)

            elif wkey == "w_time":
                hh = sec_today // 3600
                mm = (sec_today // 60) % 60
                ss = sec_today % 60
                _draw_text(g, f"{hh:02d}:{mm:02d}:{ss:02d}", f_big, br_white, lx + 8 * scl, ly, fw - 16 * scl, fh, align=1, valign=1)

            elif wkey == "notify":
                bd = fh - 18.0 * scl
                bx = lx + 10.0 * scl
                by = ly + (fh - bd) / 2.0
                gdiplus.GdipFillEllipse(g, br_acc, bx, by, bd, bd)
                _draw_text(g, "+1", f_big, br_white, bx, by, bd, bd, align=1, valign=1)

                tx = bx + bd + 12.0 * scl
                tw = fw - bd - 28.0 * scl
                if is_edit:
                    sub_txt = "Powiadomienie (przeciągnij myszką)"
                else:
                    g_part = f" / {notify_info['goal']}" if notify_info.get("goal") else ""
                    sub_txt = f"Dziś: {notify_info.get('today', today_cnt)}{g_part} · {notify_info.get('name', 'Reporty')}"
                _draw_text(g, n_text, f_bold, br_white, tx, ly + 8 * scl, tw, fh * 0.46, align=0, valign=2)
                _draw_text(g, sub_txt, f_small, br_mute, tx, ly + fh * 0.48, tw, fh * 0.42, align=0, valign=0)

            gdiplus.GdipDeleteFont(f_bold)
            gdiplus.GdipDeleteFont(f_big)
            gdiplus.GdipDeleteFont(f_small)
            gdiplus.GdipDeleteBrush(br_white)
            gdiplus.GdipDeleteBrush(br_mute)
            gdiplus.GdipDeleteBrush(br_acc)
            gdiplus.GdipDeleteBrush(br_soft_acc)

        gdiplus.GdipDeleteFontFamily(fam)
        gdiplus.GdipDeleteGraphics(g)

        pt_dst = POINT(min_x, min_y)
        sz_wnd = SIZE(box_w, box_h)
        pt_src = POINT(0, 0)
        blend = BLENDFUNCTION(0, 0, 255, 1)

        user32.UpdateLayeredWindow(
            self.hwnd,
            hdc_screen,
            ctypes.byref(pt_dst),
            ctypes.byref(sz_wnd),
            hdc_mem,
            ctypes.byref(pt_src),
            0,
            ctypes.byref(blend),
            2,
        )

        gdi32.SelectObject(hdc_mem, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_screen)


hud_engine = NativeHudEngine()


def overlay_thread_main():
    try:
        hud_engine.create_window()
    except Exception:
        log.exception("Nie udało się utworzyć natywnego okna nakładki")
        return

    msg = wintypes.MSG()
    PM_REMOVE = 0x0001
    while True:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            hud_engine.render_frame()
        except Exception:
            log.exception("Błąd renderowania klatki HUD")
        time.sleep(0.03)


# ============================================================
# WYSYŁANIE TEKSTU / INSTANTÓW / SEKWENCJI
# ============================================================


def get_steps_to_run(b: dict) -> list[str]:
    texts = [t.strip() for t in b.get("t", []) if t and t.strip()]
    if not texts:
        return []
    if b.get("seq", False):
        return texts
    return [random.choice(texts)]


def replace_text(length: int, b: dict):
    steps = get_steps_to_run(b)
    delay_sec = max(0.05, int(b.get("delay", 700)) / 1000.0)
    try:
        if not steps:
            return
        time.sleep(0.04)
        for _ in range(length):
            keyboard.send("backspace")
            time.sleep(0.006)

        paste_text(steps[0])

        for step in steps[1:]:
            time.sleep(0.05)
            keyboard.send("enter")
            time.sleep(delay_sec)
            keyboard.send("t")
            time.sleep(0.16)
            paste_text(step)
    except Exception:
        log.exception("replace_text")
    finally:
        set_busy(False)


def send_instant(b: dict):
    steps = get_steps_to_run(b)
    delay_sec = max(0.05, int(b.get("delay", 700)) / 1000.0)
    auto_enter = b.get("enter", True)
    try:
        if not steps:
            return
        for idx, step in enumerate(steps):
            if idx > 0:
                time.sleep(delay_sec)
            time.sleep(0.03)
            keyboard.send("t")
            time.sleep(0.16)
            paste_text(step)
            if auto_enter or idx < len(steps) - 1:
                time.sleep(0.04)
                keyboard.send("enter")
    except Exception:
        log.exception("send_instant")
    finally:
        set_busy(False)


def fire(key: str) -> bool:
    global buf
    if is_busy() or capturing or not state["on"]:
        return False
    if state["gameOnly"] and not in_game():
        return False

    for b in state["instant"]:
        texts = [t for t in b.get("t", []) if t.strip()]
        if b.get("k") == key and texts:
            set_busy(True)
            buf = ""
            try:
                record(key)
                threading.Thread(
                    target=send_instant,
                    args=(b.copy(),),
                    daemon=True,
                    name="instant",
                ).start()
            except Exception:
                set_busy(False)
                log.exception("fire thread start")
            return True
    return False


# ============================================================
# PANEL ADMINA
# ============================================================


def autofill():
    win = panel_window
    data = load_login()
    if not win or not data:
        return
    try:
        host = urlparse(state["panel"]).hostname
        url = urlparse(win.get_current_url() or "")
        if url.scheme != "https" or url.hostname != host:
            return

        js = """
        (() => {
          const d = %s, host = %s;
          let n = 0;
          const put = (el, v) => {
            if (!el || el.value) return;
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
            el.dispatchEvent(new Event('input', {bubbles: true}));
          };
          const t = setInterval(() => {
            const p = document.querySelector('input[type=password]');
            if (p && location.hostname === host) {
              put((p.form || document).querySelector('input[type=email],input[type=text],input:not([type])'), d.email);
              put(p, d.password);
            }
            if (++n > 20) clearInterval(t);
          }, 500);
        })()
        """ % (json.dumps(data), json.dumps(host))
        win.evaluate_js(js)
    except Exception:
        log.exception("autofill")


def panel_loop():
    u = ctypes.windll.user32
    last = None
    while True:
        time.sleep(0.25)
        try:
            if not panel_window or state.get("panelMode") != "inside":
                last = None
                continue

            main = u.FindWindowW(None, "Binder - Majestic RP")
            h = u.FindWindowExW(main, None, None, "Admin Panel") or u.FindWindowW(None, "Admin Panel")
            if not main or not h:
                continue

            if u.GetParent(h) != main:
                style = u.GetWindowLongW(h, -16)
                u.SetWindowLongW(h, -16, (style & ~0x80C40000) | 0x40000000)
                u.SetParent(h, main)
                last = None

            r = wintypes.RECT()
            u.GetClientRect(main, ctypes.byref(r))
            now = (h, view[0], view[1], r.right, r.bottom)
            if now != last:
                last = now
                if view[0]:
                    u.SetWindowPos(h, 0, 0, view[1], r.right, r.bottom - view[1], 0x60)
                else:
                    u.ShowWindow(h, 0)
        except Exception:
            log.exception("panel_loop")


def reload_panel():
    if panel_window:
        try:
            panel_window.evaluate_js("location.reload()")
        except Exception:
            log.exception("reload_panel")


# ============================================================
# OBSŁUGA KLAWIATURY I MYSZY
# ============================================================


def on_key(e):
    global buf, buf_last_time, capturing, chat_open

    if is_busy():
        return

    n = e.name or ""

    if n.lower() == "f5" and panel_window and own_window():
        threading.Thread(target=reload_panel, daemon=True).start()
        return

    if n.lower() == "f6" and not capturing:
        with lock:
            state["on"] = not state["on"]
            is_on = state["on"]
            atomic_json_write(DATA_FILE, state)
        log.info("Bindy: %s", "ON" if is_on else "OFF")
        threading.Thread(
            target=lambda: winsound.Beep(950 if is_on else 450, 90),
            daemon=True,
        ).start()
        return

    if n.lower() == "t" and not chat_open:
        chat_open = in_game()
    elif n in ("enter", "esc"):
        chat_open = False

    now = time.time()
    if now - buf_last_time > BUF_TIMEOUT:
        buf = ""
    buf_last_time = now

    if n == "space":
        if state["on"] and (not state["gameOnly"] or in_game()):
            for b in sorted(state["binds"], key=lambda b: -len(b["p"] + b["c"])):
                trig = (b["p"] + b["c"]).lower()
                texts = [t for t in b["t"] if t.strip()]
                if b["c"] and texts and buf.lower().endswith(trig):
                    set_busy(True)
                    try:
                        record(trig)
                        threading.Thread(
                            target=replace_text,
                            args=(len(trig) + 1, b.copy()),
                            daemon=True,
                            name="replace",
                        ).start()
                    except Exception:
                        set_busy(False)
                        log.exception("replace thread start")
                    break
        buf = ""
    elif n == "backspace":
        if keyboard.is_pressed("ctrl"):
            buf = ""
        else:
            buf = buf[:-1]
    elif len(n) == 1:
        buf = (buf + n)[-40:]
    elif n not in ("shift", "right shift", "caps lock"):
        buf = ""


def typing_key(name: str) -> bool:
    """Klawisze, które wpisują tekst lub sterują czatem - nie odpalamy ich przy otwartym czacie."""
    return not (name.startswith(("Numpad", "Mouse")) or (name[:1] == "F" and name[1:].isdigit()))


def watch_keys():
    down = set()
    while True:
        try:
            for name in {b.get("k") for b in state["instant"]}:
                vk = uid_catcher.KEYS.get(name)
                if not vk:
                    continue
                pressed = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
                on_release = 0xA0 <= vk <= 0xA5  # Shift/Ctrl/Alt zepsułyby wklejanie
                if pressed == (vk in down):
                    continue
                down.symmetric_difference_update({vk})
                if pressed != on_release and not (chat_open and typing_key(name)):
                    fire(name)
        except Exception:
            log.exception("watch_keys")
        time.sleep(0.015)


# ============================================================
# UBRANIA RZĄDOWE (pobieranie z Majestic Wiki)
# ============================================================

CLOTHES_BASE = "https://wiki.gta5majestic.com/pl/clothes"
CLOTHES_GENDERS = ("male", "female")
CLOTHES_CATS = (
    ("top", "Góra"), ("legs", "Dół"), ("undershirt", "Podkoszulki"), ("shoes", "Obuwie"),
    ("watch", "Zegarki"), ("mask", "Maski"), ("decal", "Naszywki"), ("accessory", "Akcesoria"),
    ("head", "Nakrycie głowy"), ("bag", "Plecaki"), ("glasses", "Okulary"), ("ear", "Uszy"),
    ("gloves", "Rękawice"), ("hair", "Fryzury"),
)
CL_LOCK = threading.Lock()
CL_STATE = {"running": False, "done": 0, "total": 0, "msg": "", "error": ""}

_CL_A = re.compile(
    r'<a\b[^>]*?href="([^"]*?/clothes/(male|female)/([a-z]+)/(\d+)([^"]*))"[^>]*>(.*?)</a>',
    re.S | re.I,
)
_CL_IMG = re.compile(r"<img\b[^>]*>", re.I)
_CL_HASH = re.compile(r"clothesImages(?:/|%2F)([0-9a-fA-F]+)\.webp")
_CL_ALT = re.compile(r'alt="([^"]*)"')
_CL_TEX = re.compile(r"[?&;]texture=(\d+)")
_CL_TAGS = re.compile(r"<[^>]+>")
_CL_SRC = re.compile(r'\bsrc="([^"]+)"', re.I)
CL_SITE = "https://wiki.gta5majestic.com"
CL_IMG_DIR = DATA_DIR / "img_cache"
CL_IMG_SEM = threading.Semaphore(6)
_CL_SRC_TPL = [None]                      # szablon adresu zdjęcia odczytany ze strony wiki
_CL_TPL_CACHE = {"loaded": False, "v": None}
_IMG_EXT = {"image/webp": "webp", "image/png": "png", "image/jpeg": "jpg", "image/avif": "avif", "image/gif": "gif"}
_CL_CATWORDS = re.compile(
    r"\s(?:Góra|Dół|Podkoszulki|Obuwie|Godzina|Maski|Naszywki|Akcesoria|Nakrycie głowy|"
    r"Plecaki|Przygotowane|Uszy|Rękawice|Zegarki|Okulary)\s"
)


def clothes_load():
    return safe_json_load(CLOTHES_FILE, {"updated": 0, "items": [], "info": {}})


def _clothes_fetch(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                "Accept-Language": "pl-PL,pl;q=0.9",
                "Accept": "text/html,application/xhtml+xml",
            })
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            time.sleep(1 + attempt)
    raise last


def _clothes_meta(html_text):
    text = " ".join(_CL_TAGS.sub(" ", html_text).split())
    t = re.search(r"Znaleziono\s*na\s*temat\s*(\d+)", text)
    p = re.search(r"Strona\s*(\d+)\s*z\s*(\d+)", text)
    return (int(t.group(1)) if t else None), (int(p.group(2)) if p else 1)


def _clothes_parse(html_text):
    raw = {}
    for m in _CL_A.finditer(html_text):
        _href, gender, cat, cid, tail, inner = m.groups()
        it = raw.setdefault((gender, cat, cid), {"tx": {}, "txt": []})
        tm = _CL_TEX.search(tail)
        tex = int(tm.group(1)) if tm else 0
        if "variant=" not in tail:
            for tag in _CL_IMG.findall(inner):
                hm = _CL_HASH.search(tag)
                if not hm:
                    continue
                if _CL_SRC_TPL[0] is None:
                    sm = _CL_SRC.search(tag)
                    if sm:
                        src = urljoin(CL_SITE + "/", html_lib.unescape(sm.group(1)))
                        if hm.group(1) in src:
                            _CL_SRC_TPL[0] = src.replace(hm.group(1), "{h}", 1)
                am = _CL_ALT.search(tag)
                alt = html_lib.unescape(am.group(1)).strip() if am else ""
                it["tx"].setdefault(tex, (alt, hm.group(1)))
        text = " ".join(html_lib.unescape(_CL_TAGS.sub(" ", inner)).split())
        if text and not re.fullmatch(r"\+\d+", text):
            it["txt"].append(text)

    out = []
    for (gender, cat, cid), it in raw.items():
        tx, txt = it["tx"], it["txt"]
        texs = sorted(tx)
        name = tx[texs[0]][0] if texs else ""
        if not name and txt:
            name = min(txt, key=len)
            s = " " + name + " "
            cm = _CL_CATWORDS.search(s)
            if cm and cm.start() > 3:
                name = s[:cm.start()].strip()
            words = name.split()
            if len(words) % 2 == 0 and words[:len(words) // 2] == words[len(words) // 2:]:
                name = " ".join(words[:len(words) // 2])
        out.append({
            "g": gender[0], "c": cat, "i": int(cid), "n": name or "#" + cid,
            "t": tx[texs[0]][1] if texs else "",
            "v": [[tt, tx[tt][0], tx[tt][1]] for tt in texs],
        })
    return out


def _img_mime(data):
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[4:8] == b"ftyp":
        return "image/avif"
    if data[:3] == b"GIF":
        return "image/gif"
    return ""


def _clothes_img_urls(h):
    if not _CL_TPL_CACHE["loaded"]:
        _CL_TPL_CACHE.update(loaded=True, v=clothes_load().get("img"))
    urls = []
    if _CL_TPL_CACHE["v"]:
        urls.append(_CL_TPL_CACHE["v"].replace("{h}", h))
    urls.append(f"{CL_SITE}/images/clothesImages/{h}.webp")
    urls.append(f"{CL_SITE}/_next/image?url=%2Fimages%2FclothesImages%2F{h}.webp&w=384&q=75")
    return list(dict.fromkeys(urls))


def clothes_image(h):
    """Zdjęcie ubrania jako data URL. Pobiera Python (z nagłówkami przeglądarki), cache na dysku."""
    h = str(h or "")
    if not re.fullmatch(r"[0-9a-fA-F]{4,64}", h):
        return ""
    try:
        for mime, ext in _IMG_EXT.items():
            f = CL_IMG_DIR / f"{h}.{ext}"
            if f.exists():
                return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode()
        last = ""
        with CL_IMG_SEM:
            for url in _clothes_img_urls(h):
                try:
                    req = urllib.request.Request(url, headers={
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                        "Referer": CL_SITE + "/pl/clothes",
                        "Accept": "image/avif,image/webp,image/png,image/*;q=0.8,*/*;q=0.5",
                    })
                    with urllib.request.urlopen(req, timeout=20) as r:
                        data = r.read(4_000_000)
                    mime = _img_mime(data)
                    if mime and len(data) > 100:
                        CL_IMG_DIR.mkdir(parents=True, exist_ok=True)
                        (CL_IMG_DIR / f"{h}.{_IMG_EXT[mime]}").write_bytes(data)
                        return f"data:{mime};base64," + base64.b64encode(data).decode()
                    last = f"{url} -> to nie obraz"
                except Exception as e:
                    last = f"{url} -> {e}"
        log.warning("Ubrania: nie pobrano zdjęcia %s (%s)", h, last)
    except Exception:
        log.exception("clothes_image")
    return ""


def _clothes_scrape_cat(gender, cat, page_param):
    url = f"{CLOTHES_BASE}/{gender}/{cat}?filters=stateAllowed"
    first = _clothes_fetch(url)
    total, pages = _clothes_meta(first)
    found = {it["i"]: it for it in _clothes_parse(first)}
    p = 2
    while p <= min(pages, 80):
        got = None
        names = [page_param[0]] if page_param[0] else ["page", "p", "strona"]
        for pname in names:
            chunk = _clothes_parse(_clothes_fetch(f"{url}&{pname}={p}"))
            new = [it for it in chunk if it["i"] not in found]
            if new:
                page_param[0] = pname
                got = new
                break
        if not got:
            log.warning("Ubrania: %s/%s – brak nowych pozycji na stronie %s", gender, cat, p)
            break
        for it in got:
            found[it["i"]] = it
        p += 1
    return list(found.values()), total


def _clothes_worker():
    try:
        combos = [(g, c, l) for g in CLOTHES_GENDERS for c, l in CLOTHES_CATS]
        with CL_LOCK:
            CL_STATE.update(running=True, done=0, total=len(combos), msg="Start…", error="")
        prev = clothes_load()
        _CL_SRC_TPL[0] = None
        all_items, info, page_param = [], {}, [None]
        for n, (g, c, label) in enumerate(combos):
            with CL_LOCK:
                CL_STATE.update(done=n, msg=f"{label} ({'mężczyzna' if g == 'male' else 'kobieta'})")
            key = f"{g[0]}/{c}"
            try:
                items, total = _clothes_scrape_cat(g, c, page_param)
            except Exception:
                log.exception("Ubrania: błąd %s", key)
                old = [x for x in prev.get("items", []) if x.get("g") == g[0] and x.get("c") == c]
                all_items.extend(old)
                info[key] = prev.get("info", {}).get(key, [len(old), None])
                continue
            all_items.extend(items)
            info[key] = [len(items), total]
            if total is not None and len(items) < total:
                log.warning("Ubrania: %s – pobrano %s z %s", key, len(items), total)
        if not all_items:
            raise RuntimeError("Nie pobrano żadnych ubrań – sprawdź połączenie z internetem.")
        atomic_json_write(CLOTHES_FILE, {"updated": time.time(), "items": all_items, "info": info,
                                         "img": _CL_SRC_TPL[0] or prev.get("img")})
        _CL_TPL_CACHE["loaded"] = False
        with CL_LOCK:
            CL_STATE.update(done=len(combos), msg=f"Gotowe: {len(all_items)} ubrań")
    except Exception as e:
        log.exception("clothes_refresh")
        with CL_LOCK:
            CL_STATE["error"] = str(e)
    finally:
        with CL_LOCK:
            CL_STATE["running"] = False


def clothes_start_refresh():
    with CL_LOCK:
        if CL_STATE["running"]:
            return True
        CL_STATE.update(running=True, done=0, total=0, msg="Łączenie…", error="")
    threading.Thread(target=_clothes_worker, daemon=True, name="clothes").start()
    return True


def restart_app():
    """Uruchamia binder od nowa (po aktualizacji)."""
    try:
        keep_stats()
        if _instance_mutex:  # bez tego nowa kopia uznałaby, że binder już działa
            ctypes.windll.kernel32.CloseHandle(_instance_mutex)
        if getattr(sys, "frozen", False):
            # exe: nowa kopia musi wypakować się od zera, a nie użyć katalogu tymczasowego tej, która się zamyka
            env = dict(os.environ)
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            for k in ("_MEIPASS2", "_PYI_APPLICATION_HOME_DIR", "_PYI_ARCHIVE_FILE",
                      "_PYI_PARENT_PROCESS_LEVEL", "_PYI_SPLASH_IPC"):
                env.pop(k, None)
            subprocess.Popen([sys.executable, *sys.argv[1:]], cwd=str(BASE_DIR), env=env, close_fds=True)
        else:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], cwd=str(BASE_DIR))
    except Exception:
        log.exception("restart_app")
    hard_exit()


class Api:
    def update_check(self):
        return updater.check(APP_VERSION)

    def update_install(self):
        try:
            tag = updater.install(APP_VERSION)
        except Exception as e:
            log.exception("update_install")
            return {"ok": False, "error": str(e)}
        log.info("Zainstalowano aktualizację %s", tag)
        threading.Timer(1.5, restart_app).start()
        return {"ok": True, "tag": tag}

    def load(self):
        return state

    def stats(self):
        with lock:
            return dict(ST, seconds=ST["time"].get(time.strftime("%Y-%m-%d"), 0))

    def change(self, cid, what, ts=0):
        with lock:
            log_list = ST["log"].setdefault(cid, [])
            today = time.strftime("%Y-%m-%d")
            if what == "add":
                log_list.append(time.time())
            elif what == "sub" and log_list:
                log_list.pop()
            elif what == "del" and ts in log_list:
                log_list.remove(ts)
            elif what == "today":
                log_list[:] = [
                    t for t in log_list
                    if time.strftime("%Y-%m-%d", time.localtime(t)) != today
                ]
            elif what == "all":
                log_list.clear()
            keep_stats()
        return self.stats()


    def get_bg(self):
        if BG_FILE.exists():
            try:
                return BG_FILE.read_text(encoding="utf-8")
            except Exception:
                log.exception("get_bg")
        return ""

    def set_bg(self, data):
        try:
            BG_FILE.write_text(data, encoding="utf-8")
        except Exception:
            log.exception("set_bg")

    def clothes_get(self):
        return clothes_load()

    def clothes_refresh(self):
        return clothes_start_refresh()

    def clothes_img(self, h):
        return clothes_image(h)

    def clothes_status(self):
        with CL_LOCK:
            return dict(CL_STATE)

    # --- ASYSTENT AI ---
    def ai_ask(self, question, image_data=""):
        return ask_gemini(question, include_uid=True, image_data_url=image_data or "")

    def ai_read_image_file(self, path_str):
        try:
            p = Path(str(path_str or ""))
            if not p.exists() or not p.is_file():
                return ""
            mime, _ = mimetypes.guess_type(str(p))
            if not mime or not mime.startswith("image/"):
                mime = "image/png"
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{b64}"
        except Exception:
            log.exception("ai_read_image_file")
            return ""

    def ai_paste_game(self, cmd):
        focus_game_and_paste(cmd, send_enter=False)
        return True

    def set_ai_key(self, key):
        save_ai_key(key)
        return bool(load_ai_key())

    def has_ai_key(self):
        return bool(load_ai_key())

    def clear_ai_key(self):
        clear_ai_key()
        return True

    def open_ai_popup(self):
        open_ai_popup()
        return True

    def close_ai_popup(self):
        close_ai_popup()
        return True

    def ai_popup_init(self):
        uinfo = uid_catcher.info()
        scanned_at = uinfo.get("scanned", 0)
        valid_uid = scanned_at and (time.time() - scanned_at) <= 60.0 and uinfo.get("uid")
        with lock:
            c = state["hudcfg"]
            return {
                "acc": c.get("acc", "#ff2d6a"),
                "bg": c.get("bg", "#140b10"),
                "uid": uinfo.get("uid", "") if valid_uid else "",
                "nick": uinfo.get("nick", "") if valid_uid else "",
            }

    def notify_test(self):
        push_notify()

    def hud_edit(self, on):
        global edit_mode
        edit_mode = bool(on)
        return edit_mode

    def hud_live(self, patch):
        with lock:
            cfg = state["hudcfg"]
            for k, v in (patch or {}).items():
                if k == "widgets" and isinstance(v, dict):
                    for wk, wv in v.items():
                        if wk in cfg["widgets"] and isinstance(wv, dict):
                            cfg["widgets"][wk].update(wv)
                elif k in cfg:
                    cfg[k] = v
        return True


    def widget_commit(self):
        with lock:
            atomic_json_write(DATA_FILE, state)
            return {k: v.copy() for k, v in state["hudcfg"]["widgets"].items()}

    def screen_info(self):
        return {
            "vx": user32.GetSystemMetrics(76),
            "vy": user32.GetSystemMetrics(77),
            "w": max(800, user32.GetSystemMetrics(78)),
            "h": max(600, user32.GetSystemMetrics(79)),
        }

    def hud_reset_pos(self):
        fresh = default_widgets()
        with lock:
            for wk, wv in fresh.items():
                cur_w = state["hudcfg"]["widgets"].get(wk, {})
                cur_w["x"] = wv["x"]
                cur_w["y"] = wv["y"]
                cur_w["scale"] = 100
                state["hudcfg"]["widgets"][wk] = cur_w
            atomic_json_write(DATA_FILE, state)
            return {k: v.copy() for k, v in state["hudcfg"]["widgets"].items()}

    def open_panel(self):
        global panel_window
        if panel_window:
            if state["panelMode"] == "window":
                try:
                    panel_window.restore()
                    panel_window.show()
                except Exception:
                    log.exception("open_panel restore")
            return

        url = state.get("panel", "")
        if not url.startswith("https://"):
            log.warning("Nieprawidłowy URL panelu: %s", url)
            return

        inside = state["panelMode"] == "inside"
        try:
            panel_window = webview.create_window(
                "Admin Panel",
                url,
                width=1200,
                height=800,
                frameless=inside,
                easy_drag=False,
            )
            panel_window.events.loaded += autofill

            def closed():
                global panel_window
                panel_window = None

            panel_window.events.closed += closed
        except Exception:
            log.exception("open_panel create")

    def panel_view(self, show, top):
        view[0] = bool(show)
        view[1] = int(top)

    def panel_reset(self):
        global panel_window
        if panel_window:
            try:
                panel_window.destroy()
            except Exception:
                log.exception("panel_reset")
            panel_window = None


    def set_login(self, email, password):
        try:
            save_login(email, password)
        except Exception:
            log.exception("set_login")

    def get_email(self):
        data = load_login()
        return data["email"] if data else ""

    def clear_login(self):
        clear_login()

    def get_on(self):
        return bool(state.get("on", True))

    def get_widgets(self):
        with lock:
            return {k: v.copy() for k, v in state["hudcfg"]["widgets"].items()}

    def panel_reload(self):
        reload_panel()

    def uid_edit(self):
        uid_catcher.edit_area()

    def uid_status(self):
        return uid_catcher.status(state.get("uid", {}))

    def uid_history(self):
        return uid_catcher.history()

    def uid_copy(self, text):
        _set_clipboard_text(str(text))

    def uid_cfg(self):
        return state.get("uid", {})

    def grab_key(self):
        """Czeka na naciśnięcie klawisza; '' gdy Esc albo brak reakcji."""
        global capturing
        capturing = True
        u = ctypes.windll.user32
        blocked = {"F5", "F6", "T"}
        try:
            time.sleep(0.25)
            u_keys = {n: v for n, v in uid_catcher.KEYS.items() if n not in blocked and n != "Alt"}
            old = {n for n, v in u_keys.items() if u.GetAsyncKeyState(v) & 0x8000}
            end = time.time() + 8
            while time.time() < end:
                if u.GetAsyncKeyState(0x1B) & 0x8000:
                    break
                now = {n for n, v in u_keys.items() if u.GetAsyncKeyState(v) & 0x8000}
                if now - old:
                    return sorted(now - old)[0]
                old &= now
                time.sleep(0.015)
            return ""
        finally:
            threading.Timer(0.3, self.capture, args=(False,)).start()

    def capture(self, on):
        global capturing
        capturing = bool(on)

    def save(self, new):
        global state
        with lock:
            state = new
            atomic_json_write(DATA_FILE, state)
        return True

    def export_binds(self):
        try:
            dialog = getattr(getattr(webview, "FileDialog", None), "SAVE", None)
            if dialog is None:
                dialog = webview.SAVE_DIALOG
            path = webview.windows[0].create_file_dialog(
                dialog,
                save_filename="bindy_export.txt",
                file_types=("Pliki tekstowe (*.txt)",),
            )
            if not path:
                return False
            if isinstance(path, (list, tuple)):
                path = path[0]
            Path(path).write_text(self._export_text(), encoding="utf-8")
            return True
        except Exception:
            log.exception("export_binds")
            return False

    def kb_export(self):
        """Zapisuje bazę wiedzy do pliku .json (do wysłania komuś albo jako kopia zapasowa)."""
        try:
            with lock:
                kb = [dict(x) for x in state.get("kb", [])]
            if not kb:
                return {"ok": False, "error": "Baza wiedzy jest pusta."}
            dialog = getattr(getattr(webview, "FileDialog", None), "SAVE", None)
            if dialog is None:
                dialog = webview.SAVE_DIALOG
            path = webview.windows[0].create_file_dialog(
                dialog,
                save_filename="baza_wiedzy.json",
                file_types=("Baza wiedzy (*.json)",),
            )
            if not path:
                return {"ok": False, "cancelled": True}
            if isinstance(path, (list, tuple)):
                path = path[0]
            payload = {"format": KB_FILE_FORMAT, "version": 1, "app": APP_VERSION, "kb": kb}
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True, "count": len(kb)}
        except Exception as e:
            log.exception("kb_export")
            return {"ok": False, "error": str(e)}

    def kb_import(self):
        """Wczytuje notatki z pliku .json i dodaje je do bazy wiedzy (nic nie nadpisuje)."""
        try:
            dialog = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
            if dialog is None:
                dialog = webview.OPEN_DIALOG
            path = webview.windows[0].create_file_dialog(
                dialog,
                allow_multiple=False,
                file_types=("Baza wiedzy (*.json)",),
            )
            if not path:
                return {"ok": False, "cancelled": True}
            if isinstance(path, (list, tuple)):
                path = path[0]
            file = Path(path)
            if file.stat().st_size > 10 * 1024 * 1024:
                return {"ok": False, "error": "Plik jest za duży jak na bazę wiedzy."}
            items = kb_parse(json.loads(file.read_text(encoding="utf-8-sig")))
            if not items:
                return {"ok": False, "error": "W pliku nie ma żadnych notatek."}
            return {"ok": True, "total": len(items), **kb_merge(items)}
        except KbFileError as e:
            return {"ok": False, "error": str(e)}
        except ValueError:           # zły JSON albo zły zapis znaków
            return {"ok": False, "error": "Plik nie jest poprawnym plikiem JSON."}
        except Exception as e:
            log.exception("kb_import")
            return {"ok": False, "error": str(e)}

    def _export_text(self):
        lines = ["# Bindy tekstowe"]
        for b in state.get("binds", []):
            texts = " | ".join(b.get("t", []))
            lines.append(f"{b.get('p','.')}{b.get('c','')} = {texts}")
        lines.append("")
        lines.append("# Bindy instant")
        for b in state.get("instant", []):
            texts = " | ".join(b.get("t", []))
            lines.append(f"{b.get('k','')} = {texts}")
        return "\n".join(lines)


# ============================================================
# INTERFEJS (HTML)
# ============================================================



def hard_exit():
    try:
        os._exit(0)
    except SystemExit:
        pass


def main():
    ensure_single_instance()
    log.info("Start Binder - Majestic RP v%s", APP_VERSION)
    updater.cleanup()   # usuwa stary .exe po aktualizacji

    threading.Thread(target=clock_loop, daemon=True, name="clock").start()
    threading.Thread(target=panel_loop, daemon=True, name="panel").start()
    threading.Thread(target=watch_keys, daemon=True, name="keys").start()
    threading.Thread(target=overlay_thread_main, daemon=True, name="hud").start()
    keyboard.on_press(on_key)
    # Łapacz UID (osobny wątek z uid_catcher.py)
    def uid_set_cfg(new):
        with lock:
            state.setdefault("uid", {}).update(new)
            atomic_json_write(DATA_FILE, state)

    with lock:
        state.setdefault("uid", dict(uid_catcher.DEFAULT))
    uid_catcher.start(
        get_cfg=lambda: state.get("uid", {}),
        set_cfg=uid_set_cfg,
        copy=_set_clipboard_text,
        allowed=lambda: in_game() and not chat_open,
        folder=DATA_DIR,
        log=log,
    )

    try:
        try:
            main_html = load_ui("main")
        except OSError:
            log.warning("Brak plików interfejsu (folder ui) - próbuję pobrać z repozytorium")
            if not updater.ensure_ui():
                raise
            main_html = load_ui("main")
    except OSError:
        log.exception("Brak plików interfejsu (folder ui)")
        ctypes.windll.user32.MessageBoxW(
            0, "Brakuje plików interfejsu (folder \"ui\" obok programu).\nZainstaluj Bindera ponownie.",
            "Binder PFN", 0x10)
        hard_exit()

    win = webview.create_window(
        "Binder - Majestic RP",
        html=main_html,
        js_api=Api(),
        width=1120,
        height=740,
        min_size=(820, 560),
    )

    if ICON_FILE.exists():
        def set_icon():
            time.sleep(0.4)
            u = ctypes.windll.user32
            h = u.FindWindowW(None, "Binder - Majestic RP")
            if h:
                ico = u.LoadImageW(0, str(ICON_FILE), 1, 0, 0, 0x10)
                if ico:
                    u.SendMessageW(h, 0x80, 1, ico)
                    u.SendMessageW(h, 0x80, 0, ico)

        threading.Thread(target=set_icon, daemon=True, name="icon").start()

    def on_closed():
        log.info("Zamykanie aplikacji...")
        close_ai_popup()
        keep_stats()
        try:
            keyboard.unhook_all()
        except Exception:
            pass
        hard_exit()

    win.events.closed += on_closed
    webview.start(debug=False)


if __name__ == "__main__":
    main()
