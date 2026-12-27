// El gatito: duerme sin trabajo, mira el ovillo que avanza y salta cuando algo termina.
const cat = document.getElementById("cat");

function catLook(target) {
  const eyes = cat.getBoundingClientRect();
  const x = target.x - (eyes.left + eyes.width * .55), y = target.y - (eyes.top + eyes.height * .58);
  const far = Math.hypot(x, y) || 1;
  cat.style.setProperty("--ex", `${(x / far * 5).toFixed(1)}px`);
  cat.style.setProperty("--ey", `${(y / far * 4).toFixed(1)}px`);
}

function catMood(pending) {
  cat.classList.toggle("asleep", !pending && !document.getElementById("links").value);
  cat.classList.toggle("busy", pending > 0);
  const ball = document.querySelector("#jobs .downloading .ball, #jobs .converting .ball");
  if (!ball) return;
  const box = ball.getBoundingClientRect();
  catLook({ x: box.left + box.width / 2, y: box.top + box.height / 2 });
}

function catHop() {
  cat.classList.remove("hop");
  void cat.getBoundingClientRect();
  cat.classList.add("hop");
}
