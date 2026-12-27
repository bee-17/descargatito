"""La cola: qué va primero, cuántos a la vez, cancelar y reintentar."""
import itertools
import logging
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from . import engine
from .formats import VIDEO

ACTIVE = ("downloading", "converting")
FINISHED = ("done", "error", "cancelled")
SAVED = ("kind", "source", "fmt", "quality", "folder", "start", "end", "subs", "title", "channel", "duration", "thumbnail")
INFO_LIFETIME = 3600  # los enlaces directos de un video caducan


@dataclass
class Job:
    id: int
    kind: str  # "link" o "file"
    source: str
    fmt: str
    quality: str
    folder: str
    start: float = None  # recorte, en segundos
    end: float = None
    subs: str = "off"
    title: str = ""
    channel: str = ""
    duration: float = None
    thumbnail: str = None
    status: str = "queued"
    progress: float = 0.0
    speed: float = None
    eta: float = None
    error: str = None
    path: str = None
    size: int = None
    note: str = None
    videos: list = field(default_factory=list, repr=False)  # playlist que espera elección
    info: dict = field(default=None, repr=False)
    info_time: float = 0
    stop: threading.Event = field(default_factory=threading.Event, repr=False)

    def public(self):
        hidden = ("info", "info_time", "stop", "folder", "videos")
        return {**{name: value for name, value in vars(self).items() if name not in hidden}, "count": len(self.videos)}

    def saved(self):
        """Lo mínimo para volver a ponerlo en la cola otro día."""
        return {name: getattr(self, name) for name in SAVED}


def free_path(folder, name):
    """Agrega (2), (3)... en vez de pisar un archivo que ya existe."""
    first = Path(folder) / name
    names = itertools.chain([first], (first.with_name(f"{first.stem} ({n}){first.suffix}") for n in itertools.count(2)))
    return next(path for path in names if not path.exists())


class Queue:
    def __init__(self, parallel=3, engine=engine, on_idle=lambda done, failed: None):
        self.engine = engine
        self.on_idle = on_idle
        self._batch = [0, 0]  # terminados y fallidos desde la última vez que la cola quedó vacía
        self.parallel = parallel
        self.paused = False
        self.jobs = []
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self._move_lock = threading.Lock()
        self._analyzer = ThreadPoolExecutor(3, thread_name_prefix="analizar")
        self._temp = Path(tempfile.mkdtemp(prefix="descargatito-"))
        self._threads = set()
        self._closed = False

    # --- lo que pide la ventana ---
    def add_link(self, url, fmt, quality, folder, **extra):
        job = self._new("link", url, fmt, quality, folder, title=url, status="analyzing", **extra)
        with self._lock:
            self.jobs.append(job)
        self._analyzer.submit(self._analyze, job)
        return job

    def add_file(self, path, fmt, quality, folder, **extra):
        job = self._new("file", str(path), fmt, quality, folder, title=Path(path).name, **extra)
        with self._lock:
            self.jobs.append(job)
        self._pump()
        return job

    def videos(self, job_id):
        with self._lock:
            job = self._find(job_id)
            return [{key: video[key] for key in ("title", "duration", "thumbnail")} for video in job.videos] if job else []

    def choose(self, job_id, picks):
        """Cambia la playlist por los videos elegidos."""
        with self._lock:
            job = self._find(job_id)
            if not job or job.status != "choosing":
                return
            chosen = [job.videos[pick] for pick in sorted(set(picks)) if 0 <= pick < len(job.videos)]
            if not chosen:
                return
            position = self.jobs.index(job)
            self.jobs[position:position + 1] = [self._fill(self._sibling(job), video) for video in chosen]
        self._pump()

    def pending(self):
        with self._lock:
            return [job.saved() for job in self.jobs if job.status not in FINISHED]

    def restore(self, saved):
        """Devuelve a la cola lo que quedó pendiente en otra sesión."""
        for values in saved:
            job = Job(next(self._ids), **{name: values[name] for name in SAVED})
            unknown = job.kind == "link" and job.title == job.source
            job.status = "analyzing" if unknown else "queued"
            with self._lock:
                self.jobs.append(job)
            if unknown:
                self._analyzer.submit(self._analyze, job)
        self._pump()

    def cancel(self, job_id):
        with self._lock:
            job = self._find(job_id)
            if job and job.status not in FINISHED:
                job.stop.set()
                if job.status not in ACTIVE:
                    job.status = "cancelled"

    def retry(self, job_id):
        with self._lock:
            job = self._find(job_id)
            if not job or job.status not in ("error", "cancelled"):
                return
            job.stop = threading.Event()
            job.error, job.note, job.progress, job.info = None, None, 0.0, None
            unknown = job.kind == "link" and job.title == job.source  # nunca se llegó a analizar
            job.status = "analyzing" if unknown else "queued"
        if unknown:
            self._analyzer.submit(self._analyze, job)
        self._pump()

    def remove(self, job_id):
        with self._lock:
            self.jobs = [job for job in self.jobs if job.id != job_id or job.status not in FINISHED]

    def clear_finished(self):
        with self._lock:
            self.jobs = [job for job in self.jobs if job.status not in ("done", "cancelled")]

    def set_paused(self, paused):
        self.paused = bool(paused)
        self._pump()

    def set_parallel(self, count):
        self.parallel = max(1, min(5, int(count)))
        self._pump()

    def get(self, job_id):
        with self._lock:
            return self._find(job_id)

    def snapshot(self):
        with self._lock:
            return [job.public() for job in self.jobs]

    def close(self):
        with self._lock:
            self._closed = True
            for job in self.jobs:
                job.stop.set()
            threads = list(self._threads)
        self._analyzer.shutdown(wait=False, cancel_futures=True)
        deadline = time.monotonic() + 5
        for thread in threads:
            thread.join(max(0, deadline - time.monotonic()))
        shutil.rmtree(self._temp, ignore_errors=True)

    # --- por dentro ---
    def _new(self, kind, source, fmt, quality, folder, **extra):
        return Job(next(self._ids), kind, source, fmt, quality, str(folder), **extra)

    def _sibling(self, job):
        return self._new("link", job.source, job.fmt, job.quality, job.folder, start=job.start, end=job.end, subs=job.subs)

    def _find(self, job_id):
        return next((job for job in self.jobs if job.id == job_id), None)

    def _analyze(self, job):
        stop = job.stop
        if stop.is_set():
            return
        try:
            videos = self.engine.analyze(job.source)
        except Exception as error:
            with self._lock:
                if job.stop is stop and not stop.is_set():
                    self._fail(job, error)
            self._check_idle()
            return
        with self._lock:
            if job.stop is not stop or stop.is_set() or job not in self.jobs:
                return
            if len(videos) > 1:
                job.videos, job.status = videos, "choosing"
                job.title = videos[0].get("playlist") or job.title
            else:
                self._fill(job, videos[0])
        self._pump()

    @staticmethod
    def _fill(job, video):
        job.title, job.channel = video["title"], video["channel"]
        job.duration, job.thumbnail = video["duration"], video["thumbnail"]
        job.source = video["url"] or job.source
        job.info, job.info_time = video.get("info"), time.monotonic()
        job.status = "queued"
        return job

    def _pump(self):
        """Arranca trabajos mientras haya espacio."""
        with self._lock:
            if self.paused or self._closed:
                return
            running = sum(job.status in ACTIVE for job in self.jobs)
            waiting = [job for job in self.jobs if job.status == "queued"]
            for job in waiting[:max(0, self.parallel - running)]:
                job.status = "downloading" if job.kind == "link" else "converting"
                thread = threading.Thread(target=self._work, args=(job,), daemon=True)
                self._threads.add(thread)
                thread.start()

    def _work(self, job):
        folder = Path(tempfile.mkdtemp(dir=self._temp))

        def report(status, progress, speed, eta):
            with self._lock:
                job.status, job.speed, job.eta = status, speed, eta
                if progress is not None:
                    job.progress = progress

        try:
            args = (job.source, job.fmt, job.quality, folder, report, job.stop.is_set)
            caption = None
            if job.kind == "link":
                fresh = job.info if time.monotonic() - job.info_time < INFO_LIFETIME else None
                result, caption = self.engine.download(*args, info=fresh, start=job.start, end=job.end, subs=job.subs)
            else:
                result = self.engine.convert(*args, start=job.start, end=job.end)
            if job.stop.is_set():
                raise engine.Cancelled
            with self._move_lock:
                Path(job.folder).mkdir(parents=True, exist_ok=True)
                target = free_path(job.folder, result.name)
                shutil.move(result, target)
                if caption:
                    shutil.move(caption, target.with_suffix(".srt"))  # mismo nombre: el reproductor los une solo
            with self._lock:
                job.path, job.size = str(target), target.stat().st_size
                job.status, job.progress = "done", 1.0
                self._batch[0] += 1
                if job.kind == "link" and job.subs != "off" and job.fmt in VIDEO and not caption:
                    job.note = "no_subs"
        except engine.Cancelled:
            with self._lock:
                job.status = "cancelled"
        except Exception as error:
            with self._lock:
                self._fail(job, error)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
            with self._lock:
                job.info = job.speed = job.eta = None
                self._threads.discard(threading.current_thread())
            self._pump()
            self._check_idle()

    def _check_idle(self):
        with self._lock:
            busy = any(job.status not in FINISHED for job in self.jobs)
            if busy or self._closed or not any(self._batch):
                return
            done, failed = self._batch
            self._batch = [0, 0]
        self.on_idle(done, failed)

    def _fail(self, job, error):
        self._batch[1] += 1
        logging.warning("Falló %s: %s", job.source, error)
        job.status = "error"
        job.error = getattr(error, "code", None) or engine.error_code(str(error))
