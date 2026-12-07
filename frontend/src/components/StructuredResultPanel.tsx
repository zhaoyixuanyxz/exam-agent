import { useCallback, useEffect, useState } from "react";
import {
  canDeleteQuestion,
  newBlankQuestion,
  optionsAfterQtypeChange,
  paperFromParsed,
  paperToParsed,
  qtypeHasOptions,
  qtypeSelectValues,
  type FormPaper,
} from "../utils/structuredForm";
import { messageFromHttpBody } from "../api/client";

const API = "";

const fieldClass =
  "rounded-xl border border-slate-200 bg-white px-2 py-1.5 text-sm";

type Summary = {
  title: string;
  section_count: number;
  question_count: number;
  qtype_counts: Record<string, number>;
} | null;

type StructuredPayload = {
  paper_id: string;
  display_name: string | null;
  structured_confirm_status: string;
  anthology_split_status?: string;
  structured_version: number;
  parsed_json: Record<string, unknown> | null;
  summary: Summary;
  anomalies: string[];
  question_knowledge?: { order_index: number; names: string[] }[];
  alignment_json: Record<string, unknown> | null;
};

type Props = {
  conversationId: string;
  paperId: string | null;
  refreshKey: number;
  onAfterSave: () => void;
  onRestructure: () => void;
  busy: boolean;
};

export function StructuredResultPanel({
  conversationId,
  paperId,
  refreshKey,
  onAfterSave,
  onRestructure,
  busy,
}: Props) {
  const [data, setData] = useState<StructuredPayload | null>(null);
  const [draft, setDraft] = useState<FormPaper | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [singleOkBusy, setSingleOkBusy] = useState(false);
  const [singleOkNote, setSingleOkNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!paperId) {
      setData(null);
      setDraft(null);
      return;
    }
    setLoadErr(null);
    try {
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/structured`,
      );
      if (!r.ok) {
        setLoadErr("无法加载结构化结果");
        setData(null);
        return;
      }
      const j = (await r.json()) as StructuredPayload;
      setData(j);
      setDraft(paperFromParsed(j.parsed_json ?? {}));
    } catch {
      setLoadErr("网络错误");
    }
  }, [conversationId, paperId]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const save = useCallback(async () => {
    if (!paperId || !draft) return;
    setSaving(true);
    setSaveErr(null);
    try {
      const parsed = paperToParsed(draft);
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/structured`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ parsed_json: parsed }),
        },
      );
      if (!r.ok) {
        const t = await r.text();
        setSaveErr(messageFromHttpBody(t, "保存失败"));
        return;
      }
      await load();
      onAfterSave();
    } catch {
      setSaveErr("网络错误");
    } finally {
      setSaving(false);
    }
  }, [conversationId, paperId, draft, load, onAfterSave]);

  const confirm = useCallback(async () => {
    if (!paperId) return;
    setConfirming(true);
    setSaveErr(null);
    try {
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/structured/confirm`,
        { method: "POST" },
      );
      if (!r.ok) {
        const t = await r.text();
        setSaveErr(messageFromHttpBody(t, "确认失败"));
        return;
      }
      await load();
      onAfterSave();
    } catch {
      setSaveErr("网络错误");
    } finally {
      setConfirming(false);
    }
  }, [conversationId, paperId, load, onAfterSave]);

  const runSingleOk = useCallback(async () => {
    if (!paperId) return;
    setSingleOkBusy(true);
    setSingleOkNote(null);
    setSaveErr(null);
    try {
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/anthology-split/single-ok`,
        { method: "POST" },
      );
      if (!r.ok) {
        const t = await r.text();
        setSingleOkNote(messageFromHttpBody(t, "无法切换为单套模式"));
        return;
      }
      setSingleOkNote("已按单套继续，可直接确认结构化。");
      await load();
      onAfterSave();
    } catch {
      setSingleOkNote("网络错误");
    } finally {
      setSingleOkBusy(false);
    }
  }, [conversationId, paperId, load, onAfterSave]);

  if (!paperId) {
    return null;
  }

  if (loadErr) {
    return (
      <div className="rounded-xl border border-rose-100 bg-rose-50 p-3 text-sm text-rose-900">
        {loadErr}
      </div>
    );
  }

  return (
    <div className="mt-3 rounded-2xl border border-slate-200/80 bg-white/90 p-3 shadow-sm">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="text-sm font-semibold text-slate-800">结构化结果</div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-1.5 text-sm text-violet-900 disabled:opacity-50"
            onClick={onRestructure}
          >
            重新结构化
          </button>
        </div>
      </div>

      {data?.summary && (
        <div className="mb-2 grid grid-cols-1 gap-2 rounded-xl border border-slate-100 bg-slate-50/80 p-2 text-sm sm:grid-cols-2">
          <div>
            <span className="text-slate-500">标题</span>{" "}
            <span className="font-medium text-slate-900">{data.summary.title || "（无）"}</span>
          </div>
          <div>
            <span className="text-slate-500">大题 / 小题</span>{" "}
            <span className="font-mono text-slate-900">
              {data.summary.section_count} / {data.summary.question_count}
            </span>
          </div>
          <div className="sm:col-span-2">
            <span className="text-slate-500">题型分布</span>{" "}
            <span className="text-slate-800">
              {Object.keys(data.summary.qtype_counts || {}).length
                ? Object.entries(data.summary.qtype_counts || {})
                    .map(([k, v]) => `${k}×${v}`)
                    .join("，")
                : "—"}
            </span>
          </div>
        </div>
      )}

      {data?.question_knowledge?.length ? (
        <ul className="mb-3 text-sm text-slate-800">
          {data.question_knowledge.map((row) => (
            <li key={row.order_index}>
              第 {row.order_index} 题：{row.names.join("、")}
            </li>
          ))}
        </ul>
      ) : null}

      {data?.alignment_json && (
        <p className="mb-2 text-xs text-slate-600">
          已保存年级科目：
          <span className="font-mono text-slate-800">
            {String((data.alignment_json as { grade_min?: string }).grade_min ?? "")}—
            {String((data.alignment_json as { grade_max?: string }).grade_max ?? "")}{" "}
            {(data.alignment_json as { subject?: string }).subject ?? ""}
          </span>
        </p>
      )}

      {data?.anthology_split_status === "done" && (
        <p className="mb-2 rounded-xl border border-sky-200 bg-sky-50/90 p-2 text-sm text-sky-950">
          此为合订父本，不能在这里确认。请在材料列表选择切开后的某一「套卷」，再拆题并确认。
          首套验收：确认本套结构化后，继续生成彩色考点说明 PDF。
        </p>
      )}

      {data?.anthology_split_status === "needed" && (
        <div className="mb-2 rounded-xl border border-amber-200 bg-amber-50/90 p-2 text-sm text-amber-950">
          <p className="mb-2">
            当前材料处于<strong>待分套</strong>：可先回到聊天区按页切开多卷；若实际只有一套卷，可点下方「按单套继续」，无需填写第二套页码。
          </p>
          <button
            type="button"
            disabled={singleOkBusy}
            onClick={() => void runSingleOk()}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
          >
            {singleOkBusy ? "处理中…" : "按单套继续"}
          </button>
          {singleOkNote ? <p className="mt-2 text-xs text-slate-700">{singleOkNote}</p> : null}
        </div>
      )}

      {data && data.anomalies && data.anomalies.length > 0 && (
        <ul className="mb-2 list-inside list-disc rounded-xl border border-amber-200 bg-amber-50/90 p-2 text-sm text-amber-950">
          {data.anomalies.map((a, i) => (
            <li key={i}>{a}</li>
          ))}
        </ul>
      )}

      <p className="mb-1 text-xs text-slate-500">
        状态：{" "}
        <span className="font-mono text-slate-800">{data?.structured_confirm_status ?? "—"}</span>{" "}
        · 版本 {data?.structured_version ?? 0}
        {data?.anthology_split_status && data.anthology_split_status !== "none" ? (
          <>
            {" "}
            · 合订：
            <span className="font-mono text-slate-800">{data.anthology_split_status}</span>
          </>
        ) : null}
      </p>

      {(() => {
        const anth = data?.anthology_split_status ?? "none";
        if (anth === "needed") {
          return (
            <p className="mb-2 rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 text-xs text-amber-950">
              请先确认合订本分套（或选择按单套继续），再确认结构化。
            </p>
          );
        }
        if (anth === "done") {
          return (
            <p className="mb-2 rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 text-xs text-amber-950">
              该材料为已切开的合订本原件，请对切开后的各套确认结构化。
            </p>
          );
        }
        return null;
      })()}

      {draft ? (
        <div className="mb-2 space-y-3">
          <div>
            <label className="mb-1 block text-xs text-slate-500">试卷标题</label>
            <input
              type="text"
              className={`${fieldClass} w-full`}
              value={draft.title}
              onChange={(e) =>
                setDraft((d) => (d ? { ...d, title: e.target.value } : d))
              }
            />
          </div>
          {(() => {
            let runningIndex = 0;
            return draft.sections.map((section, si) => (
              <div
                key={section.key}
                className="space-y-2 rounded-xl border border-slate-200 p-2"
              >
                <div>
                  <label className="mb-1 block text-xs text-slate-500">大题名称</label>
                  <input
                    type="text"
                    className={`${fieldClass} w-full`}
                    value={section.title}
                    onChange={(e) =>
                      setDraft((d) => {
                        if (!d) return d;
                        const sections = d.sections.map((s, i) =>
                          i === si ? { ...s, title: e.target.value } : s,
                        );
                        return { ...d, sections };
                      })
                    }
                  />
                </div>
                {section.questions.map((q, qi) => {
                  runningIndex += 1;
                  const orderLabel = runningIndex;
                  return (
                    <div
                      key={q.key}
                      className="space-y-2 rounded-lg border border-slate-100 bg-slate-50/50 p-2"
                    >
                      <div className="text-xs font-medium text-slate-700">
                        第 {orderLabel} 题
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-slate-500">题型</label>
                        <select
                          className={`${fieldClass} w-full`}
                          value={q.qtype}
                          onChange={(e) => {
                            const next = e.target.value;
                            setDraft((d) => {
                              if (!d) return d;
                              const sections = d.sections.map((s, i) =>
                                i === si
                                  ? {
                                      ...s,
                                      questions: s.questions.map((qq, j) =>
                                        j === qi
                                          ? {
                                              ...qq,
                                              qtype: next,
                                              options: optionsAfterQtypeChange(
                                                qq.qtype,
                                                next,
                                                qq.options,
                                              ),
                                            }
                                          : qq,
                                      ),
                                    }
                                  : s,
                              );
                              return { ...d, sections };
                            });
                          }}
                        >
                          {qtypeSelectValues(q.qtype).map((v) => (
                            <option key={v} value={v}>
                              {v}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-xs text-slate-500">题干</label>
                        <textarea
                          className={`${fieldClass} min-h-[72px] w-full`}
                          value={q.stem}
                          onChange={(e) =>
                            setDraft((d) => {
                              if (!d) return d;
                              const sections = d.sections.map((s, i) =>
                                i === si
                                  ? {
                                      ...s,
                                      questions: s.questions.map((qq, j) =>
                                        j === qi ? { ...qq, stem: e.target.value } : qq,
                                      ),
                                    }
                                  : s,
                              );
                              return { ...d, sections };
                            })
                          }
                        />
                      </div>
                      {qtypeHasOptions(q.qtype) ? (
                        <div className="space-y-1">
                          <span className="text-xs text-slate-500">选项</span>
                          {q.options.map((opt, oi) => (
                            <div key={oi} className="flex gap-2">
                              <input
                                type="text"
                                className={`${fieldClass} min-w-0 flex-1`}
                                value={opt}
                                onChange={(e) =>
                                  setDraft((d) => {
                                    if (!d) return d;
                                    const sections = d.sections.map((s, i) =>
                                      i === si
                                        ? {
                                            ...s,
                                            questions: s.questions.map((qq, j) =>
                                              j === qi
                                                ? {
                                                    ...qq,
                                                    options: qq.options.map((o, k) =>
                                                      k === oi ? e.target.value : o,
                                                    ),
                                                  }
                                                : qq,
                                            ),
                                          }
                                        : s,
                                    );
                                    return { ...d, sections };
                                  })
                                }
                              />
                              <button
                                type="button"
                                className="shrink-0 text-xs text-rose-700"
                                onClick={() =>
                                  setDraft((d) => {
                                    if (!d) return d;
                                    const sections = d.sections.map((s, i) =>
                                      i === si
                                        ? {
                                            ...s,
                                            questions: s.questions.map((qq, j) =>
                                              j === qi
                                                ? {
                                                    ...qq,
                                                    options: qq.options.filter(
                                                      (_, k) => k !== oi,
                                                    ),
                                                  }
                                                : qq,
                                            ),
                                          }
                                        : s,
                                    );
                                    return { ...d, sections };
                                  })
                                }
                              >
                                删这项
                              </button>
                            </div>
                          ))}
                          <button
                            type="button"
                            className="text-xs text-sky-700"
                            onClick={() =>
                              setDraft((d) => {
                                if (!d) return d;
                                const sections = d.sections.map((s, i) =>
                                  i === si
                                    ? {
                                        ...s,
                                        questions: s.questions.map((qq, j) =>
                                          j === qi
                                            ? { ...qq, options: [...qq.options, ""] }
                                            : qq,
                                        ),
                                      }
                                    : s,
                                );
                                return { ...d, sections };
                              })
                            }
                          >
                            加选项
                          </button>
                        </div>
                      ) : null}
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={!canDeleteQuestion(draft)}
                          className="text-xs text-rose-700 disabled:opacity-40"
                          onClick={() =>
                            setDraft((d) => {
                              if (!d || !canDeleteQuestion(d)) return d;
                              const sections = d.sections.map((s, i) =>
                                i === si
                                  ? {
                                      ...s,
                                      questions: s.questions.filter((_, j) => j !== qi),
                                    }
                                  : s,
                              );
                              return { ...d, sections };
                            })
                          }
                        >
                          删这题
                        </button>
                        {!canDeleteQuestion(draft) ? (
                          <span className="text-xs text-slate-500">至少保留一题</span>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
                <button
                  type="button"
                  className="text-sm text-sky-700"
                  onClick={() =>
                    setDraft((d) => {
                      if (!d) return d;
                      const sections = d.sections.map((s, i) =>
                        i === si
                          ? { ...s, questions: [...s.questions, newBlankQuestion()] }
                          : s,
                      );
                      return { ...d, sections };
                    })
                  }
                >
                  加一题
                </button>
              </div>
            ));
          })()}
        </div>
      ) : null}

      {saveErr && <p className="mb-2 text-sm text-rose-700">{saveErr}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={saving}
          onClick={() => void save()}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm text-white disabled:opacity-50"
        >
          {saving ? "保存中…" : "保存修改"}
        </button>
        <button
          type="button"
          disabled={
            confirming ||
            data?.structured_confirm_status === "confirmed" ||
            data?.anthology_split_status === "needed" ||
            data?.anthology_split_status === "done"
          }
          onClick={() => void confirm()}
          className="rounded-lg bg-emerald-600 px-4 py-2 text-sm text-white disabled:opacity-50"
        >
          {data?.structured_confirm_status === "confirmed" ? "已确认" : confirming ? "确认中…" : "确认结构化结果"}
        </button>
      </div>
    </div>
  );
}
