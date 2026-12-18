// CV "camera" for the call page.
//
// The candidate's CV PDF lies open on the left (whole first page visible, nothing marked).
// For every question the server sends a highlight event and this module plays a short animation,
// like a video:
//   1. zoom out to the whole page (if it was zoomed in),
//   2. the camera moves and zooms in on the passage the question is about,
//   3. the passage is marked live: a yellow highlighter wipes over each line, then a red pen underlines it,
//      for a gap a dashed line with a "Gap: MM/YYYY - MM/YYYY" pill appears between the two entries,
//   4. the rest of the page is dimmed a little, so the eye goes to the marked passage.
// clear() removes the marks and zooms back out to the whole page.
//
// Usage: await CvHighlight.load(url, cameraEl, viewportEl); await CvHighlight.show(event); await CvHighlight.clear();
// event = {groups: [[anchor, ...], ...], kind, label} (see backend/app/services/highlights.py)
const CvHighlight = (() => {
  const RENDER_SCALE = 2.5;   // canvas resolution, sharp also when zoomed in
  const ZOOM_MS = 1100;       // camera move (keep in sync with the CSS transition)
  const MAX_ZOOM = 2.6;
  let pages = [];             // {el, width, height} width/height in PDF units
  let items = [];             // {page, x, y, w, h} in PDF units
  let index = "";             // normalised text of the whole CV
  let charToItem = [];        // index position -> item number
  let camera = null;
  let viewport = null;
  let loaded = false;
  let zoomed = false;
  let free = false;           // free scrolling (after the call)

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const normalise = (s) => s
    .normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/[^a-z0-9]+/g, " ");

  async function load(url, cameraEl, viewportEl) {
    camera = cameraEl;
    viewport = viewportEl;
    if (!window.pdfjsLib) throw new Error("pdf.js did not load");
    pdfjsLib.GlobalWorkerOptions.workerSrc =
      "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
    const pdf = await pdfjsLib.getDocument(url).promise;
    pages = []; items = []; index = ""; charToItem = []; loaded = false; zoomed = false;
    camera.innerHTML = "";
    for (let n = 1; n <= pdf.numPages; n++) {
      const page = await pdf.getPage(n);
      const vp1 = page.getViewport({ scale: 1 });
      const vp = page.getViewport({ scale: RENDER_SCALE });
      const el = document.createElement("div");
      el.className = "cv-page";
      el.style.aspectRatio = `${vp1.width} / ${vp1.height}`;
      const canvas = document.createElement("canvas");
      canvas.width = vp.width;
      canvas.height = vp.height;
      el.appendChild(canvas);
      camera.appendChild(el);
      await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
      const pageNo = pages.length;
      pages.push({ el, width: vp1.width, height: vp1.height });

      const text = await page.getTextContent();
      for (const it of text.items) {
        if (!it.str) continue;
        const tx = pdfjsLib.Util.transform(vp1.transform, it.transform);
        const h = Math.hypot(tx[2], tx[3]);
        items.push({ page: pageNo, x: tx[4], y: tx[5] - h, w: it.width, h });
        const piece = normalise(it.str) + " ";
        for (let i = 0; i < piece.length; i++) charToItem.push(items.length - 1);
        index += piece;
      }
    }
    loaded = true;
    if (!free) overview(0, false);
    return true;
  }

  // ---------- camera ----------

  function setCamera(scale, tx, ty, animate = true) {
    camera.classList.toggle("moving", animate);
    camera.style.transform = `translate(${tx}px, ${ty}px) scale(${scale})`;
  }

  // Whole page `pno` visible and centred.
  function overview(pno = 0, animate = true) {
    if (!loaded || free) return;
    const p = pages[pno].el;
    const vw = viewport.clientWidth, vh = viewport.clientHeight;
    const s = Math.min(1, (vh * 0.94) / p.offsetHeight, (vw * 0.94) / p.offsetWidth);
    setCamera(s, (vw - camera.offsetWidth * s) / 2, vh * 0.03 - p.offsetTop * s, animate);
    viewport.classList.remove("focus");
    zoomed = false;
  }

  // Camera on a box {x, y, w, h} in camera pixels.
  function zoomTo(box) {
    const vw = viewport.clientWidth, vh = viewport.clientHeight;
    // the whole passage must fit (never cut off), at most MAX_ZOOM
    let s = Math.min(MAX_ZOOM, (vw * 0.88) / box.w, (vh * 0.8) / box.h);
    s = Math.max(s, 0.3);
    let tx = vw / 2 - (box.x + box.w / 2) * s;
    let ty = vh / 2 - (box.y + box.h / 2) * s;
    tx = Math.min(0, Math.max(vw - camera.offsetWidth * s, tx)); // do not leave the page sideways
    setCamera(s, tx, ty, true);
    zoomed = true;
  }

  // ---------- finding the passage ----------

  function find(anchor, from) {
    const needle = normalise(anchor).trim();
    if (!needle) return null;
    let at = index.indexOf(needle, from);
    if (at < 0) at = index.indexOf(needle);
    if (at < 0) return null;
    const hit = new Set();
    for (let i = at; i < at + needle.length; i++) hit.add(charToItem[i]);
    return { end: at + needle.length, items: hit };
  }

  // Matched text items merged into one box per line (PDF units).
  function lineBoxes(itemIds) {
    const lines = [];
    for (const id of [...itemIds].sort((a, b) => a - b)) {
      const it = items[id];
      const line = lines.find((l) => l.page === it.page && Math.abs(l.y - it.y) < it.h * 0.5);
      if (line) {
        const right = Math.max(line.x + line.w, it.x + it.w);
        line.x = Math.min(line.x, it.x);
        line.w = right - line.x;
        line.h = Math.max(line.h, it.h);
      } else {
        lines.push({ ...it });
      }
    }
    return lines.sort((a, b) => a.page - b.page || a.y - b.y);
  }

  // PDF units on page -> camera pixels
  function toCamera(b) {
    const p = pages[b.page];
    const k = p.el.offsetWidth / p.width;
    return { x: p.el.offsetLeft + b.x * k, y: p.el.offsetTop + b.y * k, w: b.w * k, h: b.h * k };
  }

  function place(el, page, x, y, w, h) {
    const p = pages[page];
    el.style.left = `${(x / p.width) * 100}%`;
    el.style.top = `${(y / p.height) * 100}%`;
    if (w != null) el.style.width = `${(w / p.width) * 100}%`;
    if (h != null) el.style.height = `${(h / p.height) * 100}%`;
    p.el.appendChild(el);
    return el;
  }

  // ---------- public ----------

  function removeMarks() {
    document.querySelectorAll(".cv-hl, .cv-ul, .cv-gap, .cv-ghost").forEach((el) => {
      el.classList.add("out");
      setTimeout(() => el.remove(), 350);
    });
  }

  // Marks away, back to the whole page.
  async function clear() {
    const had = document.querySelector(".cv-hl, .cv-gap");
    removeMarks();
    if (zoomed) {
      overview(0);
      await sleep(ZOOM_MS);
    } else if (had) {
      await sleep(300);
    }
  }

  // Play the zoom-and-mark animation. Resolves when it is finished; true when a passage was marked.
  async function show(event) {
    if (!loaded || free) return false;
    const groupBoxes = [];
    for (const group of (event && event.groups) || []) {
      const hit = new Set();
      let from = 0;
      for (const anchor of group) {
        const r = find(anchor, from);
        if (!r) continue;
        r.items.forEach((i) => hit.add(i));
        from = r.end;
      }
      if (hit.size) groupBoxes.push(lineBoxes(hit));
    }
    let all = groupBoxes.flat();

    // Topic not in the CV: write it into the CV in pale italics (below the last line), then zoom and underline it.
    if (!all.length && event && event.ghost) {
      if (zoomed || document.querySelector(".cv-hl, .cv-gap, .cv-ghost")) {
        removeMarks();
        overview(pages.length - 1);
        await sleep(ZOOM_MS * 0.8);
      }
      const box = addGhost(event.ghost_label, event.ghost);
      groupBoxes.push([box]);
      all = [box];
      await sleep(500);
    }
    // 1. back to the whole page
    if (zoomed || document.querySelector(".cv-hl, .cv-gap")) {
      removeMarks();
      overview(all.length ? all[0].page : 0);
      await sleep(ZOOM_MS * 0.8);
    }
    if (!all.length) return false;

    // 2. + 3. for each place in the CV: camera to it, then mark it live (highlighter, then the pen underline).
    // A gap is one place (both entries around it); other questions visit their places one after another.
    const places = event.kind === "gap" ? [all] : groupBoxes;
    for (let pi = 0; pi < places.length; pi++) {
      const set = places[pi].filter((b) => b.page === places[pi][0].page);
      const cam = set.map(toCamera);
      const x0 = Math.min(...cam.map((b) => b.x)), y0 = Math.min(...cam.map((b) => b.y));
      const x1 = Math.max(...cam.map((b) => b.x + b.w)), y1 = Math.max(...cam.map((b) => b.y + b.h));
      const pad = 18;
      await sleep(pi ? 450 : 250);
      zoomTo({ x: x0 - pad, y: y0 - pad, w: x1 - x0 + pad * 2, h: y1 - y0 + pad * 2 });
      viewport.classList.add("focus");
      await sleep(ZOOM_MS);
      mark(set, event.kind === "gap" ? groupBoxes : null, event.label);
      await sleep(set.length * 220 + set.length * 160 + 700);
    }
    return true;
  }

  function mark(set, gapGroups, label) {
    const p = 2.5;
    set.forEach((b, i) => {
      const hl = document.createElement("div");
      hl.className = "cv-hl";
      hl.style.animationDelay = `${i * 220}ms`;
      place(hl, b.page, b.x - p, b.y - p, b.w + p * 2, b.h + p * 2);
      const ul = document.createElement("div");
      ul.className = "cv-ul";
      ul.style.animationDelay = `${set.length * 220 + 150 + i * 160}ms`;
      place(ul, b.page, b.x - p, b.y + b.h + 1.2, b.w + p * 2, null);
    });
    if (gapGroups && label) drawGap(gapGroups, label, set.length * 220 + 200);
  }

  // Pale italic text under the last line of the CV. Returns its box (PDF units) for zoom and underline.
  function addGhost(labelText, text) {
    const pno = pages.length - 1;
    const pg = pages[pno];
    const onPage = items.filter((it) => it.page === pno);
    const left = Math.min(...items.map((it) => it.x));
    const bottom = Math.max(...onPage.map((it) => it.y + it.h));
    const width = pg.width - 2 * left;
    const el = document.createElement("div");
    el.className = "cv-ghost";
    el.style.fontSize = `${(10 * pg.el.offsetWidth) / pg.width}px`;
    const l = document.createElement("span");
    l.className = "cv-ghost-label";
    l.textContent = labelText || "";
    const t = document.createElement("span");
    t.textContent = text;
    el.append(l, t);
    place(el, pno, left, bottom + 16, width, null);
    const k = pg.el.offsetWidth / pg.width;
    const h = el.offsetHeight / k;
    const w = Math.min(width, Math.max(l.offsetWidth, t.offsetWidth) / k);
    return { page: pno, x: left, y: bottom + 16, w, h };
  }

  // Gap marker midway between the later entry and the text line above it.
  function drawGap(groupBoxes, label, delay) {
    const order = (b) => b.page * 100000 + b.y;
    const tops = groupBoxes.map((boxes) => boxes.reduce((a, b) => (order(b) < order(a) ? b : a)));
    const lower = tops.reduce((a, b) => (order(b) > order(a) ? b : a));
    const pg = pages[lower.page];
    const above = items.filter((it) => it.page === lower.page && it.y + it.h <= lower.y + 0.5);
    const prevBottom = above.length ? Math.max(...above.map((it) => it.y + it.h)) : lower.y - lower.h;
    const el = document.createElement("div");
    el.className = "cv-gap";
    el.style.animationDelay = `${delay}ms`;
    const pill = document.createElement("span");
    pill.textContent = label;
    pill.style.animationDelay = `${delay + 350}ms`;
    el.appendChild(pill);
    place(el, lower.page, pg.width * 0.06, (prevBottom + lower.y) / 2 - 1, pg.width * 0.88, null);
  }

  // After the call: normal scrolling through all pages (updated CV).
  function setFree(on) {
    free = on;
    viewport.classList.toggle("free", on);
    viewport.classList.remove("focus");
    camera.classList.remove("moving");
    camera.style.transform = on ? "none" : camera.style.transform;
    zoomed = false;
    if (!on && loaded) overview(0, false);
  }

  // Safety check: is this text (e.g. the candidate's name) in the CV that was loaded?
  const contains = (text) => !!text && index.includes(normalise(text).trim());

  window.addEventListener("resize", () => { if (loaded && !free && !zoomed) overview(0, false); });

  return { load, show, clear, overview, setFree, contains, get loaded() { return loaded; } };
})();
