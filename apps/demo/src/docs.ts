for (const code of document.querySelectorAll("pre code")) {
  const source = code.textContent ?? "";
  const tokens = /(?<comment>\/\/.*)|(?<string>"(?:\\.|[^"\\])*")|(?<keyword>\b(?:import|from|const|let|await|async|function|return|export|default|new|for|of|if|throw|npm|install)\b|<\/?[\w-]+)|(?<number>\b\d+(?:\.\d+)?\b)|(?<call>\b\w+(?=\())/g;
  let offset = 0;
  code.replaceChildren();
  for (const match of source.matchAll(tokens)) {
    const span = document.createElement("span");
    span.className = Object.keys(match.groups!).find(key => match.groups![key] !== undefined)!;
    span.textContent = match[0];
    code.append(source.slice(offset, match.index), span);
    offset = match.index + match[0].length;
  }
  code.append(source.slice(offset));

  const button = document.createElement("button");
  button.className = "btn";
  button.textContent = "Copy";
  button.setAttribute("aria-live", "polite");
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(source);
      button.textContent = "Copied";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(range);
      button.textContent = "Selected";
    }
    setTimeout(() => (button.textContent = "Copy"), 2000);
  };
  code.before(button);
}
