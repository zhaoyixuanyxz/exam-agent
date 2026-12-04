import { useCallback, useEffect, useState } from "react";

import { apiGet } from "../api/client";
import {
  KIND_ALL,
  LOGIN_HINT,
  PAGE_INTRO,
  PAGE_TITLE,
  STAGE_ALL,
  SUBJECT_ALL,
} from "../constants/resourceDirectoryCopy";

type Row = {
  id: string;
  kind: string;
  title: string;
  site_name: string;
  landing_url: string;
  stages: string[];
  subjects: string[];
  needs_login: boolean;
  note: string;
};

const STAGE_LABELS: Record<string, string> = {
  junior: "初中",
  senior: "高中",
};

const SUBJECT_LABELS: Record<string, string> = {
  math: "数学",
  physics: "物理",
  chemistry: "化学",
  biology: "生物",
};

function labelList(codes: string[], labels: Record<string, string>): string {
  return codes.map((code) => labels[code] ?? code).join("、");
}

const selectClass =
  "ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm";

const outboundLinkClass =
  "text-violet-700 underline decoration-violet-200/80 underline-offset-2 hover:text-violet-900";

export function ResourceDirectoryPage() {
  const [kind, setKind] = useState("");
  const [stage, setStage] = useState("");
  const [subject, setSubject] = useState("");
  const [items, setItems] = useState<Row[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await apiGet<{ items: Row[] }>("/api/resource-directory", {
        kind: kind || undefined,
        stage: stage || undefined,
        subject: subject || undefined,
      });
      setItems(r.items ?? []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "加载失败");
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [kind, stage, subject]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden p-4 text-sm">
      <div className="shrink-0 rounded-2xl border border-white/60 bg-white/80 p-3 shadow-sm backdrop-blur sm:p-4">
        <h2 className="text-base font-semibold text-slate-800">{PAGE_TITLE}</h2>
        <p className="mt-1 text-sm text-slate-600">{PAGE_INTRO}</p>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">
            类型
            <select
              className={selectClass}
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              <option value="">{KIND_ALL}</option>
              <option value="zujuan">组卷</option>
              <option value="zhenti">真题</option>
            </select>
          </label>
          <label className="text-xs text-slate-600">
            学段
            <select
              className={selectClass}
              value={stage}
              onChange={(e) => setStage(e.target.value)}
            >
              <option value="">{STAGE_ALL}</option>
              <option value="junior">初中</option>
              <option value="senior">高中</option>
            </select>
          </label>
          <label className="text-xs text-slate-600">
            学科
            <select
              className={selectClass}
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
            >
              <option value="">{SUBJECT_ALL}</option>
              <option value="math">数学</option>
              <option value="physics">物理</option>
              <option value="chemistry">化学</option>
              <option value="biology">生物</option>
            </select>
          </label>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-2xl border border-slate-200/80 bg-white/90 shadow-sm">
        {error && <p className="border-b border-slate-200/80 p-3 text-sm text-red-600">{error}</p>}
        {loading && !items.length && (
          <p className="p-3 text-sm text-slate-500">加载中…</p>
        )}
        {!loading && !error && items.length === 0 && (
          <p className="p-3 text-sm text-slate-500">没有匹配的入口</p>
        )}
        <ul className="divide-y divide-slate-100">
          {items.map((row) => (
            <li key={row.id} className="flex flex-wrap items-start gap-x-3 gap-y-1 p-3">
              <div className="min-w-0 flex-1">
                <a
                  className={`font-medium ${outboundLinkClass}`}
                  href={row.landing_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {row.title}
                </a>
                <p className="text-xs text-slate-500">{row.site_name}</p>
                <p className="mt-0.5 text-xs text-slate-500">
                  学段：{labelList(row.stages, STAGE_LABELS)} · 学科：
                  {labelList(row.subjects, SUBJECT_LABELS)}
                </p>
                {row.needs_login && (
                  <p className="mt-1 text-xs text-amber-700">{LOGIN_HINT}</p>
                )}
                {row.note ? (
                  <p className="mt-1 text-xs text-slate-600">{row.note}</p>
                ) : null}
              </div>
              <a
                className="shrink-0 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-violet-700 hover:bg-slate-50"
                href={row.landing_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                打开
              </a>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}