"""Formatos de salida y cómo pedirlos a yt-dlp y a ffmpeg."""

VIDEO = ("mp4", "mkv", "webm")
AUDIO = ("mp3", "m4a", "wav", "flac", "opus")
SUBTITLES = ("off", "es", "en")
MEDIA = VIDEO + AUDIO + ("mov", "avi", "wmv", "flv", "m4v", "3gp", "ts", "mpg", "mpeg", "ogg", "oga", "aac", "wma", "aiff")
LOSSLESS = ("wav", "flac")
WITH_COVER = ("mp3",)
HEIGHTS = ("best", "2160", "1440", "1080", "720", "480", "360")
BITRATES = ("320", "192", "128")


def qualities(fmt):
    if fmt in VIDEO:
        return HEIGHTS
    return ("best",) if fmt in LOSSLESS else BITRATES


def check(fmt, quality):
    if fmt not in VIDEO + AUDIO or quality not in qualities(fmt):
        raise ValueError("bad_format")


def parse_time(text):
    """"1:15" -> 75. Vacío -> None. Lanza ValueError si no se entiende."""
    text = (text or "").strip()
    if not text:
        return None
    parts = text.replace(",", ".").split(":")
    if len(parts) > 3 or not all(part.replace(".", "", 1).isdigit() for part in parts):
        raise ValueError("bad_time")
    total = 0.0
    for part in parts:
        total = total * 60 + float(part)
    return total


def parse_range(start, end):
    start, end = parse_time(start), parse_time(end)
    if end is not None and end <= (start or 0):
        raise ValueError("bad_range")
    return start or None, end


def source_options(fmt, quality):
    """Para recortar: baja el original sin tocarlo, porque ffmpeg lo convertirá después."""
    options = download_options(fmt, quality)
    options.update(postprocessors=[], writethumbnail=False)
    if fmt in VIDEO:
        options["merge_output_format"] = "mkv"
    return options


def download_options(fmt, quality):
    """Opciones de yt-dlp para bajar en este formato."""
    check(fmt, quality)
    if fmt in AUDIO:
        post = [{"key": "FFmpegExtractAudio", "preferredcodec": fmt,
                 "preferredquality": None if fmt in LOSSLESS else quality},
                {"key": "FFmpegMetadata"}]
        # Estéreo antes que 5.1, y el mismo códec si existe: así se copia sin volver a comprimir.
        stereo, same = "ba[audio_channels<=?2]", {"m4a": "[ext=m4a]", "opus": "[acodec=opus]"}.get(fmt, "")
        options = {"format": f"{stereo}{same}/{stereo}/ba/b", "postprocessors": post}
        if fmt in WITH_COVER:
            options["writethumbnail"] = True
            post.insert(0, {"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
            post.append({"key": "EmbedThumbnail"})
        return options

    # Primero manda la resolución; luego, el códec que mejor se reproduce en cada contenedor.
    sort = ["res" if quality == "best" else f"res:{quality}"]
    sort += {"mp4": ["vcodec:h264", "acodec:aac"], "webm": ["vcodec:vp9", "acodec:opus"]}.get(fmt, [])
    selector = "bv*+ba/b"
    if fmt == "webm":
        selector = "bv*[ext=webm]+ba[ext=webm]/" + selector
    fix = "FFmpegVideoConvertor" if fmt == "webm" else "FFmpegVideoRemuxer"
    return {"format": selector, "format_sort": sort,
            "merge_output_format": "webm/mkv" if fmt == "webm" else fmt,
            "postprocessors": [{"key": fix, "preferedformat": fmt}, {"key": "FFmpegMetadata"}]}


def ffmpeg_args(fmt, quality):
    """Argumentos de ffmpeg para convertir un archivo local."""
    check(fmt, quality)
    if fmt in AUDIO:
        codec = {"mp3": "libmp3lame", "m4a": "aac", "wav": "pcm_s16le", "flac": "flac", "opus": "libopus"}[fmt]
        rate = [] if fmt in LOSSLESS else ["-b:a", f"{quality}k"]
        return ["-map", "0:a:0", "-vn", "-c:a", codec, *rate]

    height = "ih" if quality == "best" else f"min({quality},ih)"
    args = ["-map", "0:v:0", "-map", "0:a:0?", "-vf", f"scale=-2:'trunc({height}/2)*2'", "-pix_fmt", "yuv420p"]
    if fmt == "webm":
        return args + ["-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0", "-row-mt", "1",
                       "-deadline", "realtime", "-cpu-used", "6", "-c:a", "libopus", "-b:a", "160k"]
    args += ["-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k"]
    return args + (["-movflags", "+faststart"] if fmt == "mp4" else [])
