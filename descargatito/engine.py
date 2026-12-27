"""Trabajo pesado: analizar enlaces, descargar y convertir. No sabe nada de la cola ni de la ventana."""
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import yt_dlp
from yt_dlp.utils import DownloadCancelled

from .formats import VIDEO, download_options, ffmpeg_args, source_options

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_PLAYLIST = 200
# yt-dlp necesita Deno para leer YouTube; el .exe lo trae adentro.
DENO = Path(getattr(sys, "_MEIPASS", sys.prefix)) / ("deno.exe" if hasattr(sys, "_MEIPASS") else "Scripts/deno.exe")

# Texto que da yt-dlp o ffmpeg -> código que la interfaz traduce.
ERRORS = (
    ("private", r"private video|video is private"),
    ("bot", r"not a bot|too many requests|HTTP Error 429"),
    ("login", r"sign in|log ?in|cookies|members-only|age.restricted|confirm your age"),
    ("region", r"in your country|geo.?restrict|your location"),
    ("live", r"live event|premieres in|is live"),
    ("drm", r"\bDRM\b"),
    ("unsupported", r"unsupported url|is not a valid url|no video formats|no media"),
    ("missing", r"unavailable|removed|does not exist|HTTP Error 404"),
    ("disk", r"no space left|not enough space"),
    ("network", r"getaddrinfo|timed out|timeout|connection|unable to download webpage|network|HTTP Error 5\d\d"),
    ("blocked", r"HTTP Error 403|forbidden"),
    ("no_audio", r"matches no streams|unable to obtain file audio codec"),
    ("bad_file", r"invalid data found|no such file"),
)


class Cancelled(Exception):
    pass


class EngineError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code


class Silent:
    """yt-dlp escribiría en una consola que la app no tiene."""
    def debug(self, message): pass
    info = warning = error = debug


def error_code(text):
    return next((code for code, pattern in ERRORS if re.search(pattern, text, re.I)), "unknown")


class Meter:
    """Une el avance de los archivos de un mismo video (imagen y sonido) en un solo 0-1."""
    def __init__(self, sizes=None):
        self.sizes = dict(sizes or {})
        self.done = {}
        self.best = 0.0

    def update(self, part, downloaded, total=None):
        if total:
            self.sizes[part] = total
        self.done[part] = downloaded or 0
        whole = sum(size or 0 for size in self.sizes.values())
        if whole:
            self.best = max(self.best, min(1.0, sum(self.done.values()) / whole))  # nunca retrocede
        return self.best


def _base_options():
    return {"logger": Silent(), "noprogress": True, "quiet": True, "noplaylist": True,
            "ffmpeg_location": FFMPEG, "js_runtimes": {"deno": {"path": str(DENO)} if DENO.exists() else {}, "node": {}},
            "socket_timeout": 20, "retries": 5, "fragment_retries": 5,
            "concurrent_fragment_downloads": 4, "windowsfilenames": True}


def _run(options, action):
    try:
        with yt_dlp.YoutubeDL({**_base_options(), **options}) as ydl:
            return action(ydl)
    except DownloadCancelled:
        raise Cancelled from None
    except (yt_dlp.utils.YoutubeDLError, OSError) as error:
        raise EngineError(error_code(str(error)), str(error)) from error


def _thumbnail(info):
    if info.get("thumbnail"):
        return info["thumbnail"]
    images = info.get("thumbnails") or []
    return images[-1].get("url") if images else None


def _summary(info):
    return {"title": info.get("title") or info.get("id") or "", "duration": info.get("duration"),
            "channel": info.get("channel") or info.get("uploader") or "", "thumbnail": _thumbnail(info),
            "url": info.get("webpage_url") or info.get("url")}


def _reusable(ydl, info):
    """Quita lo que yt-dlp eligió al analizar: si queda, la descarga en otro formato falla."""
    return ydl.sanitize_info(info, remove_private_keys=True)


def analyze(url):
    """Devuelve la lista de videos del enlace: uno, o varios si es una playlist."""
    def action(ydl):
        info = ydl.extract_info(url, download=False)
        if info.get("_type") == "playlist":
            entries = [entry for entry in info.get("entries") or [] if entry][:MAX_PLAYLIST]
            if not entries:
                raise EngineError("missing")
            return [{**_summary(entry), "playlist": info.get("title")} for entry in entries]
        if info.get("is_live") or info.get("live_status") == "is_upcoming":
            raise EngineError("live")
        return [{**_summary(info), "info": _reusable(ydl, info)}]
    return _run({"extract_flat": "in_playlist", "playlistend": MAX_PLAYLIST}, action)


def download(url, fmt, quality, folder, report, cancelled, info=None, start=None, end=None, subs="off"):
    """Descarga en `folder` y devuelve (archivo, subtítulos o None).

    `report(etapa, avance, velocidad, segundos)`.
    """
    meter, folder = Meter(), Path(folder)
    trim = start is not None or end is not None
    options = source_options(fmt, quality) if trim else download_options(fmt, quality)
    original = folder / "original" if trim else folder

    def check_cancel():
        if cancelled():
            raise DownloadCancelled()

    def on_progress(event):
        check_cancel()
        if event["status"] == "downloading":
            part = event.get("info_dict", {}).get("format_id") or event.get("filename")
            total = event.get("total_bytes") or event.get("total_bytes_estimate")
            report("downloading", meter.update(part, event.get("downloaded_bytes"), total),
                   event.get("speed"), event.get("eta"))

    def on_postprocess(event):
        check_cancel()
        if event["status"] == "started" and meter.done:
            report("converting", None, None, None)

    def action(ydl):
        data = info or _reusable(ydl, ydl.extract_info(url, download=False))
        if data.get("is_live"):
            raise EngineError("live")
        check_cancel()
        # Se elige el formato antes de bajar para conocer el peso total desde el inicio.
        chosen = ydl.process_ie_result(dict(data), download=False)
        for part in chosen.get("requested_formats") or [chosen]:
            meter.sizes[part.get("format_id")] = part.get("filesize") or part.get("filesize_approx")
        result = ydl.process_ie_result(dict(data), download=True)
        return Path(result["requested_downloads"][0]["filepath"]), data

    path, data = _run({**options, "paths": {"home": str(original)}, "outtmpl": {"default": "%(title).120B.%(ext)s"},
                       "progress_hooks": [on_progress], "postprocessor_hooks": [on_postprocess]}, action)
    caption = subtitles(data, subs, folder / "subtitulos") if subs != "off" and fmt in VIDEO else None
    if trim:
        path = convert(path, fmt, quality, folder, report, cancelled, start, end)
        caption = caption and _cut_subtitles(caption, start, end)
    return path, caption


def _caption_language(info, wanted):
    """Primero los subtítulos hechos por personas; si no hay, los automáticos."""
    for source, automatic in (("subtitles", False), ("automatic_captions", True)):
        names = [name for name in info.get(source) or {} if re.match(rf"{wanted}(-|$)", name)]
        if names:
            return min(names, key=lambda name: (name != f"{wanted}-orig", name != wanted, name)), automatic
    return None


def subtitles(info, wanted, folder):
    """Baja los subtítulos en .srt. Si no hay o fallan, devuelve None: el video vale igual."""
    found = _caption_language(info, wanted)
    if not found:
        return None
    options = {"skip_download": True, "writesubtitles": not found[1], "writeautomaticsub": found[1],
               "subtitleslangs": [re.escape(found[0])], "paths": {"home": str(folder)}, "outtmpl": {"default": "sub.%(ext)s"},
               "postprocessors": [{"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"}]}
    try:
        _run(options, lambda ydl: ydl.process_ie_result(dict(info), download=True))
    except EngineError:
        return None
    return next(Path(folder).glob("*.srt"), None)


def _cut_subtitles(path, start, end):
    """Deja solo los subtítulos del tramo y los corre para que empiecen con él."""
    start, kept = start or 0, []
    for block in re.split(r"\n\s*\n", path.read_text("utf-8-sig")):
        found = re.search(r"(\d+:\d+:\d+[,.]\d+) --> (\d+:\d+:\d+[,.]\d+)[^\n]*\n(.+)", block, re.S)
        if not found:
            continue
        begin, finish = (_seconds(found[n].replace(",", ".")) for n in (1, 2))
        if finish > start and (end is None or begin < end):
            finish = finish if end is None else min(finish, end)
            kept.append(f"{len(kept) + 1}\n{_stamp(max(begin, start) - start)} --> {_stamp(finish - start)}\n{found[3].strip()}\n")
    if not kept:
        return None
    path.write_text("\n".join(kept), "utf-8")
    return path


def _stamp(seconds):
    whole = round(seconds * 1000)
    return f"{whole // 3600000:02}:{whole // 60000 % 60:02}:{whole // 1000 % 60:02},{whole % 1000:03}"


def _range_args(source, start, end):
    before = ["-ss", str(start)] if start else []
    after = ["-t", str(end - (start or 0))] if end else []
    return [*before, "-i", str(source), *after]


def _seconds(text):
    hours, minutes, seconds = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def convert(source, fmt, quality, folder, report, cancelled, start=None, end=None):
    """Convierte un archivo local dentro de `folder` y devuelve el resultado."""
    source = Path(source)
    target = Path(folder) / f"{source.stem}.{fmt}"
    command = [FFMPEG, "-hide_banner", "-nostdin", "-y", *_range_args(source, start, end), *ffmpeg_args(fmt, quality),
               "-progress", "pipe:1", "-stats_period", "0.3", str(target)]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    duration, log = None, []
    report("converting", 0.0, None, None)
    try:
        for line in process.stdout:
            if cancelled():
                raise Cancelled
            log = (log + [line])[-40:]
            if duration is None and (found := re.search(r"Duration: (\d+:\d+:[\d.]+)", line)):
                whole = _seconds(found[1])
                if start and start >= whole:
                    raise EngineError("range")
                duration = min(end or whole, whole) - (start or 0)
            elif duration and (found := re.match(r"out_time=(\d+:\d+:[\d.]+)", line)):
                report("converting", min(1.0, _seconds(found[1]) / duration), None, None)
        if process.wait():
            raise EngineError(error_code("".join(log)), "".join(log))
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
    return target
