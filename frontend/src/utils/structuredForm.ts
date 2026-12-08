export const CANONICAL_QTYPES = ["单选", "多选", "填空", "简答", "判断"] as const;

export type FormQuestion = {
  key: string;
  qtype: string;
  stem: string;
  options: string[];
  blocks: unknown[];
  extras: Record<string, unknown>;
};

export type FormSection = {
  key: string;
  title: string;
  questions: FormQuestion[];
};

export type FormPaper = {
  title: string;
  sections: FormSection[];
};

let seq = 0;
function nid(prefix: string): string {
  seq += 1;
  return `${prefix}-${seq}`;
}

export function qtypeHasOptions(qtype: string): boolean {
  const t = (qtype || "").trim();
  if (t.startsWith("单选") || t.startsWith("多选")) return true;
  return t.includes("选择");
}

export function qtypeSelectValues(current: string): string[] {
  const base: string[] = [...CANONICAL_QTYPES];
  const t = (current || "").trim();
  if (t && !base.includes(t as (typeof CANONICAL_QTYPES)[number])) base.push(t);
  return base;
}

export function newBlankQuestion(): FormQuestion {
  return {
    key: nid("q"),
    qtype: "填空",
    stem: "",
    options: [],
    blocks: [],
    extras: {},
  };
}

export function paperFromParsed(raw: unknown): FormPaper {
  const o = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : {};
  const sectionsIn = Array.isArray(o.sections) ? o.sections : [];
  const sections: FormSection[] = sectionsIn.map((s) => {
    const sec = s && typeof s === "object" ? (s as Record<string, unknown>) : {};
    const qs = Array.isArray(sec.questions) ? sec.questions : [];
    return {
      key: nid("s"),
      title: String(sec.title ?? ""),
      questions: qs.map((q) => {
        const qq = q && typeof q === "object" ? (q as Record<string, unknown>) : {};
        const extras: Record<string, unknown> = {};
        for (const k of ["answer", "explanation", "difficulty", "textbook_version", "chapter_path"]) {
          if (k in qq) extras[k] = qq[k];
        }
        return {
          key: nid("q"),
          qtype: String(qq.qtype ?? ""),
          stem: String(qq.stem ?? ""),
          options: Array.isArray(qq.options) ? qq.options.map((x) => String(x)) : [],
          blocks: Array.isArray(qq.blocks) ? [...qq.blocks] : [],
          extras,
        };
      }),
    };
  });
  if (sections.length === 0) {
    sections.push({ key: nid("s"), title: "", questions: [newBlankQuestion()] });
  }
  return { title: String(o.title ?? ""), sections };
}

export function paperToParsed(draft: FormPaper): Record<string, unknown> {
  let order = 0;
  return {
    title: draft.title,
    sections: draft.sections.map((s) => ({
      title: s.title,
      questions: s.questions.map((q) => {
        order += 1;
        const options = qtypeHasOptions(q.qtype) ? q.options.map((x) => String(x)) : [];
        return {
          order_index: order,
          qtype: q.qtype,
          stem: q.stem,
          options,
          blocks: Array.isArray(q.blocks) ? q.blocks : [],
          ...q.extras,
        };
      }),
    })),
  };
}

export function canDeleteQuestion(draft: FormPaper): boolean {
  const n = draft.sections.reduce((acc, s) => acc + s.questions.length, 0);
  return n > 1;
}

export function optionsAfterQtypeChange(prev: string, next: string, current: string[]): string[] {
  if (qtypeHasOptions(next)) {
    if (qtypeHasOptions(prev) && current.length) return current;
    return current.length ? current : ["", ""];
  }
  return current;
}