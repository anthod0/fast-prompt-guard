export function advance(text: string, start: number, points: number) {
  let i = start;
  while (i < text.length && points-- > 0)
    i += text.codePointAt(i)! > 0xffff ? 2 : 1;
  return i;
}
export function length(text: string) {
  let n = 0;
  for (const _ of text) n++;
  return n;
}
