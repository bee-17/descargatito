"""Preferencias y cola pendiente, guardadas entre sesiones."""
import json
import locale
import os
from pathlib import Path

from .formats import SUBTITLES, check

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Descargatito"
THEMES = ("auto", "light", "dark")


def defaults():
    spanish = (locale.getlocale()[0] or "").lower().startswith(("es", "spanish"))
    return {"folder": str(Path.home() / "Downloads" / "Descargatito"), "fmt": "mp4", "quality": "1080", "subs": "off",
            "parallel": 3, "lang": "es" if spanish else "en", "theme": "auto", "notify": True}


def read_json(path, fallback):
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except (OSError, ValueError):
        return fallback


def write_json(path, value):
    """Escribe aparte y reemplaza, para no dejar el archivo a medias si se apaga la PC."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf-8")
    draft.replace(path)


def load(path=DATA / "settings.json"):
    values, saved = defaults(), read_json(path, {})
    if not isinstance(saved, dict):
        return values
    values.update({key: saved[key] for key in values if type(saved.get(key)) is type(values[key])})
    try:
        check(values["fmt"], values["quality"])
    except ValueError:
        return defaults()
    if values["theme"] not in THEMES:
        values["theme"] = "auto"
    if values["subs"] not in SUBTITLES:
        values["subs"] = "off"
    values["parallel"] = max(1, min(5, values["parallel"]))
    return values


def save(values, path=DATA / "settings.json"):
    write_json(path, values)
