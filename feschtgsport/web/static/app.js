// Feschtgsport web view: leaflets to flip through, offers to search.

const $ = (sel) => document.querySelector(sel);
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = { view: "leaflets", chain: null, leaflets: [], offers: [], today: null };

// ------------------------------------------------------------------ helpers
const weekday = new Intl.DateTimeFormat("de-AT", { weekday: "short" });
function shortDate(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T12:00:00");
  const wd = weekday.format(d).replace(".", "");
  return `${wd} ${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.`;
}
const euro = (v) => v == null ? "" : v.toFixed(2).replace(".", ",");
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null && c !== false) node.append(c);
  return node;
}
async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}
function showEmpty(text) {
  const p = $("#empty");
  p.textContent = text || "";
  p.hidden = !text;
}

// ------------------------------------------------------------------ theme
$("#theme").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("feschtgsport-theme", root.dataset.theme); } catch (e) {}
});

// ------------------------------------------------------------------ views
for (const b of document.querySelectorAll(".views button")) {
  b.addEventListener("click", () => setView(b.dataset.view));
}
function setView(view) {
  state.view = view;
  for (const b of document.querySelectorAll(".views button")) b.setAttribute("aria-pressed", String(b.dataset.view === view));
  $("#view-leaflets").hidden = view !== "leaflets";
  $("#view-offers").hidden = view !== "offers";
  renderChips();
  if (view === "leaflets") renderLeaflets(); else loadOffers();
}

function renderChips() {
  const chains = new Map();
  const source = state.view === "leaflets" ? state.leaflets : state.offers;
  for (const x of source) chains.set(x.chain, x.chainName);
  if (state.chain && !chains.has(state.chain) && state.view === "leaflets") state.chain = null;
  const box = $("#chips");
  box.replaceChildren();
  const chip = (slug, name) => el("button", {
    type: "button", "aria-pressed": String(state.chain === slug),
    onclick: () => { state.chain = slug; renderChips(); state.view === "leaflets" ? renderLeaflets() : loadOffers(); },
  }, name);
  box.append(chip(null, "Alle"));
  [...chains.entries()].sort((a, b) => a[1].localeCompare(b[1], "de")).forEach(([s, n]) => box.append(chip(s, n)));
  box.hidden = chains.size < 2;
}

// ------------------------------------------------------------------ leaflets
async function loadLeaflets() {
  try {
    const data = await getJSON("/api/leaflets");
    state.leaflets = data.leaflets;
    state.today = data.today;
  } catch (e) {
    showEmpty("Die Flugblätter konnten nicht geladen werden. Läuft der Server?");
    return;
  }
  renderChips();
  renderLeaflets();
  const hash = decodeURIComponent(location.hash.slice(1));
  const linked = state.leaflets.find((l) => `${l.source}/${l.id}` === hash);
  if (linked) openReader(linked);
}

function leafletCard(l) {
  const cover = el("div", { class: "cover" });
  if (l.cover) {
    const img = el("img", { src: l.cover, alt: "", loading: "lazy", decoding: "async" });
    img.addEventListener("error", () => img.replaceWith(el("span", { class: "blank" }, l.chainName)), { once: true });
    cover.append(img);
  } else {
    cover.append(el("span", { class: "blank" }, l.chainName));
  }
  const when = l.upcoming
    ? el("span", { class: "tag" }, `ab ${shortDate(l.validFrom)}`)
    : el("span", {}, l.validTo ? `bis ${shortDate(l.validTo)}` : "solange der Vorrat reicht");
  return el("li", {},
    el("button", { class: "leaflet", type: "button", onclick: () => openReader(l),
                   "aria-label": `${l.chainName}: ${l.title} öffnen` },
      cover,
      el("span", { class: "chain" }, l.chainName),
      el("span", { class: "title" }, l.title),
      el("span", { class: "when" }, when, l.pages ? el("span", { class: "pages" }, `${l.pages} Seiten`) : null)));
}

function renderLeaflets() {
  const list = state.leaflets.filter((l) => !state.chain || l.chain === state.chain);
  const groups = $("#leaflet-groups");
  groups.replaceChildren();
  if (!state.leaflets.length) {
    showEmpty("Noch keine Flugblätter gesammelt. Starte die Sammlung mit „feschtgsport collect --kind leaflets“.");
    return;
  }
  showEmpty("");
  const now = list.filter((l) => !l.upcoming);
  const soon = list.filter((l) => l.upcoming);
  for (const [title, items] of [["Gilt jetzt", now], ["Demnächst", soon]]) {
    if (!items.length) continue;
    groups.append(el("section", { class: "group" },
      el("h2", {}, title, el("small", {}, `${items.length} ${items.length === 1 ? "Flugblatt" : "Flugblätter"}`)),
      el("ol", { class: "grid" }, items.map(leafletCard))));
  }
}

// ------------------------------------------------------------------ reader
const reader = $("#reader");
let book = null;          // St.PageFlip instance
let pdfDoc = null;        // PDF.js document, when the leaflet is a PDF
let current = null;       // the open leaflet
let pageCount = 0;
let pageAspect = 0.707;   // width / height of one page
let rendered = new Set(); // PDF pages already drawn

reader.addEventListener("close", closeReader);
$("#reader-close").addEventListener("click", () => reader.close());
$("#prev").addEventListener("click", () => book && book.flipPrev());
$("#next").addEventListener("click", () => book && book.flipNext());
reader.addEventListener("keydown", (e) => {
  if (!book) return;
  if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); book.flipNext(); }
  if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); book.flipPrev(); }
});
let resizeTimer = null;
window.addEventListener("resize", () => {
  if (!reader.open || !book) return;
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => buildBook(book.getCurrentPageIndex()), 200);
});

function note(text, link) {
  const p = $("#stage-note");
  p.replaceChildren(text, link ? el("br") : null,
    link ? el("a", { href: link, target: "_blank", rel: "noopener" }, "Beim Händler öffnen") : null);
  p.hidden = !text;
}

async function openReader(l) {
  current = l;
  $("#reader-title").textContent = `${l.chainName} ${l.title}`;
  const range = l.upcoming ? `ab ${shortDate(l.validFrom)}` : (l.validTo ? `gültig bis ${shortDate(l.validTo)}` : "");
  $("#reader-meta").textContent = [range, l.region].filter(Boolean).join(", ");
  const pdf = $("#reader-pdf");
  pdf.hidden = !l.pdf;
  pdf.href = l.pdf ? `/api/pdf/${encodeURIComponent(l.source)}/${encodeURIComponent(l.id)}` : "#";
  const src = $("#reader-source");
  src.hidden = !l.url;
  src.href = l.url || "#";
  setupProducts(l);
  $("#counter").textContent = "";
  note("");
  setControls(true);
  reader.showModal();
  history.replaceState(null, "", `#${encodeURIComponent(l.source + "/" + l.id)}`);

  try {
    if (l.pageImages && l.pageImages.length) {
      pageCount = l.pageImages.length;
      pageAspect = await imageAspect(l.pageImages[0], 0);
      buildBook(0);
    } else if (l.pdf) {
      note("Seiten werden geladen …");
      await openPdf(l);
      note("");
      buildBook(0);
    } else {
      note("Dieses Flugblatt lässt sich hier nicht durchblättern.", l.url);
      setControls(false);
    }
  } catch (e) {
    console.error(e);
    note("Das Flugblatt konnte nicht geladen werden.", l.url);
    setControls(false);
  }
}

function closeReader() {
  if (book) { book.destroy(); book = null; }
  if (pdfDoc) { pdfDoc.destroy(); pdfDoc = null; }
  rendered = new Set();
  $("#book").replaceChildren();
  current = null;
  if (location.hash) history.replaceState(null, "", location.pathname);
}

function imageAspect(url, n) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img.naturalWidth / img.naturalHeight || 0.707);
    img.onerror = () => {
      if (!img.dataset.proxied && current) {
        img.dataset.proxied = "1";
        img.src = pageProxy(n);
      } else resolve(0.707);
    };
    img.src = url;
  });
}
const pageProxy = (n) => `/api/page/${encodeURIComponent(current.source)}/${encodeURIComponent(current.id)}/${n}`;

function pageNodes() {
  const nodes = [];
  for (let i = 0; i < pageCount; i++) {
    const page = el("div", { class: "page", "data-density": i === 0 || i === pageCount - 1 ? "hard" : "soft" });
    if (pdfDoc) {
      page.append(el("canvas", { "aria-label": `Seite ${i + 1}` }));
    } else {
      const img = el("img", { src: current.pageImages[i], alt: `Seite ${i + 1}`, loading: i < 4 ? "eager" : "lazy",
                              decoding: "async", draggable: "false" });
      img.addEventListener("error", () => { if (!img.dataset.proxied) { img.dataset.proxied = "1"; img.src = pageProxy(i); } });
      page.append(img);
    }
    nodes.push(page);
  }
  return nodes;
}

function buildBook(startPage) {
  if (book) { book.destroy(); book = null; }
  const holder = $("#book");
  holder.replaceChildren();
  const stage = $("#stage").getBoundingClientRect();
  const availW = stage.width - 24, availH = stage.height - 16;
  // two pages side by side when they fit at a readable size, else one page
  let h = availH, w = h * pageAspect;
  const spread = w * 2 <= availW && availW > 700;
  if (!spread && w > availW) { w = availW; h = w / pageAspect; }
  if (spread && w * 2 > availW) { w = availW / 2; h = w / pageAspect; }
  w = Math.floor(w); h = Math.floor(h);
  const mount = el("div");
  holder.append(mount);
  holder.style.width = `${spread ? w * 2 : w}px`;

  book = new St.PageFlip(mount, {
    width: w, height: h, size: "fixed", showCover: true, usePortrait: !spread,
    maxShadowOpacity: 0.45, flippingTime: reduceMotion ? 1 : 750, mobileScrollSupport: false,
    startPage: Math.min(startPage || 0, pageCount - 1), autoSize: false, drawShadow: !reduceMotion,
  });
  book.loadFromHTML(pageNodes());
  book.on("flip", () => afterFlip());
  book.on("changeOrientation", () => afterFlip());
  afterFlip();
}

function afterFlip() {
  if (!book) return;
  const i = book.getCurrentPageIndex();
  const portrait = book.getOrientation() === "portrait";
  let label = `Seite ${i + 1} von ${pageCount}`;
  if (!portrait && i > 0 && i + 1 < pageCount) label = `Seiten ${i + 1}–${i + 2} von ${pageCount}`;
  $("#counter").textContent = label;
  $("#prev").disabled = i <= 0;
  $("#next").disabled = i >= pageCount - (portrait ? 1 : 2);
  if (pdfDoc) renderAround(i);
}

function setControls(on) {
  document.querySelector(".reader-controls").hidden = !on;
}

// ------------------------------------------------------------------ PDF leaflets
let pdfjs = null;
async function openPdf(l) {
  if (!pdfjs) {
    pdfjs = await import("/static/vendor/pdf.min.mjs");
    pdfjs.GlobalWorkerOptions.workerSrc = "/static/vendor/pdf.worker.min.mjs";
  }
  pdfDoc = await pdfjs.getDocument({ url: `/api/pdf/${encodeURIComponent(l.source)}/${encodeURIComponent(l.id)}`,
                                     disableAutoFetch: true, disableStream: false }).promise;
  pageCount = pdfDoc.numPages;
  const first = await pdfDoc.getPage(1);
  const vp = first.getViewport({ scale: 1 });
  pageAspect = vp.width / vp.height;
}

async function renderPage(i) {
  if (!pdfDoc || rendered.has(i) || i < 0 || i >= pageCount) return;
  rendered.add(i);
  const canvas = document.querySelectorAll("#book .page canvas")[i];
  if (!canvas) { rendered.delete(i); return; }
  const page = await pdfDoc.getPage(i + 1);
  const target = canvas.parentElement.getBoundingClientRect().width || 600;
  const base = page.getViewport({ scale: 1 });
  const scale = Math.min(3, (target * (window.devicePixelRatio || 1) * 1.2) / base.width);
  const vp = page.getViewport({ scale });
  canvas.width = Math.round(vp.width);
  canvas.height = Math.round(vp.height);
  await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
}

function renderAround(i) {
  // the visible spread first, then the pages one flip away
  [i, i + 1, i - 1, i + 2, i + 3, i - 2].forEach((n) => renderPage(n));
}

// ------------------------------------------------------------------ products printed in a leaflet
async function setupProducts(l) {
  const button = $("#reader-products");
  const panel = $("#products");
  panel.hidden = true;
  button.hidden = !l.offers;
  button.setAttribute("aria-expanded", "false");
  button.textContent = `Produkte (${l.offers})`;
  button.onclick = async () => {
    const open = panel.hidden;
    panel.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    if (open && !panel.dataset.loaded) {
      const data = await getJSON(`/api/leaflets/${encodeURIComponent(l.source)}/${encodeURIComponent(l.id)}/offers`);
      $("#product-list").replaceChildren(...data.offers.map((o) =>
        el("li", {}, el("span", {}, [o.brand, o.title].filter(Boolean).join(" ")),
           el("strong", {}, o.price != null ? `€ ${euro(o.price)}` : ""))));
      panel.dataset.loaded = "1";
    }
    if (book) buildBook(book.getCurrentPageIndex());
  };
  delete panel.dataset.loaded;
}

// ------------------------------------------------------------------ offers
let searchTimer = null;
$("#q").addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadOffers, 250); });
$("#search").addEventListener("submit", (e) => { e.preventDefault(); loadOffers(); });

async function loadOffers() {
  const q = $("#q").value.trim();
  const params = new URLSearchParams({ limit: "200" });
  if (q) params.set("q", q);
  if (state.chain) params.set("chain", state.chain);
  let data;
  try { data = await getJSON(`/api/offers?${params}`); } catch (e) {
    showEmpty("Die Aktionen konnten nicht geladen werden. Läuft der Server?");
    return;
  }
  state.offers = data.offers;
  if (!q && !state.chain) renderChips();
  const list = $("#offer-list");
  list.replaceChildren(...data.offers.map(offerRow));
  showEmpty(data.offers.length ? "" : q
    ? `Keine aktuelle Aktion für „${q}“. Eine andere Schreibweise oder eine andere Kette probieren.`
    : "Noch keine Aktionen gesammelt. Starte die Sammlung mit „feschtgsport collect“.");
}

function offerRow(o) {
  const valid = o.valid_to ? `bis ${shortDate(o.valid_to)}` : (o.valid_from ? `ab ${shortDate(o.valid_from)}` : "");
  const unit = o.unit_price && o.unit ? `${euro(o.unit_price)} €/${o.unit}` : "";
  const thumb = o.image ? el("img", { src: o.image, alt: "", loading: "lazy" }) : el("span", { class: "thumb" });
  if (o.image) thumb.addEventListener("error", () => thumb.replaceWith(el("span", { class: "thumb" })), { once: true });
  return el("li", { class: "offer" },
    thumb,
    el("div", {},
      el("h3", {}, [o.brand, o.title].filter(Boolean).join(" ")),
      el("p", {}, [o.chainName, valid, o.size_text, o.conditions].filter(Boolean).join(", "))),
    el("div", { class: "money" },
      el("strong", {}, o.price != null ? `€ ${euro(o.price)}` : ""),
      o.regular_price ? el("s", {}, `€ ${euro(o.regular_price)}`) : null,
      unit ? el("span", {}, unit) : null));
}

loadLeaflets();
