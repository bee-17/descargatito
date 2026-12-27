"""Puente entre la ventana (JavaScript) y la cola."""
import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import webview
import yt_dlp

from . import __version__, formats, settings, updater
from .jobs import SAVED, Queue
from .notify import notify

LINK = re.compile(r"https?://[^\s<>\"']+", re.I)
HELP_FORM = "https://forms.gle/dHQvcR6xyeLvorWt9"
PENDING = settings.DATA / "pendientes.json"


def find_links(text):
    """Enlaces del texto pegado, sin repetir y en orden."""
    return list(dict.fromkeys(LINK.findall(text)))


def valid_pending(items):
    return [item for item in items if isinstance(item, dict) and all(name in item for name in SAVED)
            and item["fmt"] in formats.VIDEO + formats.AUDIO] if isinstance(items, list) else []


class Api:
    def __init__(self):
        self._window = None
        self._settings = settings.load()
        self._queue = Queue(self._settings["parallel"], on_idle=self._on_idle)
        self._left = valid_pending(settings.read_json(PENDING, []))  # de la sesión anterior, sin decidir
        self._saved, self._saved_time = list(self._left), 0
        self._updating = threading.Lock()

    def setup(self):
        names = formats.VIDEO + formats.AUDIO
        return {"version": __version__, "engine": yt_dlp.version.__version__,
                "video": formats.VIDEO, "audio": formats.AUDIO, "left": len(self._left),
                "qualities": {name: formats.qualities(name) for name in names}, "settings": self._settings}

    def state(self):
        if time.monotonic() - self._saved_time > 1:
            self._save_pending()
        return {"jobs": self._queue.snapshot(), "paused": self._queue.paused}

    # --- agregar ---
    def add_links(self, text, options):
        return self._add(find_links(text), options, self._queue.add_link, "no_links")

    def add_paths(self, paths, options):
        good = [path for path in paths if Path(path).suffix[1:].lower() in formats.MEDIA and Path(path).is_file()]
        return self._add(good, options, self._queue.add_file, "no_media")

    def _add(self, sources, options, add, empty):
        fmt, quality = options["fmt"], options["quality"]
        formats.check(fmt, quality)
        if not sources:
            return {"error": empty}
        try:
            start, end = formats.parse_range(options.get("start"), options.get("end"))
        except ValueError as error:
            return {"error": str(error)}
        subs = options.get("subs") if options.get("subs") in formats.SUBTITLES else "off"
        for source in sources:
            add(source, fmt, quality, self._settings["folder"], start=start, end=end, subs=subs)
        return {"count": len(sources)}

    def pick_files(self):
        kinds = (f"Video y audio ({';'.join('*.' + kind for kind in formats.MEDIA)})",)
        return list(self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=kinds) or ())

    def videos(self, job_id):
        return self._queue.videos(job_id)

    def choose(self, job_id, picks):
        self._queue.choose(job_id, picks)

    def restore(self, wanted):
        left, self._left = self._left, []
        if wanted:
            self._queue.restore(left)
        self._save_pending()

    # --- preferencias ---
    def set_format(self, fmt, quality):
        formats.check(fmt, quality)
        self._save(fmt=fmt, quality=quality)

    def set_option(self, name, value):
        allowed = {"lang": ("es", "en"), "theme": settings.THEMES, "subs": formats.SUBTITLES, "notify": (True, False)}
        if value in allowed.get(name, ()):
            self._save(**{name: value})

    def set_parallel(self, count):
        self._queue.set_parallel(count)
        self._save(parallel=self._queue.parallel)

    def choose_folder(self):
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=self._settings["folder"])
        if chosen:
            self._save(folder=str(chosen[0]))
        return self._settings["folder"]

    def open_help(self):
        os.startfile(HELP_FORM)

    def update_engine(self):
        if not self._updating.acquire(blocking=False):
            return {"status": "busy"}
        try:
            changed, version = updater.update()
            return {"status": "updated" if changed else "current", "version": version}
        except Exception as error:
            logging.warning("No se pudo actualizar el motor: %s", error)
            return {"status": "failed"}
        finally:
            self._updating.release()

    # --- la cola ---
    def set_paused(self, paused):
        self._queue.set_paused(paused)

    def cancel(self, job_id):
        self._queue.cancel(job_id)

    def retry(self, job_id):
        self._queue.retry(job_id)

    def remove(self, job_id):
        self._queue.remove(job_id)

    def clear_finished(self):
        self._queue.clear_finished()

    def play(self, job_id):
        return self._open(job_id, os.startfile)

    def show(self, job_id):
        return self._open(job_id, lambda path: subprocess.Popen(f'explorer /select,"{path}"'))

    def open_folder(self):
        folder = Path(self._settings["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    # --- por dentro ---
    def _open(self, job_id, action):
        job = self._queue.get(job_id)
        if not job or not job.path or not Path(job.path).exists():
            return False
        action(job.path)
        return True

    def _save(self, **changes):
        self._settings.update(changes)
        settings.save(self._settings)

    def _save_pending(self):
        self._saved_time = time.monotonic()
        pending = self._left + self._queue.pending()
        if pending != self._saved:
            settings.write_json(PENDING, pending)
            self._saved = pending

    def _on_idle(self, done, failed):
        if not self._settings["notify"]:
            return
        if self._settings["lang"] == "es":
            title, text = "Tu cola terminó", f"Listos: {done}" + (f". Con error: {failed}" if failed else "")
        else:
            title, text = "Your queue is done", f"Finished: {done}" + (f". Failed: {failed}" if failed else "")
        try:
            notify(self._window, title, text)
        except Exception as error:
            logging.warning("No se pudo avisar: %s", error)

    def _on_drop(self, event):
        paths = [file.get("pywebviewFullPath") for file in event.get("dataTransfer", {}).get("files", [])]
        self._window.run_js(f"addPaths({settings.json.dumps([path for path in paths if path])})")

    def _close(self):
        self._save_pending()
        self._queue.close()
