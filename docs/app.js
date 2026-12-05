"use strict";
// Explainer page: asks the Worker a question and draws every step of the RAG pipeline.
// Plain JavaScript, no framework, no build step.

const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);
// The live Worker URL comes from persona.json, via <meta name="rag-api"> (see ingest/persona.py).
const API = LOCAL ? "http://127.0.0.1:8787" : document.querySelector('meta[name="rag-api"]').content;

const PALETTE = ["#2f5bea", "#e59a1d", "#1a9e77", "#c2408d", "#7a5af5", "#d1495b", "#3a8fb7", "#8a8f2a"];
const MAP = { width: 600, height: 380, pad: 28 };
const OFFLINE = "The demo backend is not reachable right now. Please try again in a few minutes.";

const $ = (id) => document.getElementById(id);
const svgNS = "http://www.w3.org/2000/svg";

let corpus = null; // { chunks: [{ id, source, heading, text, xy }] }
let groupColor = new Map();

init();

async function init() {
  $("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    ask($("question").value);
  });
  for (const button of $("examples").querySelectorAll("button")) {
    button.addEventListener("click", () => {
      $("question").value = button.textContent;
      ask(button.textContent);
    });
  }
  markPending(true);
  renderVector(null);

  try {
    const response = await fetch(`${API}/api/index`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    corpus = await response.json();
    groupColor = new Map(groups(corpus.chunks).map((g, i) => [g, PALETTE[i % PALETTE.length]]));
    $("chunk-count").textContent = corpus.chunks.length;
    $("dims").textContent = corpus.dimensions;
    renderLegend();
    renderMap(null);
  } catch (error) {
    setStatus(OFFLINE, true);
    console.error(error);
  }
}

async function ask(rawQuestion) {
  const question = rawQuestion.trim();
  if (!question) return;
  if (!corpus) {
    setStatus(OFFLINE, true);
    return;
  }
  setBusy(true);
  setStatus("Embedding the question, searching, and generating…");
  try {
    const response = await fetch(`${API}/api/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }).catch(() => null); // network failure, blocked request, offline…
    if (!response) throw new Error(OFFLINE);
    const trace = await response.json().catch(() => null); // e.g. an HTML error page
    if (!response.ok || !trace) throw new Error(friendlyError(response.status, trace));
    renderTrace(trace);
    setStatus("");
  } catch (error) {
    setStatus(error.message, true);
    console.error(error);
  } finally {
    setBusy(false);
  }
}


/** Turn an HTTP failure into a sentence a visitor can act on. */
function friendlyError(status, body) {
  if (status === 429) return "That's a lot of questions! Wait a minute and ask again.";
  if (status === 400 && body?.error) return body.error; // too long / empty: the Worker explains
  return "The AI didn't answer this time (the free daily quota may be used up). Please try again later.";
}

function renderTrace(trace) {
  const byId = new Map(corpus.chunks.map((c) => [c.id, c]));
  const hits = trace.retrieval.hits.map((h) => ({ ...h, chunk: byId.get(h.id) }));

  // Answer, with clickable citations
  $("answer-card").hidden = false;
  renderAnswer(trace.generation.answer, hits);
  const tokens = trace.generation.usage?.total_tokens;
  $("answer-meta").textContent = `${trace.generation.model}${tokens ? ` · ${tokens} tokens` : ""} · ${trace.generation.ms} ms`;

  // 1. Embed
  renderVector(trace.embedding.preview);
  $("dims").textContent = trace.embedding.dimensions;
  $("embed-meta").textContent = `${trace.embedding.model} · ${trace.embedding.dimensions} dimensions · ${trace.embedding.ms} ms`;

  // 2. Retrieve
  renderMap({ xy: trace.embedding.xy, hits });
  renderHits(hits);
  $("retrieve-meta").textContent = `compared against ${trace.retrieval.totalChunks} passages · ${trace.retrieval.ms} ms`;

  // 3. Augment
  $("prompt-system").textContent = trace.prompt.system;
  $("prompt-user").textContent = trace.prompt.user;

  // 4. Generate
  $("generate-meta").textContent = $("answer-meta").textContent;

  markPending(false);
  $("answer-card").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderAnswer(text, hits) {
  const answer = $("answer");
  answer.replaceChildren();
  // The model sometimes answers in Markdown: keep bullets and **bold**, nothing else.
  const tidy = text.replace(/^\s*[*-]\s+/gm, "• ").replace(/\n{3,}/g, "\n\n");
  for (const part of tidy.split(/(\[\d+\]|\*\*[^*]+\*\*)/g)) {
    if (/^\*\*[^*]+\*\*$/.test(part)) {
      answer.append(el("strong", {}, part.slice(2, -2)));
      continue;
    }
    const match = part.match(/^\[(\d+)\]$/);
    const hit = match && hits[Number(match[1]) - 1];
    if (!hit) {
      answer.append(part);
      continue;
    }
    const cite = el("button", { className: "cite", type: "button", title: hit.chunk?.heading ?? "" }, part);
    cite.addEventListener("mouseenter", () => flash(hit.id, true));
    cite.addEventListener("mouseleave", () => flash(hit.id, false));
    cite.addEventListener("click", () => document.querySelector(`.hit[data-id="${hit.id}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" }));
    answer.append(cite);
  }
}

function renderVector(values) {
  const box = $("vector");
  box.replaceChildren();
  box.classList.toggle("empty", !values);
  if (!values) {
    box.textContent = "Ask a question to see its embedding.";
    return;
  }
  const max = Math.max(...values.map(Math.abs)) || 1;
  for (const v of values) {
    const h = (Math.abs(v) / max) * 50; // % of the bar height, from the middle line
    const bar = el("div", { className: "bar", title: String(v) });
    const fill = el("i");
    fill.style.height = `${h}%`;
    fill.style[v >= 0 ? "bottom" : "top"] = "50%";
    bar.append(fill, el("span", {}, v.toFixed(3)));
    box.append(bar);
  }
}

function renderMap(query) {
  const svg = $("map");
  svg.replaceChildren();
  svg.classList.toggle("has-query", Boolean(query));

  const points = corpus.chunks.map((c) => c.xy).concat(query ? [query.xy] : []);
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const scale = (value, min, max, size) => (max === min ? size / 2 : MAP.pad + ((value - min) / (max - min)) * (size - 2 * MAP.pad));
  const sx = (x) => scale(x, Math.min(...xs), Math.max(...xs), MAP.width);
  const sy = (y) => MAP.height - scale(y, Math.min(...ys), Math.max(...ys), MAP.height);

  const hitRank = new Map((query?.hits ?? []).map((h, i) => [h.id, i + 1]));

  if (query) {
    for (const hit of query.hits) {
      if (!hit.chunk) continue;
      svg.append(svgEl("line", { class: "link", x1: sx(query.xy[0]), y1: sy(query.xy[1]), x2: sx(hit.chunk.xy[0]), y2: sy(hit.chunk.xy[1]) }));
    }
  }

  for (const chunk of corpus.chunks) {
    const rank = hitRank.get(chunk.id);
    const dot = svgEl("circle", {
      class: `dot${rank ? " hit" : ""}`, cx: sx(chunk.xy[0]), cy: sy(chunk.xy[1]), r: rank ? 9 : 6,
      fill: groupColor.get(group(chunk)), "data-id": chunk.id,
    });
    dot.addEventListener("mouseenter", (e) => showTooltip(e, chunk));
    dot.addEventListener("mouseleave", hideTooltip);
    svg.append(dot);
    if (rank) svg.append(svgEl("text", { class: "label", x: sx(chunk.xy[0]) + 11, y: sy(chunk.xy[1]) + 4 }, `[${rank}]`));
  }

  if (query) {
    const [qx, qy] = [sx(query.xy[0]), sy(query.xy[1])];
    svg.append(svgEl("path", { class: "query", d: star(qx, qy, 11, 5) }));
    svg.append(svgEl("text", { class: "label", x: qx + 13, y: qy - 8 }, "your question"));
  }
}

function renderHits(hits) {
  const list = $("hits");
  list.replaceChildren();
  hits.forEach((hit, i) => {
    if (!hit.chunk) return;
    const pct = Math.max(0, Math.min(100, hit.score * 100));
    const fill = el("div", { className: "fill" });
    fill.style.width = `${pct}%`;
    const item = el("li", { className: "hit" },
      el("span", { className: "rank" }, `[${i + 1}]`),
      el("div", {},
        el("div", { className: "where" }, `${hit.chunk.source} › ${hit.chunk.heading || "(intro)"}`),
        el("p", { className: "text" }, hit.chunk.text),
        el("div", { className: "score" }, el("span", {}, "cosine"), el("div", { className: "track" }, fill), el("span", {}, hit.score.toFixed(3))),
      ),
    );
    item.dataset.id = hit.id;
    item.addEventListener("mouseenter", () => flash(hit.id, true));
    item.addEventListener("mouseleave", () => flash(hit.id, false));
    list.append(item);
  });
}

function renderLegend() {
  $("legend").replaceChildren(...[...groupColor].map(([name, color]) => {
    const span = el("span", {}, name);
    span.style.setProperty("--c", color);
    return span;
  }));
}

function flash(id, on) {
  document.querySelector(`#map .dot[data-id="${id}"]`)?.classList.toggle("flash", on);
  document.querySelector(`.hit[data-id="${id}"]`)?.classList.toggle("flash", on);
}

function showTooltip(event, chunk) {
  const tip = $("tooltip");
  tip.replaceChildren(el("b", {}, `${chunk.source} › ${chunk.heading || "(intro)"}`), chunk.text.slice(0, 220) + (chunk.text.length > 220 ? "…" : ""));
  const box = $("map").getBoundingClientRect();
  const x = event.clientX - box.left;
  tip.style.left = `${Math.min(x + 12, box.width - 310)}px`;
  tip.style.top = `${event.clientY - box.top + 12}px`;
  tip.hidden = false;
}

function hideTooltip() {
  $("tooltip").hidden = true;
}

// Group passages by their top-level heading ("Experience", "Projects", …) for the map colours.
function group(chunk) {
  return chunk.heading.split(" > ")[0] || chunk.source.replace(/\.md$/, "");
}

function groups(chunks) {
  return [...new Set(chunks.map(group))];
}

function star(cx, cy, outer, points) {
  const inner = outer * 0.45;
  let d = "";
  for (let i = 0; i < points * 2; i++) {
    const r = i % 2 ? inner : outer;
    const a = (Math.PI / points) * i - Math.PI / 2;
    d += `${i ? "L" : "M"}${cx + r * Math.cos(a)},${cy + r * Math.sin(a)}`;
  }
  return `${d}Z`;
}

function markPending(pending) {
  for (const id of ["step-embed", "step-augment", "step-generate"]) $(id).classList.toggle("pending", pending);
}

function setBusy(busy) {
  $("ask-button").disabled = busy;
  $("ask-button").textContent = busy ? "Thinking…" : "Ask";
}

function setStatus(message, isError = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", isError);
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function svgEl(tag, attrs, text) {
  const node = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text) node.textContent = text;
  return node;
}
