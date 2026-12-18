// In the notebook look the globe gives way to a square of graph paper, one cell per question,
// shaded in pen as they are learned.
// Progress globes: a slowly turning globe of dots that turn white as things are learned.
// The big one on Home shows each item as its own dot on a faint lattice. Small ones (class "mini",
// on course cards and course pages) have fewer dots and simply light up the learned share of them.
(function () {
  "use strict";

  document.querySelectorAll("canvas#globe, canvas.globe").forEach(setup);

  function setup(canvas) {
  const mini = canvas.classList.contains("mini");
  const ctx = canvas.getContext("2d");
  const total = Number(canvas.dataset.total) || 0;
  const learned = Number(canvas.dataset.learned) || 0;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const COUNT = mini ? 150 : 760;
  const SCALE = mini ? 0.5 : 1; // dot size
  const TURN_SECONDS = 100;
  const TILT = 0.38;

  // Evenly spread points on a sphere (Fibonacci lattice).
  const golden = Math.PI * (3 - Math.sqrt(5));
  const points = [];
  for (let i = 0; i < COUNT; i++) {
    const y = 1 - (i / (COUNT - 1)) * 2;
    const r = Math.sqrt(1 - y * y);
    const theta = golden * i;
    points.push({ x: Math.cos(theta) * r, y: y, z: Math.sin(theta) * r, kind: 0 });
  }
  // Scatter the items over the lattice in a fixed pseudo-random order, so it looks the same each visit.
  const order = points.map((_, i) => i);
  let seed = 7;
  const rand = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  const shown = mini ? (total ? COUNT : 0) : Math.min(total, COUNT);
  const shownLearned = total ? Math.round((learned / total) * shown) : 0;
  for (let i = 0; i < shown; i++) points[order[i]].kind = i < shownLearned ? 2 : 1;

  let size = 0;
  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    size = canvas.clientWidth;
    canvas.width = canvas.height = Math.round(size * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  let angle = 0.6;
  let velocity = 0; // extra spin from dragging, eases back to nothing
  let dragging = false;
  let lastX = 0;

  // Dot colours come from the stylesheet, so each look can ink the globe its own way.
  let on = "246,236,201", off = "163,156,136";
  function colours() {
    const css = getComputedStyle(canvas);
    on = css.getPropertyValue("--globe-on").trim() || on;
    off = css.getPropertyValue("--globe-off").trim() || off;
  }
  colours();
  const paper = () => document.documentElement.classList.contains("paper");
  window.addEventListener("qbank-look", () => { colours(); draw(); });

  // Notebook look: a plotted square. Each question is a cell; learned cells are shaded, row by row.
  function drawPaper() {
    const side = mini ? 5 : Math.max(6, Math.min(12, Math.ceil(Math.sqrt(total))));
    const cells = side * side;
    const have = mini ? (total ? cells : 0) : Math.min(total, cells);
    const done = total ? Math.round((learned / total) * have) : 0;
    const pad = mini ? 1 : size * 0.08;
    const step = (size - pad * 2) / side;
    const inset = mini ? 0.5 : 1.5;
    ctx.lineWidth = 1;
    for (let i = 0; i < cells; i++) {
      const x = pad + (i % side) * step;
      const y = pad + Math.floor(i / side) * step;
      if (i < done) {
        ctx.fillStyle = "rgba(" + on + "," + (mini ? 0.8 : 0.78) + ")";
        ctx.fillRect(x + inset, y + inset, step - inset * 2, step - inset * 2);
      } else {
        ctx.strokeStyle = "rgba(" + off + "," + (i < have ? 0.55 : 0.2) + ")";
        ctx.strokeRect(Math.round(x + inset) + 0.5, Math.round(y + inset) + 0.5, Math.round(step - inset * 2) - 1, Math.round(step - inset * 2) - 1);
      }
    }
  }

  function draw() {
    ctx.clearRect(0, 0, size, size);
    if (paper()) return drawPaper();
    const radius = size * 0.44;
    const cx = size / 2;
    const cy = size / 2;
    const cosA = Math.cos(angle), sinA = Math.sin(angle);
    const cosT = Math.cos(TILT), sinT = Math.sin(TILT);
    for (const p of points) {
      const x = p.x * cosA + p.z * sinA;
      const z0 = -p.x * sinA + p.z * cosA;
      const y = p.y * cosT - z0 * sinT;
      const z = p.y * sinT + z0 * cosT;
      const depth = (z + 1) / 2; // 0 at the back, 1 at the front
      let alpha, r;
      if (p.kind === 2) {
        alpha = 0.25 + 0.75 * depth;
        r = 1.5 + 1.5 * depth;
        ctx.fillStyle = "rgba(" + on + "," + alpha.toFixed(3) + ")";
      } else if (p.kind === 1) {
        alpha = 0.18 + 0.5 * depth;
        r = 1.2 + 1.1 * depth;
        ctx.fillStyle = "rgba(" + off + "," + alpha.toFixed(3) + ")";
      } else {
        alpha = 0.1 + 0.3 * depth;
        r = 0.8 + 0.8 * depth;
        ctx.fillStyle = "rgba(" + off + "," + alpha.toFixed(3) + ")";
      }
      ctx.beginPath();
      ctx.arc(cx + x * radius, cy - y * radius, r * SCALE, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  let last = performance.now();
  function frame(now) {
    if (!canvas.isConnected) return;
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (!dragging) {
      angle += ((Math.PI * 2) / TURN_SECONDS) * dt + velocity * dt;
      velocity *= Math.pow(0.12, dt); // ease back to the slow turn
    }
    if (!paper()) draw();
    requestAnimationFrame(frame);
  }

  if (!mini) canvas.addEventListener("pointerdown", (e) => {
    if (paper()) return;
    dragging = true;
    lastX = e.clientX;
    velocity = 0;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const dx = e.clientX - lastX;
    lastX = e.clientX;
    angle += dx * 0.006;
    velocity = dx * 0.35;
    if (reduced) draw();
  });
  const release = () => (dragging = false);
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  new ResizeObserver(() => {
    resize();
    draw();
  }).observe(canvas);
  resize();
  draw();
  if (!reduced) requestAnimationFrame(frame);
  }
})();
