export type CanonicalOpt = { id: string; name: string; standard_key: string };

export const catalogEmptyMessage =
  "还没有现成考点可搜，可点生成或自己写一个名字。";

export const noMatchMessage = "没有叫这个名字的考点";

export const fillBlankMessage = "请写下考点名字";

export const generateEmptyMessage = "没能识别考点，请自填或再试";

export function filterCanonicalByQuery(rows: CanonicalOpt[], q: string): CanonicalOpt[] {
  const n = q.trim().toLowerCase();
  if (!n) return rows;
  return rows.filter((r) => {
    const name = (r.name || "").toLowerCase();
    const key = (r.standard_key || "").toLowerCase();
    return name.includes(n) || key.includes(n);
  });
}