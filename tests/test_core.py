"""Pruebas sin internet: la cola usa un motor falso y la conversión usa ffmpeg de verdad."""
import json
import subprocess
import threading
import time

import pytest

from descargatito import engine, formats, settings, updater
from descargatito import api as bridge
from descargatito.api import find_links, valid_pending
from descargatito.jobs import Queue, free_path


def wait(condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "se acabó el tiempo"
        time.sleep(0.01)


class FakeEngine:
    def __init__(self):
        self.gate, self.lock = threading.Event(), threading.Lock()
        self.running = self.peak = 0
        self.fail = set()

    def analyze(self, url):
        if "roto" in url:
            raise engine.EngineError("private")
        count = 3 if "lista" in url else 1
        return [{"title": f"video {n}", "channel": "", "duration": 1, "thumbnail": None, "url": f"{url}/{n}",
                 "playlist": "mi lista"}
                for n in range(count)]

    def download(self, url, fmt, quality, folder, report, cancelled, info=None, **options):
        with self.lock:
            self.running += 1
            self.peak = max(self.peak, self.running)
        try:
            while not self.gate.wait(0.01):
                if cancelled():
                    raise engine.Cancelled
            if url in self.fail:
                raise engine.EngineError("network")
            path = folder / f"video.{fmt}"
            path.write_text("ok")
            return path, None
        finally:
            with self.lock:
                self.running -= 1


@pytest.fixture
def fake():
    return FakeEngine()


@pytest.fixture
def queue(fake):
    queue = Queue(parallel=2, engine=fake)
    yield queue
    queue.close()
    assert not queue._temp.exists()


def statuses(queue):
    return [job["status"] for job in queue.snapshot()]


def test_respects_parallel_limit_and_never_overwrites(queue, fake, tmp_path):
    for n in range(5):
        queue.add_link(f"http://x/{n}", "mp4", "best", tmp_path)
    wait(lambda: sorted(statuses(queue)) == ["downloading"] * 2 + ["queued"] * 3)
    fake.gate.set()
    wait(lambda: statuses(queue) == ["done"] * 5)
    assert fake.peak == 2
    assert len(list(tmp_path.iterdir())) == 5


def test_playlist_waits_for_a_choice(queue, tmp_path):
    queue.set_paused(True)
    job = queue.add_link("http://x/lista", "mp3", "192", tmp_path, start=5.0)
    queue.add_link("http://x/otro", "mp3", "192", tmp_path)
    wait(lambda: statuses(queue) == ["choosing", "queued"])
    assert job.title == "mi lista" and len(queue.videos(job.id)) == 3
    queue.choose(job.id, [])
    assert statuses(queue) == ["choosing", "queued"]
    queue.choose(job.id, [2, 0, 99])
    assert [(item["title"], item["start"]) for item in queue.snapshot()] == [("video 0", 5.0), ("video 2", 5.0), ("video 0", None)]


def test_pending_survives_a_restart(queue, fake, tmp_path):
    queue.set_paused(True)
    queue.add_link("http://x/a", "mp3", "192", tmp_path, end=9.0)
    queue.add_link("http://x/lista", "mp4", "720", tmp_path)
    wait(lambda: statuses(queue) == ["queued", "choosing"])
    saved = json.loads(json.dumps(queue.pending()))
    other = Queue(engine=fake)
    other.set_paused(True)
    other.restore(valid_pending([*saved, {"kind": "roto"}]))
    wait(lambda: statuses(other)[0] == "queued" and statuses(other)[1] in ("queued", "choosing"))
    assert other.snapshot()[0]["end"] == 9.0
    other.close()


def test_tells_once_when_the_queue_is_empty(queue, fake, tmp_path):
    calls = []
    queue.on_idle = lambda *counts: calls.append(counts)
    for name in ("a", "b", "roto"):
        queue.add_link(f"http://x/{name}", "mp4", "best", tmp_path)
    wait(lambda: "error" in statuses(queue))
    fake.gate.set()
    wait(lambda: calls)
    time.sleep(0.05)
    assert calls == [(2, 1)]


def test_cancel_frees_the_slot_and_retry_works(queue, fake, tmp_path):
    queue.set_parallel(1)
    first = queue.add_link("http://x/a", "mp4", "best", tmp_path)
    wait(lambda: first.status == "downloading")
    second = queue.add_link("http://x/b", "mp4", "best", tmp_path)
    queue.cancel(first.id)
    wait(lambda: first.status == "cancelled" and second.status == "downloading")
    fake.gate.set()
    queue.retry(first.id)
    wait(lambda: statuses(queue) == ["done", "done"])


def test_failures_do_not_stop_the_rest(queue, fake, tmp_path):
    fake.fail.add("http://x/a/0")
    fake.gate.set()
    for name in ("a", "roto", "b"):
        queue.add_link(f"http://x/{name}", "mp4", "best", tmp_path)
    wait(lambda: statuses(queue) == ["error", "error", "done"])
    assert [job["error"] for job in queue.snapshot()] == ["network", "private", None]


def test_retry_analyzes_again_when_analysis_failed(queue, fake, tmp_path):
    queue.set_paused(True)
    working, fake.analyze = fake.analyze, lambda url: (_ for _ in ()).throw(engine.EngineError("network"))
    job = queue.add_link("http://x/lista", "mp4", "best", tmp_path)
    wait(lambda: job.status == "error")
    fake.analyze = working
    queue.retry(job.id)
    wait(lambda: statuses(queue) == ["choosing"])


def test_pause_holds_new_jobs(queue, fake, tmp_path):
    fake.gate.set()
    queue.set_paused(True)
    queue.add_link("http://x/a", "mp4", "best", tmp_path)
    wait(lambda: statuses(queue) == ["queued"])
    time.sleep(0.05)
    assert statuses(queue) == ["queued"]
    queue.set_paused(False)
    wait(lambda: statuses(queue) == ["done"])


def test_meter_joins_parts_and_never_goes_back():
    meter = engine.Meter({"video": 90, "audio": 10})
    assert meter.update("video", 45) == 0.45
    assert meter.update("video", 90) == 0.9
    assert meter.update("audio", 10, 30) == 0.9
    assert meter.update("audio", 30, 30) == 1.0


def test_analysis_forgets_the_format_it_chose(monkeypatch):
    found = {"id": "a", "title": "a", "webpage_url": "http://x/a", "formats": [{"format_id": "1"}],
             "requested_formats": [{"format_id": "1"}]}
    monkeypatch.setattr(engine.yt_dlp.YoutubeDL, "extract_info", lambda *_, **__: found)
    info = engine.analyze("http://x/a")[0]["info"]
    assert "requested_formats" not in info and info["formats"]


def test_error_codes():
    assert engine.error_code("ERROR: Private video. Sign in if you've been granted access") == "private"
    assert engine.error_code("Sign in to confirm you're not a bot") == "bot"
    assert engine.error_code("Unsupported URL: http://x") == "unsupported"
    assert engine.error_code("???") == "unknown"


def test_find_links_and_free_path(tmp_path):
    assert find_links("mira https://a.b/1 y\nhttps://a.b/2 https://a.b/1 file:///c") == ["https://a.b/1", "https://a.b/2"]
    (tmp_path / "a.mp3").touch()
    assert free_path(tmp_path, "a.mp3").name == "a (2).mp3"


def test_settings_survive_bad_files(tmp_path):
    path = tmp_path / "s.json"
    path.write_text('{"fmt": "mp3", "quality": "1080"}')
    assert settings.load(path) == settings.defaults()
    settings.save({**settings.defaults(), "fmt": "mp3", "quality": "192", "parallel": 99}, path)
    assert (settings.load(path)["fmt"], settings.load(path)["parallel"]) == ("mp3", 5)


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    path = tmp_path_factory.mktemp("muestra") / "gatito ñ.mp4"
    subprocess.run([engine.FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=s=321x241:d=2", "-f", "lavfi",
                    "-i", "sine=d=2", "-pix_fmt", "yuv444p", str(path)], check=True)
    return path


@pytest.mark.parametrize("fmt", formats.VIDEO + formats.AUDIO)
def test_converts_to_every_format(sample, tmp_path, fmt):
    seen = []
    result = engine.convert(sample, fmt, formats.qualities(fmt)[-1], tmp_path,
                            lambda status, progress, *_: seen.append(progress), lambda: False)
    probe = subprocess.run([engine.FFMPEG, "-hide_banner", "-i", str(result)], capture_output=True, text=True,
                           encoding="utf-8").stderr
    assert result.suffix == f".{fmt}" and "Audio:" in probe
    assert ("Video:" in probe) == (fmt in formats.VIDEO)
    assert seen[-1] > 0.9


def test_convert_reports_bad_file(tmp_path):
    bad = tmp_path / "malo.mp4"
    bad.write_text("no soy un video")
    with pytest.raises(engine.EngineError) as error:
        engine.convert(bad, "mp3", "192", tmp_path, lambda *_: None, lambda: False)
    assert error.value.code == "bad_file"


def test_help_opens_the_form(monkeypatch):
    opened = []
    monkeypatch.setattr(bridge.os, "startfile", opened.append)
    bridge.Api.open_help(None)
    assert opened == [bridge.HELP_FORM]


def test_reads_times():
    assert formats.parse_range("0:30", "1:15") == (30, 75)
    assert formats.parse_range("", "1:02:03,5") == (None, 3723.5)
    for start, end in (("a", ""), ("1:2:3:4", ""), ("-5", ""), ("1:15", "0:30"), ("", "0")):
        with pytest.raises(ValueError):
            formats.parse_range(start, end)


@pytest.mark.parametrize("fmt", ("mp4", "mp3"))
def test_trims(sample, tmp_path, fmt):
    result = engine.convert(sample, fmt, formats.qualities(fmt)[-1], tmp_path, lambda *_: None, lambda: False, 0.5, 1.5)
    probe = subprocess.run([engine.FFMPEG, "-hide_banner", "-i", str(result)], capture_output=True, text=True,
                           encoding="utf-8").stderr
    assert 0.9 < engine._seconds(probe.split("Duration: ")[1].split(",")[0]) < 1.2


def test_trim_after_the_end_is_an_error(sample, tmp_path):
    with pytest.raises(engine.EngineError) as error:
        engine.convert(sample, "mp3", "192", tmp_path, lambda *_: None, lambda: False, 50, None)
    assert error.value.code == "range"


def test_subtitles_are_cut_with_the_video(tmp_path):
    source = tmp_path / "a.srt"
    source.write_text("1\n00:00:01,000 --> 00:00:02,000\nantes\n\n2\n00:00:11,000 --> 00:00:12,000\ndentro\n\n"
                      "3\n00:00:40,000 --> 00:00:41,000\ndespués\n", "utf-8")
    text = engine._cut_subtitles(source, 10, 20).read_text("utf-8")
    assert "dentro" in text and "00:00:01,000" in text and "antes" not in text and "después" not in text


def test_picks_human_captions_first():
    info = {"subtitles": {"es-419": [], "en": []}, "automatic_captions": {"es": [], "fr": [], "fr-orig": []}}
    assert engine._caption_language(info, "es") == ("es-419", False)
    assert engine._caption_language(info, "fr") == ("fr-orig", True)
    assert engine._caption_language(info, "de") is None


def fake_pypi(url):
    needs = ['yt-dlp-ejs==0.9.9; extra == "default"']
    return {"info": {"version": "2999.01.02", "requires_dist": needs}, "url": url}


def test_update_only_keeps_an_engine_that_works(tmp_path):
    seen = []

    def unpack(data, folder):
        seen.append(data["url"])
        (folder / "yt_dlp").mkdir(exist_ok=True)

    with pytest.raises(RuntimeError):
        updater.update(tmp_path, fake_pypi, unpack, lambda folder: False)
    assert updater.installed_version(tmp_path) is None and not list(tmp_path.iterdir())
    assert updater.update(tmp_path, fake_pypi, unpack, lambda folder: True) == (True, "2999.01.02")
    assert updater.installed_version(tmp_path) == "2999.01.02"
    assert seen[-1] == "https://pypi.org/pypi/yt-dlp-ejs/0.9.9/json"
    assert updater.update(tmp_path, fake_pypi, unpack, lambda folder: True) == (False, "2999.01.02")


def test_update_rejects_a_tampered_file(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "_get", lambda url: b"otro contenido")
    data = {"urls": [{"filename": "yt_dlp-1-py3-none-any.whl", "url": "x", "digests": {"sha256": "0" * 64}}]}
    with pytest.raises(ValueError):
        updater._wheel(data, tmp_path)
    assert not list(tmp_path.iterdir())
