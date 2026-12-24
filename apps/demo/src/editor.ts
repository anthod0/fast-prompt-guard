// Textarea with a mirrored layer behind it that paints suspect spans at exact UTF-16 offsets.
import type { ModelId } from "./data.ts";

export interface Highlight {
  model: ModelId;
  action: "check" | "block";
  start: number;
  end: number;
}

export function createEditor(input: HTMLTextAreaElement, mirror: HTMLElement) {
  let highlights: Highlight[] = [];

  function paint() {
    const text = input.value;
    const points = new Set([0, text.length]);
    for (const h of highlights) points.add(h.start).add(h.end);
    const cuts = [...points].sort((a, b) => a - b);
    const fragment = document.createDocumentFragment();
    const ordered = [...highlights].sort((a, b) => a.start - b.start);
    let next = 0;
    let covering: Highlight[] = [];
    for (let i = 0; i + 1 < cuts.length; i++) {
      const a = cuts[i]!,
        b = cuts[i + 1]!;
      const piece = text.slice(a, b);
      covering = covering.filter((h) => h.end > a);
      while (ordered[next]?.start === a) covering.push(ordered[next++]!);
      if (!covering.length) {
        fragment.append(piece);
        continue;
      }
      const mark = document.createElement("mark");
      for (const h of covering) {
        if (mark.dataset[h.model] !== "block") mark.dataset[h.model] = h.action;
        if (h.start === a) mark.dataset[`${h.model}Anchor`] = String(a);
      }
      mark.textContent = piece;
      fragment.append(mark);
    }
    // Keeps a trailing newline the same height as in the textarea.
    fragment.append(" ");
    mirror.replaceChildren(fragment);
    sync();
  }

  function sync() {
    mirror.scrollTop = input.scrollTop;
    mirror.scrollLeft = input.scrollLeft;
  }

  input.addEventListener("scroll", sync);
  input.addEventListener("input", () => {
    highlights = [];
    paint();
  });
  new ResizeObserver(sync).observe(input);

  function reveal(model: ModelId, start: number) {
    const anchor = mirror.querySelector<HTMLElement>(`[data-${model}-anchor="${start}"]`);
    if (!anchor) return;
    input.scrollTop = Math.max(0, anchor.offsetTop - input.clientHeight / 3);
    sync();
    anchor.classList.remove("flash");
    void anchor.offsetWidth;
    anchor.classList.add("flash");
  }

  return {
    setHighlights(next: Highlight[]) {
      highlights = next.filter((h) => h.end > h.start);
      paint();
    },
    setText(text: string) {
      input.value = text;
      input.scrollTop = 0;
      highlights = [];
      paint();
    },
    reveal,
    jump(model: ModelId, start: number, end: number) {
      input.focus({ preventScroll: true });
      input.setSelectionRange(start, end);
      reveal(model, start);
      input.closest(".editor")?.scrollIntoView({ block: "nearest" });
    },
  };
}
