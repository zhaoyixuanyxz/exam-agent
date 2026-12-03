/** 题干展示：把 \\(...\\) / \\[...\\] 归一成 $ / $$，再切成 text|inline|display 段。 */

export type MathStemSegment =
  | { kind: "text"; value: string }
  | { kind: "inline"; value: string }
  | { kind: "display"; value: string };

export function normalizeStemMathDelimiters(text: string): string {
  return (text || "")
    .replace(/\\\((.+?)\\\)/gs, (_m, inner: string) => `$${inner}$`)
    .replace(/\\\[(.+?)\\\]/gs, (_m, inner: string) => `$$${inner}$$`);
}

export function segmentStemMath(raw: string): MathStemSegment[] {
  const line = normalizeStemMathDelimiters(raw);
  const out: MathStemSegment[] = [];
  let i = 0;
  const n = line.length;
  while (i < n) {
    if (line.startsWith("$$", i)) {
      const j = line.indexOf("$$", i + 2);
      if (j < 0) {
        out.push({ kind: "text", value: line.slice(i) });
        break;
      }
      out.push({ kind: "display", value: line.slice(i + 2, j) });
      i = j + 2;
      continue;
    }
    if (line[i] === "$") {
      const j = line.indexOf("$", i + 1);
      if (j < 0) {
        out.push({ kind: "text", value: line.slice(i) });
        break;
      }
      out.push({ kind: "inline", value: line.slice(i + 1, j) });
      i = j + 1;
      continue;
    }
    const j = line.indexOf("$", i);
    if (j < 0) {
      out.push({ kind: "text", value: line.slice(i) });
      break;
    }
    if (j > i) out.push({ kind: "text", value: line.slice(i, j) });
    i = j;
  }
  return out.filter((s) => s.value.length > 0);
}
