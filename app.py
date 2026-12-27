"""Ventana de Descargatito. Ejecutar con: python app.py"""
import ctypes
import logging
import sys
from pathlib import Path

from descargatito import updater
from descargatito.settings import DATA

WEB = Path(__file__).parent / "web"


def load_api():
    """Usa el motor actualizado; si no carga, vuelve al que vino con la app."""
    version = updater.activate()
    try:
        from descargatito.api import Api
    except Exception:
        if not version:
            raise
        logging.exception("El motor %s no cargó", version)
        updater.deactivate(version)
        for name in ("descargatito.engine", "descargatito.jobs", "descargatito.api"):
            sys.modules.pop(name, None)
        from descargatito.api import Api
    return Api()


def main():
    import webview
    from webview.dom import DOMEventHandler

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bee17.Descargatito")  # ícono propio en la barra
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATA / "registro.log", filemode="w", level=logging.WARNING, encoding="utf-8",
                        format="%(asctime)s %(message)s")
    api = load_api()
    window = webview.create_window("Descargatito", str(WEB / "index.html"), js_api=api, width=1020, height=860,
                                   min_size=(420, 520), background_color="#cfe6f2")
    api._window = window
    window.events.loaded += lambda: window.dom.document.on("drop", DOMEventHandler(api._on_drop, prevent_default=True))
    window.events.closing += api._save_pending
    window.events.closed += api._close
    webview.start(icon=str(WEB / "icon.ico"))


if __name__ == "__main__":
    if updater.CHECK_FLAG in sys.argv:
        updater.check(sys.argv[-1])
    else:
        main()
