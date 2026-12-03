import { useCallback, useEffect, useState } from "react";

import { TEACHER_SUBJECTS } from "../constants/subjects";

const API = "";

const GRADES = ["初一", "初二", "初三"] as const;
const TYPE_KEYS = ["选择题", "填空题", "解答题", "多选题", "判断题"] as const;

type StructuredLite = {
  structured_confirm_status: string;
  alignment_json: Record<string, unknown> | null;
  summary: { qtype_counts?: Record<string, number> } | null;
};

type Props = {
  conversationId: string;
  paperId: string | null;
  refreshKey: number;
  busy: boolean;
  onSaved: () => void;
};

function ChoiceRow({
  label,
  options,
  value,
  onChange,
  disabled,
}: {
  label: string;
  options: readonly string[];
  value: string;
  onChange: (v: string) => void;
  disabled?: boolean;
}) {
  return (
    <div className="mb-3">
      <p className="mb-1.5 text-xs font-medium text-slate-600">{label}</p>
      <div className="flex flex-wrap gap-2">
        {options.map((opt) => {
          const active = value === opt;
          return (
            <button
              key={opt}
              type="button"
              disabled={disabled}
              onClick={() => onChange(opt)}
              className={
                active
                  ? "rounded-lg border border-sky-500 bg-sky-50 px-3 py-1.5 text-sm font-medium text-sky-900"
                  : "rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:border-sky-300"
              }
            >
              {opt}
            </button>
          );
        })}
      </div>
    </div>
  );
}

function emptyCounts(seed?: Record<string, number> | null): Record<string, number> {
  const base: Record<string, number> = {};
  for (const k of TYPE_KEYS) base[k] = 0;
  if (seed) {
    for (const [k, v] of Object.entries(seed)) {
      const n = Number(v);
      if (!Number.isFinite(n) || n < 0) continue;
      base[k] = Math.floor(n);
    }
  }
  return base;
}

export function AlignmentChoicePanel({
  conversationId,
  paperId,
  refreshKey,
  busy,
  onSaved,
}: Props) {
  const [data, setData] = useState<StructuredLite | null>(null);
  const [grade, setGrade] = useState<string>("初三");
  const [subject, setSubject] = useState<string>("数学");
  const [counts, setCounts] = useState<Record<string, number>>(() => emptyCounts());
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [okHint, setOkHint] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!paperId) {
      setData(null);
      return;
    }
    try {
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/structured`,
      );
      if (!r.ok) {
        setData(null);
        return;
      }
      const j = (await r.json()) as StructuredLite;
      setData(j);
      setCounts(emptyCounts(j.summary?.qtype_counts ?? null));
    } catch {
      setData(null);
    }
  }, [conversationId, paperId]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  if (!paperId || !data) return null;
  if (data.structured_confirm_status !== "confirmed") return null;

  const alignmentJson = data.alignment_json;
  if (alignmentJson) {
    return (
      <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm">
        <h2 className="mb-1 text-sm font-semibold text-slate-800">对齐（已保存）</h2>
        <p className="text-xs text-slate-600">
          {String((alignmentJson as { grade_min?: string }).grade_min ?? "")} ·{" "}
          {String((alignmentJson as { subject?: string }).subject ?? "")}
          ，可直接继续考点分析。
        </p>
      </div>
    );
  }

  const submit = async () => {
    if (!paperId || busy || saving) return;
    setSaving(true);
    setErr(null);
    setOkHint(null);
    try {
      const r = await fetch(
        `${API}/api/conversations/${conversationId}/papers/${paperId}/alignment`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ grade, subject, type_counts: counts }),
        },
      );
      if (!r.ok) {
        const t = await r.text();
        setErr(t || "保存失败");
        return;
      }
      setOkHint("已保存，可点「继续 / 重试 考点分析」");
      onSaved();
    } catch {
      setErr("网络错误");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm">
      <h2 className="mb-1 text-sm font-semibold text-slate-800">对齐（选择题）</h2>
      <p className="mb-3 text-xs text-slate-500">
        结构化已确认。点选年级、科目，核对题型数量后保存——不用在聊天里打字。
      </p>
      <ChoiceRow label="年级" options={GRADES} value={grade} onChange={setGrade} disabled={busy || saving} />
      <ChoiceRow
        label="科目（数理化生）"
        options={TEACHER_SUBJECTS}
        value={subject}
        onChange={setSubject}
        disabled={busy || saving}
      />
      <div className="mb-3">
        <p className="mb-1.5 text-xs font-medium text-slate-600">题型数量</p>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.keys(counts).map((k) => (
            <label key={k} className="flex items-center gap-2 text-sm text-slate-700">
              <span className="min-w-[4.5rem]">{k}</span>
              <input
                type="number"
                min={0}
                step={1}
                disabled={busy || saving}
                value={counts[k] ?? 0}
                onChange={(e) => {
                  const n = Number(e.target.value);
                  setCounts((prev) => ({
                    ...prev,
                    [k]: Number.isFinite(n) && n >= 0 ? Math.floor(n) : 0,
                  }));
                }}
                className="w-16 rounded-md border border-slate-200 px-2 py-1 text-sm"
              />
            </label>
          ))}
        </div>
      </div>
      {err && <p className="mb-2 text-xs text-rose-600">{err}</p>}
      {okHint && <p className="mb-2 text-xs text-emerald-700">{okHint}</p>}
      <button
        type="button"
        disabled={busy || saving}
        onClick={() => void submit()}
        className="rounded-lg bg-sky-600 px-4 py-2 text-sm text-white disabled:opacity-50"
      >
        {saving ? "保存中…" : "保存对齐"}
      </button>
    </div>
  );
}
