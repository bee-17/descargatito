"""Crea docs/: la página en español e inglés y la demo, que es la misma interfaz de web/."""
import shutil
from pathlib import Path

ROOT = Path(__file__).parents[1]
DOCS = ROOT / "docs"
FORM = "https://forms.gle/dHQvcR6xyeLvorWt9"
ZIP = "https://github.com/bee-17/descargatito/releases/latest/download/Descargatito.zip"
BALL = ('<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" fill="#f2705f"/><path d="M5 13c9-5 20-4 29 4M3 21c10-6 '
        '23-4 32 5M6 30c8-5 18-4 25 2M14 4c-5 9-5 22 1 32M23 3c-4 9-4 23 2 34" fill="none" stroke="#cc4a3d" stroke-width="2" stroke-linecap="round"/></svg>')

TEXTS = {
    "es": {
        "path": "", "root": "", "other": "en", "other_path": "en/", "other_name": "English",
        "title": "Descargatito: gestor de descargas y conversor multimedia",
        "description": "App de escritorio para Windows que descarga y convierte video y audio en cola, cuidada por un gatito.",
        "h1": "Una cola de descargas cuidada por un gatito",
        "lead": "Descargatito es una app para Windows que baja y convierte video y audio, varios a la vez. El ovillo rueda con el avance y el gatito lo sigue con la mirada.",
        "demo_title": "Demo de Descargatito",
        "hint": "Es la interfaz real de la app con descargas simuladas: aquí no se baja ni se sube nada. Pulsa Agregar para ver cómo se elige de una playlist.",
        "inside": "Lo que pasa debajo del gatito",
        "inside_lead": "La ventana está hecha con HTML, CSS y JavaScript sin frameworks. El trabajo pesado lo hace Python, con yt-dlp y ffmpeg.",
        "steps": [
            ("Varios a la vez, sin pisarse", "Cada descarga corre en su propio hilo y en su propia carpeta temporal. Solo el archivo terminado llega a tu carpeta, así que cancelar no deja restos ni reemplaza algo que ya tenías."),
            ("Un solo avance por video", "La imagen y el sonido suelen bajar por separado. La app suma el peso de ambos desde el inicio para que el ovillo nunca retroceda."),
            ("Errores que se entienden", "Un video privado, una conexión caída o un disco lleno se explican con una frase clara. Si uno falla, los demás siguen."),
            ("Un motor que se renueva", "Los sitios cambian seguido. La app baja la versión nueva de yt-dlp, comprueba su huella SHA-256 y la prueba en otro proceso antes de usarla. Si no carga, vuelve a la anterior."),
            ("Nada se pierde al cerrar", "La cola pendiente se guarda sola. Al abrir de nuevo, eliges si quieres continuar."),
        ],
        "download": "Descargar para Windows", "size": "Gratis, 105 MB. Windows 10 u 11 de 64 bits.",
        "sites": "Probada con enlaces públicos de YouTube, Instagram, TikTok y Facebook.",
        "install": "Ábrela en tres pasos",
        "install_steps": [("Descarga", "Guarda el archivo .zip en tu PC."), ("Extrae", "Clic derecho en el .zip y elige <strong>Extraer todo</strong>. No la abras desde adentro del .zip."), ("Abre", "Entra a la carpeta y haz doble clic en <strong>Descargatito</strong>. No hay que instalar nada más.")],
        "warning": "Si Windows dice que protegió tu PC, pulsa <strong>Más información</strong> y luego <strong>Ejecutar de todas formas</strong>. Sale porque la app es nueva y no tiene una firma digital pagada. Descárgala solo desde esta página.",
        "help": "¿Algo falló o tienes una idea?", "help_link": "Cuéntamelo en este formulario",
        "fair": "Para contenido que puedes guardar",
        "fair_text": "<p>Está pensada para tus propios videos, obras con licencia libre o material que tengas permiso de guardar. No descarga contenido con protección DRM.</p><p>Respeta los derechos de autor y las condiciones de cada sitio. Descargatito no está afiliada a YouTube ni a ningún otro servicio.</p>",
        "rights": "Todos los derechos reservados.",
    },
    "en": {
        "path": "en/", "root": "../", "other": "es", "other_path": "../", "other_name": "Español",
        "title": "Descargatito: download manager and media converter",
        "description": "A Windows desktop app that downloads and converts video and audio in a queue, looked after by a cat.",
        "h1": "A download queue looked after by a cat",
        "lead": "Descargatito is a Windows app that downloads and converts video and audio, several at a time. The yarn rolls along with the progress and the cat keeps an eye on it.",
        "demo_title": "Descargatito demo",
        "hint": "This is the app's real interface with simulated downloads: nothing is downloaded or uploaded here. Press Add to see how you choose from a playlist.",
        "inside": "What happens under the cat",
        "inside_lead": "The window is HTML, CSS and JavaScript with no frameworks. Python does the heavy lifting, with yt-dlp and ffmpeg.",
        "steps": [
            ("Several at once, no collisions", "Each download runs in its own thread and its own temporary folder. Only the finished file reaches yours, so cancelling leaves nothing behind and never replaces something you already had."),
            ("One progress line per video", "Picture and sound usually download separately. The app adds up both sizes from the start so the yarn never rolls back."),
            ("Errors that make sense", "A private video, a lost connection or a full disk is explained in one clear sentence. If one fails, the rest carry on."),
            ("An engine that renews itself", "Sites change often. The app fetches the new version of yt-dlp, checks its hash and tests it in a separate process before using it. If it won't load, the previous one comes back."),
            ("Closing loses nothing", "The pending queue saves itself. Next time you open the app, you decide whether to continue."),
        ],
        "download": "Download for Windows", "size": "Free, 105 MB. 64-bit Windows 10 or 11.",
        "sites": "Tested with public links from YouTube, Instagram, TikTok and Facebook.",
        "install": "Open it in three steps",
        "install_steps": [("Download", "Save the .zip file to your PC."), ("Extract", "Right-click the .zip and choose <strong>Extract All</strong>. Don't open the app from inside the .zip."), ("Open", "Go into the folder and double-click <strong>Descargatito</strong>. There's nothing else to install.")],
        "warning": "If Windows says it protected your PC, click <strong>More info</strong> and then <strong>Run anyway</strong>. It appears because the app is new and has no paid digital signature. Only download it from this page.",
        "help": "Something went wrong, or have an idea?", "help_link": "Tell me in this form",
        "fair": "For content you're allowed to keep",
        "fair_text": "<p>It's meant for your own videos, freely licensed works, or material you have permission to save. It doesn't download DRM-protected content.</p><p>Respect copyright and each site's terms. Descargatito isn't affiliated with YouTube or any other service.</p>",
        "rights": "All rights reserved.",
    },
}


def main():
    demo = DOCS / "demo"
    shutil.rmtree(demo, ignore_errors=True)
    shutil.copytree(ROOT / "web", demo)
    shutil.copy(ROOT / "page" / "demo.js", demo)
    shutil.copy(ROOT / "page" / "page.css", DOCS)
    index = demo / "index.html"
    html = index.read_text("utf-8")
    last = '<script src="app.js"></script>'
    assert last in html
    index.write_text(html.replace(last, last + '\n<script src="demo.js"></script>').replace(
        '<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">'), "utf-8", newline="\n")

    page = (ROOT / "page" / "index.html").read_text("utf-8")
    for lang, texts in TEXTS.items():
        steps = "".join(f"\n      <li>{BALL}<h3>{name}</h3><p>{text}</p></li>" for name, text in texts["steps"])
        install = "".join(f"<li><h3>{name}</h3><p>{text}</p></li>" for name, text in texts["install_steps"])
        folder = DOCS / texts["path"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(page.format(**{**texts, "lang": lang, "steps": steps, "install_steps": install, "zip": ZIP, "form": FORM}), "utf-8", newline="\n")
    (DOCS / ".nojekyll").touch()


if __name__ == "__main__":
    main()
