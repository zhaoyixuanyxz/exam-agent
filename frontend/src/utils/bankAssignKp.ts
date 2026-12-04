export type CanonicalOpt = { id: string; name: string; standard_key: string };

export const catalogEmptyMessage =
  "还没有考点可选用，请先在工作台对任意一套卷做考点分析。";

export const noMatchMessage = "没有叫这个名字的考点";

export function filterCanonicalByQuery(rows: CanonicalOpt[], q: string): CanonicalOpt[] {
  const n = q.trim().toLowerCase();
  if (!n) return rows;
  return rows.filter((r) => {
    const name = (r.name || "").toLowerCase();
    const key = (r.standard_key || "").toLowerCase();
    return name.includes(n) || key.includes(n);
  });
}