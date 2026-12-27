"""Actualiza yt-dlp sin reinstalar la app: baja el paquete oficial de PyPI, lo verifica y lo deja listo.

El motor nuevo se guarda junto a las preferencias y solo se usa si pasa una prueba en otro proceso.
"""
import hashlib
import importlib.metadata
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from .settings import DATA

HOME = DATA / "motor"
CHECK_FLAG = "--check-engine"


def _number(version):
    return tuple(int(part) for part in re.findall(r"\d+", version))


def bundled_version():
    return importlib.metadata.version("yt-dlp")


def installed_version(home=HOME):
    """La versión descargada que está lista, o None."""
    try:
        version = json.loads((home / "actual.json").read_text("utf-8"))["version"]
        return version if re.fullmatch(r"[\d.]+", version) and (home / version / "yt_dlp").is_dir() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def activate(home=HOME):
    """Antes de importar yt_dlp: pone primero el motor descargado si es más nuevo que el incluido."""
    version = installed_version(home)
    if version and _number(version) > _number(bundled_version()):
        sys.path.insert(0, str(home / version))
        return version
    return None


def deactivate(version, home=HOME):
    """El motor descargado no cargó: se vuelve al que vino con la app."""
    sys.path[:] = [path for path in sys.path if path != str(home / version)]
    for name in [name for name in sys.modules if name.split(".")[0] in ("yt_dlp", "yt_dlp_ejs")]:
        del sys.modules[name]
    (home / "actual.json").unlink(missing_ok=True)


def check(folder):
    """Corre en otro proceso (app.py --check-engine): falla si este motor no sirve."""
    sys.path.insert(0, folder)
    import yt_dlp
    import yt_dlp_ejs
    assert Path(yt_dlp.__file__).is_relative_to(folder) and Path(yt_dlp_ejs.__file__).is_relative_to(folder)
    with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
        assert ydl.get_info_extractor("Youtube")


def _get(url):
    if not url.startswith(("https://pypi.org/", "https://files.pythonhosted.org/")):
        raise ValueError(f"origen inesperado: {url}")
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def _wheel(data, folder):
    file = next(file for file in data["urls"] if file["filename"].endswith("-py3-none-any.whl"))
    content = _get(file["url"])
    if hashlib.sha256(content).hexdigest() != file["digests"]["sha256"]:
        raise ValueError("el archivo no coincide con su firma")
    with zipfile.ZipFile(io.BytesIO(content)) as wheel:
        wheel.extractall(folder)


def _passes(folder):
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, sys.argv[0]]
    return subprocess.run([*program, CHECK_FLAG, str(folder)], timeout=90,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0


def update(home=HOME, get_json=lambda url: json.loads(_get(url)), unpack=_wheel, passes=_passes):
    """Devuelve (cambió, versión). Lanza un error si no se pudo."""
    data = get_json("https://pypi.org/pypi/yt-dlp/json")
    version = data["info"]["version"]
    ready = max(filter(None, (bundled_version(), installed_version(home))), key=_number)
    if _number(version) <= _number(ready):
        return False, ready
    pinned = next(found[1] for need in data["info"]["requires_dist"]
                  if (found := re.match(r"yt-dlp-ejs==([\d.]+)", need)))
    target, trial = home / version, home / "prueba"
    shutil.rmtree(trial, ignore_errors=True)
    trial.mkdir(parents=True)
    try:
        unpack(data, trial)
        unpack(get_json(f"https://pypi.org/pypi/yt-dlp-ejs/{pinned}/json"), trial)
        if not passes(trial):
            raise RuntimeError("el motor nuevo no pasó la prueba")
        shutil.rmtree(target, ignore_errors=True)
        trial.rename(target)
    finally:
        shutil.rmtree(trial, ignore_errors=True)
    (home / "actual.json").write_text(json.dumps({"version": version}), "utf-8")
    return True, version
