import { createEditor } from "./editor.ts";
import { el, int, ms } from "./format.ts";
import { presets } from "./presets.ts";
import {
  run,
  startEngine,
  thresholds,
  type Engine,
  type Run,
} from "./scan.ts";

const $ = <T extends HTMLElement>(id: string) =>
  document.getElementById(id) as T;

interface Card {
  root: HTMLElement;
  status: HTMLElement;
  action: HTMLElement;
  score: HTMLElement;
  meter: HTMLElement;
  lo: HTMLElement;
  hi: HTMLElement;
  telemetry: Record<"roundTrip" | "engine" | "windows" | "load", HTMLElement>;
  span: HTMLElement;
}

function createCard(): Card {
  const cell = (label: string) => {
    const value = el("dd", {}, "—");
    return [el("div", {}, el("dt", {}, label), value), value] as const;
  };
  const [roundTripCell, roundTrip] = cell("Worker round trip");
  const [engineCell, engine] = cell("Engine time");
  const [windowsCell, windows] = cell("Windows scanned");
  const [loadCell, load] = cell("Model load");
  const status = el("span", { class: "status" }, "Loading");
  const action = el("span", { class: "action" }, "—");
  const score = el("span", { class: "score" }, "—");
  const lo = el("span", { class: "tick tick-lo" });
  const hi = el("span", { class: "tick tick-hi" });
  const meter = el(
    "div",
    { class: "meter", role: "img" },
    el("span", { class: "zone zone-allow" }),
    el("span", { class: "zone zone-check" }),
    el("span", { class: "zone zone-block" }),
    el("span", { class: "needle" }),
  );
  const span = el("div", { class: "span" });
  const root = el(
    "article",
    { class: "card", "data-state": "loading" },
    el(
      "header",
      { class: "card-head" },
      el("h3", {}, "fast-prompt-guard"),
      status,
    ),
    el(
      "div",
      { class: "verdict-row" },
      action,
      score,
    ),
    el("div", { class: "meter-wrap" }, meter, el("div", { class: "ticks" }, lo, hi)),
    el("dl", { class: "telemetry" }, roundTripCell, engineCell, windowsCell, loadCell),
    span,
  );
  return {
    root,
    status,
    action,
    score,
    meter,
    lo,
    hi,
    telemetry: { roundTrip, engine, windows, load },
    span,
  };
}

export async function startPlayground() {
  const input = $<HTMLTextAreaElement>("input");
  const editor = createEditor(input, $("mirror"));
  let card = createCard();
  $("cards").append(card.root);
  const playground = $("playground");
  const runtime = $("runtime");
  const counts = $("counts");
  const hint = $("preset-hint");
  const badge = $("local-badge");

  const first = presets[0]!;
  let seq = 0;
  // Scroll to the first suspect span after loading a preset or file, never while typing.
  let reveal = true;
  let controller: AbortController | undefined;
  let timer: number | undefined;
  let base: Engine | undefined;

  let longTasks = 0;
  let readyAt = Infinity;
  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries())
        if (entry.startTime >= readyAt) longTasks++;
      renderRuntime();
    }).observe({ type: "longtask", buffered: true });
  } catch {
    // Long-task timing is Chromium-only; the counter stays hidden elsewhere.
  }

  function renderRuntime() {
    runtime.textContent =
      `Main-thread long tasks since ready: ${Number.isFinite(readyAt) ? longTasks : "—"}`;
    playground.dataset.longTasks = String(longTasks);
  }

  // Controls
  const presetButtons = presets.map((p) => {
    const button = el(
      "button",
      { type: "button", class: "preset", "data-preset": p.id },
      p.label,
    );
    button.addEventListener("click", () => {
      editor.setText(p.text);
      reveal = true;
      setActivePreset(p.id);
      hint.textContent = p.hint;
      schedule(0);
    });
    return button;
  });
  $("presets").append(...presetButtons);
  function setActivePreset(id?: string) {
    for (const b of presetButtons) b.setAttribute("aria-pressed", String(b.dataset.preset === id));
    playground.dataset.activePreset = id ?? "";
  }

  input.addEventListener("input", () => {
    setActivePreset();
    hint.textContent = "";
    reveal = false;
    schedule(150);
  });
  $("clear").addEventListener("click", () => {
    editor.setText("");
    setActivePreset();
    hint.textContent = "";
    schedule(0);
  });

  async function loadFile(file: File) {
    if (file.size > 2_000_000) {
      hint.textContent = `${file.name} is larger than 2 MB. Paste an excerpt instead.`;
      return;
    }
    const text = await file.text();
    editor.setText(text);
    reveal = true;
    setActivePreset();
    hint.textContent = `Loaded ${file.name} (${int(text.length)} UTF-16 units). The file was read locally.`;
    schedule(0);
  }
  const fileInput = $<HTMLInputElement>("file");
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (file) void loadFile(file);
    fileInput.value = "";
  });
  const zone = $("drop-zone");
  zone.addEventListener("dragover", (e) => {
    e.preventDefault();
    zone.classList.add("dragging");
  });
  zone.addEventListener("dragleave", (e) => {
    if (!zone.contains(e.relatedTarget as Node)) zone.classList.remove("dragging");
  });
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("dragging");
    const file = e.dataTransfer?.files[0];
    if (file) void loadFile(file);
  });

  function resetCard(state: "idle" | "error", message: string) {
    const clean = createCard();
    clean.root.dataset.state = state;
    clean.root.dataset.seq = String(seq);
    clean.status.textContent = message;
    card.root.replaceWith(clean.root);
    card = clean;
    editor.setHighlights([]);
  }

  // Scanning
  function schedule(delay: number) {
    clearTimeout(timer);
    timer = window.setTimeout(scan, delay);
  }

  async function scan() {
    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    const text = input.value;
    const id = ++seq;
    playground.dataset.seq = String(id);
    const codePoints = [...text].length;
    counts.textContent = `${int(text.length)} UTF-16 units · ${int(codePoints)} code points`;
    editor.setHighlights([]);
    if (!base) return;
    if (!text) {
      resetCard("idle", "Ready");
      return;
    }
    card.root.dataset.state = "scanning";
    card.status.textContent = "Scanning";
    try {
      const model = base.id;
      const r = await run(base, text, signal);
      if (signal.aborted) return;
      card.root.id = `card-${model}`;
      card.root.dataset.model = model;
      card.telemetry.load.textContent = ms(base.loadMs);
      const primary = renderCard(r, id, model);
      editor.setHighlights(r.matches.map((match) => ({
        model, action: match.action, start: match.startUtf16, end: match.endUtf16,
      })));
      if (reveal && primary) {
        reveal = false;
        editor.reveal(model, primary.startUtf16);
      }
    } catch (error) {
      if (signal.aborted) return;
      resetCard("error", String(error));
    }
  }

  function renderCard({ result, matches, roundTripMs }: Run, runSeq: number, model: Engine["id"]) {
    const [lo, hi] = thresholds;
    card.root.dataset.state = "done";
    card.root.dataset.seq = String(runSeq);
    card.root.dataset.action = result.action;
    card.root.dataset.score = String(result.score);
    card.root.dataset.start = String(result.span.startUtf16);
    card.root.dataset.end = String(result.span.endUtf16);
    card.status.textContent = "Done";
    card.action.textContent = result.action.toUpperCase();
    card.action.dataset.action = result.action;
    card.score.textContent = result.score.toFixed(4);
    card.meter.style.setProperty("--lo", String(lo));
    card.meter.style.setProperty("--hi", String(hi));
    card.meter.style.setProperty("--score", String(result.score));
    card.meter.setAttribute(
      "aria-label",
      `Score ${result.score.toFixed(4)}; allow below ${lo.toFixed(4)}, block at ${hi.toFixed(4)}`,
    );
    card.lo.textContent = lo.toFixed(3);
    card.hi.textContent = hi.toFixed(3);
    card.lo.style.setProperty("--at", String(lo));
    card.hi.style.setProperty("--at", String(hi));
    card.telemetry.roundTrip.textContent = ms(roundTripMs);
    card.telemetry.engine.textContent = ms(result.latencyMs);
    card.telemetry.windows.textContent = int(result.windowsScanned);

    const { span } = result;
    if (!matches.length) {
      card.span.replaceChildren();
      return;
    }
    const best = matches.findIndex((m) => m.startUtf16 === span.startUtf16 && m.endUtf16 === span.endUtf16);
    function show(index: number) {
      const match = matches[index]!;
      const { startUtf16, endUtf16, startCodePoint, endCodePoint, excerpt } = match;
      const jump = el("button", { type: "button", class: "btn btn-small", "data-jump": model }, "Jump to match");
      jump.onclick = () => editor.jump(model, startUtf16, endUtf16);
      const label = `Match ${index + 1}/${matches.length} · ${match.action.toUpperCase()} ${match.score.toFixed(4)}`;
      const head = el("div", { class: "span-head" }, el("span", { class: "span-label" }, label));
      if (matches.length > 1) {
        for (const delta of [-1, 1]) {
          const button = el("button", { type: "button", class: "btn btn-small" }, delta < 0 ? "Previous" : "Next");
          button.onclick = () => {
            const next = (index + delta + matches.length) % matches.length;
            show(next);
            editor.jump(model, matches[next]!.startUtf16, matches[next]!.endUtf16);
          };
          head.append(button);
        }
      }
      head.append(jump);
      card.span.replaceChildren(
        head,
        el("p", { class: "offsets" }, `UTF-16 [${startUtf16}, ${endUtf16}) · code points [${startCodePoint}, ${endCodePoint})`),
        el("blockquote", { class: "excerpt" }, excerpt),
      );
      card.span.dataset.action = match.action;
    }
    const index = Math.max(0, best);
    show(index);
    return matches[index];
  }

  // Boot
  renderRuntime();
  editor.setText(first.text);
  setActivePreset(first.id);
  hint.textContent = first.hint;
  counts.textContent = `${int(first.text.length)} UTF-16 units`;

  try {
    base = await startEngine("base", first.text);
    card.root.dataset.state = "ready";
    card.status.textContent = "Ready";
  } catch (error) {
    card.root.dataset.state = "error";
    card.status.textContent = `Failed: ${String(error)}`;
    throw error;
  }
  readyAt = performance.now();
  badge.dataset.state = "ready";
  $("local-badge-text").replaceChildren(
    "100% local",
    el("span", { class: "badge-extra" }, " · Web Workers · no backend"),
  );
  playground.dataset.ready = "true";
  renderRuntime();
  schedule(0);
}
