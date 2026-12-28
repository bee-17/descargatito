// Reemplaza a Python en la página: la interfaz es la real, las descargas son de mentira.
(() => {
  const VIDEO = ["mp4", "mkv", "webm"], AUDIO = ["mp3", "m4a", "wav", "flac", "opus"];
  const HEIGHTS = ["best", "2160", "1440", "1080", "720", "480", "360"], RATES = ["320", "192", "128"];
  const lang = new URLSearchParams(location.search).get("lang") === "en" ? "en" : "es";
  const TITLES = {
    es: ["Gatito descubre una caja", "Lluvia y ronroneos para dormir", "Cómo tejer una bufanda pequeña", "Siesta al sol, 10 minutos", "Gato contra pepino, la revancha"],
    en: ["Kitten discovers a box", "Rain and purring for sleep", "How to knit a tiny scarf", "Nap in the sun, 10 minutes", "Cat versus cucumber, the rematch"],
  }[lang];
  const COLORS = [["#f6b8a8", "#ffd58c"], ["#7f9fd0", "#e9e4f5"], ["#8fcdb4", "#f4a259"], ["#ffd98a", "#b98b73"], ["#a9d6a0", "#5c6b7a"]];
  const picture = n => {
    const [back, fur] = COLORS[n % COLORS.length];
    return "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 90"><rect width="160" height="90" fill="${back}"/><path d="M48 90V34l18 12h28l18-12v56z" fill="${fur}"/><g fill="#213a4f"><circle cx="68" cy="64" r="4"/><circle cx="92" cy="64" r="4"/></g><path d="M74 71q3 4 6 0q3 4 6 0" fill="none" stroke="#213a4f" stroke-width="2.4" stroke-linecap="round"/></svg>`);
  };
  const LENGTHS = [204, 3600, 512, 600, 97];
  const settings = { folder: "Descargas\\Descargatito", fmt: "mp4", quality: "1080", subs: "off", parallel: 2, lang, theme: "auto", notify: true };
  let jobs = [], ids = 0, turn = 0, paused = false, last = performance.now();

  const make = (n, options, extra = {}) => ({ id: ++ids, kind: "link", status: "analyzing", wait: .9, title: TITLES[n % 5], channel: "Demo",
    duration: LENGTHS[n % 5], thumbnail: picture(n), progress: 0, speed: null, eta: null, error: null, note: null, size: null, count: 0,
    fmt: options.fmt, quality: options.quality, start: +!!options.start, end: +!!options.end, total: (VIDEO.includes(options.fmt) ? 90 : 9) * (1 + n % 3 / 2), ...extra });

  function advance() {
    const now = performance.now(), step = Math.min(1, (now - last) / 1000);
    last = now;
    for (const job of jobs) {
      if (job.status === "analyzing" && (job.wait -= step) <= 0) job.status = job.count ? "choosing" : "queued";
      if (job.status === "downloading") {
        job.speed = job.total * 1e6 / 9 * (.8 + .3 * Math.sin(now / 700 + job.id));
        job.progress = Math.min(1, job.progress + job.speed * step / (job.total * 1e6));
        job.eta = (1 - job.progress) * 9;
        if (job.progress >= 1) Object.assign(job, { status: "converting", wait: 1.4, speed: null, eta: null });
      } else if (job.status === "converting") {
        if (job.kind === "file") job.progress = Math.min(1, job.progress + step / 5);
        if (job.kind === "file" ? job.progress >= 1 : (job.wait -= step) <= 0) Object.assign(job, { status: "done", size: job.total * 1e6 });
      }
    }
    let free = settings.parallel - jobs.filter(job => ["downloading", "converting"].includes(job.status)).length;
    for (const job of jobs) if (!paused && free > 0 && job.status === "queued") { job.status = job.kind === "file" ? "converting" : "downloading"; free--; }
  }

  const time = text => text.trim() ? text.split(":").reduce((sum, part) => sum * 60 + (/^\d+([.,]\d+)?$/.test(part) ? parseFloat(part) : NaN), 0) : null;
  const problem = options => {
    const start = time(options.start), end = time(options.end);
    if (Number.isNaN(start) || Number.isNaN(end)) return "bad_time";
    return end !== null && end <= (start || 0) ? "bad_range" : null;
  };
  const find = id => jobs.find(job => job.id === id);
  const PLAYLIST = lang === "es" ? "Tardes de gatos" : "Cat afternoons";

  const api = {
    setup: async () => ({ version: "1.1.2 (demo)", engine: "demo", video: VIDEO, audio: AUDIO, left: 0, settings,
      qualities: Object.fromEntries([...VIDEO, ...AUDIO].map(f => [f, VIDEO.includes(f) ? HEIGHTS : ["wav", "flac"].includes(f) ? ["best"] : RATES])) }),
    state: async () => { advance(); return { paused, jobs: jobs.map(job => ({ ...job })) }; },
    add_links: async (text, options) => {
      const links = text.match(/https?:\/\/\S+/gi) || [], error = links.length ? problem(options) : "no_links";
      if (error) return { error };
      for (const link of links) jobs.push(/list/i.test(link) ? make(turn, options, { count: 5, title: PLAYLIST, duration: null }) : make(turn++, options));
      return { count: links.length };
    },
    add_paths: async (paths, options) => {
      const error = problem(options);
      if (error) return { error };
      for (const path of paths) jobs.push(make(0, options, { kind: "file", status: "queued", title: path, thumbnail: null, duration: null, channel: "" }));
      return { count: paths.length };
    },
    pick_files: async () => [lang === "es" ? "mi gatito.mov" : "my kitten.mov"],
    videos: async () => TITLES.map((title, n) => ({ title, duration: LENGTHS[n], thumbnail: picture(n) })),
    choose: async (id, picks) => {
      const job = find(id);
      if (job && picks.length) jobs.splice(jobs.indexOf(job), 1, ...picks.map(n => make(n, job, { status: "queued" })));
    },
    cancel: async id => { const job = find(id); if (job) Object.assign(job, { status: "cancelled", speed: null, eta: null }); },
    retry: async id => { const job = find(id); if (job) Object.assign(job, { status: "queued", progress: 0 }); },
    remove: async id => { jobs = jobs.filter(job => job.id !== id); },
    clear_finished: async () => { jobs = jobs.filter(job => !["done", "cancelled"].includes(job.status)); },
    set_paused: async value => { paused = value; },
    set_parallel: async value => { settings.parallel = value; },
    update_engine: async () => { await new Promise(done => setTimeout(done, 1200)); return { status: "current" }; },
    open_help: async () => { open("https://forms.gle/dHQvcR6xyeLvorWt9", "_blank", "noopener"); },
    choose_folder: async () => settings.folder,
  };
  window.pywebview = { api: new Proxy(api, { get: (own, name) => own[name] || (async () => true) }) };

  const defaults = { ...settings, start: "", end: "" };
  jobs = [make(0, defaults, { status: "downloading", progress: .35 }), make(1, { ...defaults, fmt: "mp3", quality: "320" }, { status: "downloading", progress: .1 }),
    make(2, defaults, { status: "queued" })];
  turn = 3;
  document.getElementById("links").value = "https://example.com/playlist";
  addEventListener("load", () => {
    // En la página, soltar un archivo también lo "convierte", sin leerlo ni enviarlo.
    addEventListener("drop", event => { if (event.dataTransfer.files.length) addPaths([...event.dataTransfer.files].map(file => file.name)); });
    dispatchEvent(new Event("pywebviewready"));
  });
})();
