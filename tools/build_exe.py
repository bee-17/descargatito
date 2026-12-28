"""Crea Descargatito/Descargatito.exe y Descargatito.zip en dist, o en la carpeta que se indique."""
import importlib.metadata
import shutil
import sys
import tempfile
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).parents[1]
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "dist"

with tempfile.TemporaryDirectory() as work:
    PyInstaller.__main__.run([
        str(ROOT / "app.py"), "--name=Descargatito", "--onedir", "--windowed", "--noconfirm", "--noupx",
        "--log-level=WARN", f"--icon={ROOT / 'web' / 'icon.ico'}", f"--distpath={TARGET}",
        f"--workpath={work}", f"--specpath={work}", f"--add-data={ROOT / 'web'};web", f"--add-data={ROOT / 'LICENSE'};.",
        f"--add-binary={Path(sys.prefix) / 'Scripts' / 'deno.exe'};.",
        "--copy-metadata=yt-dlp", "--collect-all=yt_dlp_ejs", "--collect-binaries=imageio_ffmpeg", "--collect-data=imageio_ffmpeg"])

# Licencias de todo lo que va dentro, junto al programa.
APP = TARGET / "Descargatito"
NOT_SHIPPED = {"pip", "pytest", "pluggy", "iniconfig", "pygments", "colorama", "packaging", "pillow", "pefile", "altgraph",
               "pyinstaller-hooks-contrib", "pywin32-ctypes", "deno"}
shutil.copytree(ROOT / "licenses", APP / "licencias", dirs_exist_ok=True)
shutil.copy(ROOT / "LICENSE", APP / "LICENSE.txt")
shutil.copy(ROOT / "tools" / "Descargatito.exe.config", APP)  # sin esto no abre si el .zip viene de internet
shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", APP / "licencias" / "Python.txt")
for package in importlib.metadata.distributions():
    name = package.metadata["Name"]
    if name.lower() in NOT_SHIPPED:
        continue
    texts = [file for file in package.files or []
             if ".dist-info" in str(file) and any(word in file.name.lower() for word in ("licen", "copying", "notice"))]
    for number, file in enumerate(texts):
        shutil.copy(file.locate(), APP / "licencias" / f"{name}{f'-{number + 1}' if number else ''}.txt")
    if not texts:
        print("sin texto de licencia:", name, package.metadata.get("License-Expression") or package.metadata.get("License"))
shutil.make_archive(str(TARGET / "Descargatito"), "zip", TARGET, "Descargatito")
