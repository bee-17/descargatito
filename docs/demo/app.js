const $ = id => document.getElementById(id);
const rows = new Map();
const TOOLS = { analyzing: ["cancel"], choosing: ["choose", "cancel"], queued: ["cancel"], downloading: ["cancel"], converting: ["cancel"],
  done: ["play", "show", "remove"], error: ["retry", "remove"], cancelled: ["retry", "remove"] };
const darkWindows = matchMedia("(prefers-color-scheme: dark)");
let api, setup, settings, t, paused = false, noticeTimer, picking = null, offered = new Set();

const clock = s => {
  s = Math.round(s);
  const parts = [Math.floor(s / 60) % 60, s % 60].map(n => String(n).padStart(2, "0"));
  return s >= 3600 ? `${Math.floor(s / 3600)}:${parts.join(":")}` : `${+parts[0]}:${parts[1]}`;
};
const bytes = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.ceil(n / 1e3)} KB`;

function notice(text) {
  $("notice").textContent = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { $("notice").textContent = ""; }, 5000);
}

function qualityName(quality, fmt) {
  if (quality === "best") return ["wav", "flac"].includes(fmt) ? t.lossless : t.best;
  return setup.video.includes(fmt) ? `${quality}p` : `${quality} kbps`;
}

function drawQualities() {
  const list = setup.qualities[settings.fmt];
  if (!list.includes(settings.quality)) settings.quality = list.includes("1080") ? "1080" : list[0];
  $("quality").replaceChildren(...list.map(q => new Option(qualityName(q, settings.fmt), q, false, q === settings.quality)));
  $("quality").disabled = list.length === 1;
}

function drawChips(kind) {
  $(kind).replaceChildren(...setup[kind].map(fmt => {
    const label = document.createElement("label"), input = document.createElement("input"), name = document.createElement("span");
    Object.assign(input, { type: "radio", name: "fmt", value: fmt, checked: fmt === settings.fmt });
    input.onchange = () => { settings.fmt = fmt; drawQualities(); drawSubs(); api.set_format(settings.fmt, settings.quality); };
    name.textContent = fmt.toUpperCase();
    label.append(input, name);
    return label;
  }));
}

function options(id, names, chosen) {
  $(id).replaceChildren(...Object.entries(names).map(([value, name]) => new Option(name, value, false, value === chosen)));
}

function drawTheme() {
  const dark = settings.theme === "dark" || settings.theme === "auto" && darkWindows.matches;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

function drawSubs() {
  $("subs").closest(".field").hidden = !setup.video.includes(settings.fmt);
}

function drawFolder() {
  $("folder").textContent = t.saveTo(settings.folder);
  $("folder").title = settings.folder;
}

function drawTexts() {
  t = TEXTS[settings.lang];
  document.documentElement.lang = settings.lang;
  for (const node of document.querySelectorAll("[data-t]")) node.textContent = t[node.dataset.t];
  options("subs", t.subNames, settings.subs);
  options("theme", t.themes, settings.theme);
  $("end").placeholder = t.end;
  $("start").setAttribute("aria-label", t.trim);
  $("end").setAttribute("aria-label", t.end);
  $("engine").textContent = t.engineNow(setup.engine);
  $("update-note").textContent = "";
  document.querySelector("#left span").textContent = t.left(setup.left);
  drawQualities();
  drawFolder();
  for (const row of rows.values()) row.tools = "";
}

function detail(job) {
  const target = `${job.fmt.toUpperCase()} ${qualityName(job.quality, job.fmt)}`;
  if (job.status === "downloading" || job.status === "converting") {
    return [job.progress && !(job.kind === "link" && job.status === "converting" && job.progress >= .99) ? `${Math.floor(job.progress * 100)}%` : "", job.speed ? `${bytes(job.speed)}/s` : "",
      job.eta ? t.remaining(clock(job.eta)) : "", target];
  }
  if (job.status === "error") return [];
  // El audio terminado puede ser una copia del original, con otro bitrate que el pedido.
  const name = job.status === "done" && setup.audio.includes(job.fmt) ? job.fmt.toUpperCase() : target;
  if (job.status === "choosing") return [t.videos(job.count), target];
  return [name, job.size ? bytes(job.size) : "", job.start || job.end ? t.trimmed : "", job.note ? t.noSubs : "", job.channel];
}

function makeRow() {
  const node = $("job").content.firstElementChild.cloneNode(true);
  const find = name => node.querySelector(name);
  const row = { node, img: find("img"), badge: find(".fmt"), time: find(".time"), status: "", title: find(".title"), track: find(".track"),
    state: find(".state"), detail: find(".detail"), box: find(".tools"), tools: "" };
  row.img.onerror = () => { row.img.hidden = true; };
  return row;
}

function drawJob(job) {
  let row = rows.get(job.id);
  if (!row) rows.set(job.id, row = makeRow());
  row.node.className = job.status + (job.kind === "link" || !job.progress ? " unknown" : "");
  if (job.status === "done" && row.status && row.status !== "done") catHop();
  row.status = job.status;
  row.badge.textContent = job.fmt;
  row.time.textContent = job.duration ? clock(job.duration) : "";
  if (job.thumbnail && row.img.getAttribute("src") !== job.thumbnail) {
    row.img.hidden = false;
    row.img.src = job.thumbnail;
  }
  row.title.textContent = row.title.title = job.title;
  row.track.style.setProperty("--at", `${job.progress * 100}%`);
  row.track.style.setProperty("--turn", `${Math.round(job.progress * 1800)}deg`);
  row.track.setAttribute("aria-valuenow", Math.round(job.progress * 100));
  row.track.setAttribute("aria-label", job.title);
  row.state.textContent = job.status === "error" ? t.errors[job.error] || t.errors.unknown : t.status[job.status];
  row.detail.textContent = detail(job).filter(Boolean).join(" · ");
  if (row.tools !== job.status) {
    row.tools = job.status;
    row.box.replaceChildren(...TOOLS[job.status].map(name => {
      const button = document.createElement("button");
      const named = ["play", "retry", "choose"].includes(name);
      button.className = named ? "quiet named" : "quiet";
      button.innerHTML = `<svg class="i"><use href="#i-${name}"/></svg>`;
      if (named) button.append(t.tools[name]);
      else button.title = t.tools[name];
      button.setAttribute("aria-label", `${t.tools[name]}: ${job.title}`);
      button.onclick = name === "choose" ? () => openPicker(job) : async () => { if (await api[name](job.id) === false) notice(t.gone); refresh(); };
      return button;
    }));
  }
  return row.node;
}

async function refresh() {
  const state = await api.state();
  paused = state.paused;
  const alive = new Set(state.jobs.map(job => job.id));
  for (const [id, row] of rows) if (!alive.has(id)) { row.node.remove(); rows.delete(id); }
  state.jobs.forEach((job, position) => {
    const node = drawJob(job), current = $("jobs").children[position];
    if (current !== node) $("jobs").insertBefore(node, current || null);
  });
  const pending = state.jobs.filter(job => !["done", "error", "cancelled"].includes(job.status)).length;
  $("queue-title").textContent = t.queue(pending);
  $("pause").textContent = paused ? t.resume : t.pause;
  $("pause").hidden = !pending && !paused;
  $("clear").hidden = !state.jobs.some(job => ["done", "cancelled"].includes(job.status));
  $("empty").hidden = state.jobs.length > 0;
  catMood(pending);
  const waiting = state.jobs.find(job => job.status === "choosing" && !offered.has(job.id));
  if (waiting && !document.querySelector("dialog[open]")) openPicker(waiting);
}

async function loop() {
  try { await refresh(); } finally { setTimeout(loop, 400); }
}

async function openPicker(job) {
  offered.add(job.id);
  picking = job.id;
  const videos = await api.videos(job.id);
  $("picker-title").textContent = t.pickTitle(job.title);
  $("videos").replaceChildren(...videos.map(video => {
    const row = $("video-row").content.firstElementChild.cloneNode(true), img = row.querySelector("img");
    row.querySelector("input").checked = true;
    row.querySelector(".title").textContent = video.title;
    row.querySelector(".time").textContent = video.duration ? clock(video.duration) : "";
    if (video.thumbnail) img.src = video.thumbnail;
    img.onerror = () => { img.hidden = true; };
    return row;
  }));
  countPicks();
  $("picker").showModal();
}

const pickBoxes = () => [...$("videos").querySelectorAll("input")];

function countPicks() {
  const boxes = pickBoxes(), count = boxes.filter(box => box.checked).length;
  $("all").checked = count === boxes.length;
  $("all").indeterminate = count > 0 && count < boxes.length;
  $("pick").textContent = t.pick(count);
  $("pick").disabled = !count;
}

const choices = () => ({ fmt: settings.fmt, quality: settings.quality, start: $("start").value, end: $("end").value,
  subs: settings.subs });

function added(result) {
  notice(result.error ? t.problems[result.error] : t.added(result.count));
  if (!result.error) $("start").value = $("end").value = "";
  refresh();
  return !result.error;
}

// Python la llama con las rutas de los archivos soltados en la ventana.
async function addPaths(paths) {
  if (paths.length) added(await api.add_paths(paths, choices()));
}

async function addLinks(text) {
  return added(await api.add_links(text, choices()));
}

function watchDrops() {
  let depth = 0;
  const show = visible => { $("drop").hidden = !visible; };
  addEventListener("dragenter", event => { event.preventDefault(); depth++; show(true); });
  addEventListener("dragover", event => event.preventDefault());
  addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); show(depth > 0); });
  addEventListener("drop", event => {
    event.preventDefault();
    depth = 0;
    show(false);
    const text = event.dataTransfer.getData("text/uri-list") || event.dataTransfer.getData("text");
    if (!event.dataTransfer.files.length && text) addLinks(text);
  });
}

async function start() {
  api = window.pywebview.api;
  setup = await api.setup();
  settings = setup.settings;
  t = TEXTS[settings.lang];
  drawChips("video");
  drawChips("audio");
  drawTheme();
  drawTexts();
  drawSubs();
  $("parallel").value = settings.parallel;

  $("add").onsubmit = async event => {
    event.preventDefault();
    if (await addLinks($("links").value)) $("links").value = "";
    $("links").focus();
  };
  $("links").onkeydown = event => {
    if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); $("add").requestSubmit(); }
  };
  $("files").onclick = async () => addPaths(await api.pick_files());
  watchDrops();
  $("quality").onchange = event => { settings.quality = event.target.value; api.set_format(settings.fmt, settings.quality); };
  $("parallel").onchange = event => { settings.parallel = +event.target.value; api.set_parallel(settings.parallel); };
  $("pause").onclick = async () => { await api.set_paused(!paused); if (!paused) notice(t.paused); refresh(); };
  $("clear").onclick = async () => { await api.clear_finished(); refresh(); };
  $("folder").onclick = () => api.open_folder();
  $("change").onclick = async () => { settings.folder = await api.choose_folder(); drawFolder(); };
  $("subs").onchange = event => { settings.subs = event.target.value; api.set_option("subs", settings.subs); };

  $("open-settings").onclick = () => $("settings").showModal();
  $("version").textContent = `Descargatito ${setup.version}`;
  $("lang").value = settings.lang;
  $("lang").onchange = event => {
    settings.lang = event.target.value;
    api.set_option("lang", settings.lang);
    drawTexts();
    refresh();
  };
  $("theme").onchange = event => { settings.theme = event.target.value; api.set_option("theme", settings.theme); drawTheme(); };
  darkWindows.onchange = drawTheme;
  $("notify").checked = settings.notify;
  $("notify").onchange = event => { settings.notify = event.target.checked; api.set_option("notify", settings.notify); };
  $("help").onclick = () => api.open_help();
  $("update").onclick = async () => {
    $("update").disabled = true;
    $("update").textContent = t.updating;
    $("update-note").textContent = "";
    const result = await api.update_engine();
    $("update").disabled = false;
    $("update").textContent = t.update;
    $("update-note").textContent = t.updates[result.status];
  };

  for (const button of document.querySelectorAll("[data-close]")) button.onclick = () => button.closest("dialog").close();
  $("all").onchange = event => { for (const box of pickBoxes()) box.checked = event.target.checked; countPicks(); };
  $("videos").onchange = countPicks;
  $("pick").onclick = async () => {
    const picks = pickBoxes().flatMap((box, position) => box.checked ? [position] : []);
    $("picker").close();
    await api.choose(picking, picks);
    refresh();
  };

  $("left").hidden = !setup.left;
  for (const [id, wanted] of [["left-yes", true], ["left-no", false]]) {
    $(id).onclick = async () => { $("left").hidden = true; await api.restore(wanted); refresh(); };
  }
  loop();
}
window.addEventListener("pywebviewready", start);
