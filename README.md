# Descargatito

App de escritorio para Windows que descarga y convierte video y audio en cola, cuidada por un gatito. Python, pywebview y JavaScript.

**[Prueba la demo en tu navegador](https://bee-17.github.io/descargatito/)** · [English page](https://bee-17.github.io/descargatito/en/)

![Descargatito con tres descargas en la cola](docs/app-es.png)

## Descargar

Baja [Descargatito.zip](https://github.com/bee-17/descargatito/releases/latest/download/Descargatito.zip), extráelo y abre `Descargatito.exe`. Funciona en Windows 10 y 11 de 64 bits, sin instalar nada más: ya trae ffmpeg y Deno.

¿Algo falló o tienes una idea? [Cuéntamelo en este formulario](https://forms.gle/dHQvcR6xyeLvorWt9).

## Qué hace

- Pegas uno o varios enlaces, o una playlist (hasta 200 videos) y eliges cuáles quieres.
- Probada con enlaces públicos de YouTube, Instagram, TikTok y Facebook.
- Guarda en MP4, MKV, WEBM, MP3, M4A, WAV, FLAC u OPUS, con la calidad que elijas.
- Baja de 1 a 5 videos a la vez. Puedes pausar la cola, cancelar y reintentar.
- Convierte archivos que ya tienes en tu PC: los eliges o los arrastras a la ventana.
- Recorta un tramo y baja subtítulos en español o inglés (archivo `.srt` junto al video).
- Recuerda lo que quedó pendiente y avisa cuando termina la cola.
- Actualiza su motor de descargas desde Ajustes, sin reinstalar.
- Tiene tema claro y oscuro, en español e inglés.

## Cómo está hecho

| Archivo | Trabajo |
| --- | --- |
| `descargatito/jobs.py` | Cola con hilos: límite de trabajos a la vez, cancelar, reintentar |
| `descargatito/engine.py` | Análisis y descarga con yt-dlp, conversión con ffmpeg, avance y errores |
| `descargatito/formats.py` | Formatos y calidades |
| `descargatito/updater.py` | Baja yt-dlp de PyPI, verifica su SHA-256 y lo prueba en otro proceso antes de usarlo |
| `descargatito/settings.py`, `notify.py` | Preferencias y aviso de Windows |
| `descargatito/api.py` | Puente entre la ventana y Python |
| `web/` | Interfaz, sin frameworks |

Cada trabajo usa su propia carpeta temporal y solo el archivo terminado llega a tu carpeta, así que cancelar no deja restos ni se pisa un archivo existente.

## Ejecutar desde el código

Necesita Python 3.11 en Windows.

```
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python app.py
.venv\Scripts\python -m pytest
.venv\Scripts\python tools\build_exe.py
.venv\Scripts\python tools\build_page.py
```

Si YouTube deja de funcionar, casi siempre se arregla con Ajustes → Actualizar.

`tools/build_page.py` crea `docs/`: la página y la demo, que usa la misma interfaz de `web/` con descargas simuladas (`page/demo.js`).

## Uso responsable

Es para tus propios videos, contenido con licencia libre o material que tengas permiso de guardar. Respeta los derechos de autor y las condiciones de cada sitio. No descarga contenido protegido con DRM.

WAV y FLAC no mejoran el sonido original: si la fuente viene comprimida, solo pesan más.

## Licencia

© 2026 bee-17. Todos los derechos reservados; mira [LICENSE](LICENSE). FFmpeg, Deno, yt-dlp y los demás programas incluidos conservan sus licencias: [licenses/LEEME.md](licenses/LEEME.md).
