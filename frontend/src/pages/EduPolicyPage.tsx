import { useCallback, useEffect, useState } from "react";

import { apiGet } from "../api/client";
import {
  EDU_POLICY_PAGE_INTRO,
  EMPTY_LIST_NOTE,
  HINT_LABELS,
  SOURCE_DEGRADED,
  hintLines,
} from "../constants/eduPolicyCopy";

type EduPolicyItem = {
  source_id: string;
  source_name: string;
  title: string;
  published_at: string;
  canonical_url: string;
  exam_shift: string | null;
  item_mix: string | null;
  tutoring_focus: string | null;
  hints_status: string;
};

type EduPolicySource = {
  source_id: string;
  name: string;
  listing_url: string;
};

type EduPolicyListResponse = {
  items: EduPolicyItem[];
  last_success_at: string | null;
  sources: EduPolicySource[];
  source_status: Record<string, string>;
};

function formatRefreshDate(iso: string | null): string {
  if (!iso) return "—";
  const d = iso.slice(0, 10);
  return d.length === 10 ? d : iso;
}

function sourceStatusDegraded(status: Record<string, string>): boolean {
  return Object.values(status).some((v) => v && v !== "ok");
}

const outboundLink =
  "text-violet-600 underline decoration-violet-200/80 hover:text-violet-800";

export function EduPolicyPage() {
  const [data, setData] = useState<EduPolicyListResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try {
      const r = await apiGet<EduPolicyListResponse>("/api/edu-policy");
      setData(r);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const degraded = data ? sourceStatusDegraded(data.source_status) : false;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-auto p-4 text-sm">
      <div className="shrink-0 rounded-2xl border border-white/60 bg-white/80 p-3 shadow-sm backdrop-blur sm:p-4">
        <h2 className="text-base font-semibold text-slate-800">政策</h2>
        <p className="mt-1 text-sm text-slate-600">{EDU_POLICY_PAGE_INTRO}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
          {loading && <span>加载中</span>}
          {err && <span className="text-red-600">{err}</span>}
        </div>
      </div>

      <div className="space-y-3">
        {(data?.items || []).map((item) => {
          const lines = hintLines(item);
          return (
            <article
              key={`${item.source_id}:${item.canonical_url}`}
              className="rounded-2xl border border-slate-200/80 bg-white/90 p-3 shadow-sm sm:p-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h3 className="text-sm font-medium text-slate-800">
                  <a
                    className={outboundLink}
                    href={item.canonical_url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {item.title}
                  </a>
                </h3>
                <a
                  className={`shrink-0 text-xs ${outboundLink}`}
                  href={item.canonical_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  打开原文
                </a>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {item.source_name} · {item.published_at}
              </p>
              <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-slate-700">
                {HINT_LABELS.map((label, i) => (
                  <li key={label}>
                    <span className="font-medium text-slate-800">{label}：</span>
                    {lines[i]}
                  </li>
                ))}
              </ol>
            </article>
          );
        })}
      </div>

      {data && data.items.length === 0 && (
        <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-3 text-sm text-slate-600 shadow-sm sm:p-4">
          <p>{EMPTY_LIST_NOTE}</p>
        </div>
      )}

      {data && (
        <div className="shrink-0 rounded-2xl border border-slate-200/80 bg-white/90 p-3 shadow-sm sm:p-4">
          <p className="text-xs font-medium text-slate-600">官方栏目入口</p>
          <ul className="mt-2 space-y-1">
            {data.sources.map((src) => (
              <li key={src.source_id}>
                <a
                  className={`text-sm ${outboundLink}`}
                  href={src.listing_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {src.name}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {data && (
        <footer className="shrink-0 pb-2 text-xs text-slate-500">
          <p>上次刷新：{formatRefreshDate(data.last_success_at)}</p>
          {degraded && <p className="mt-1 text-amber-600">{SOURCE_DEGRADED}</p>}
        </footer>
      )}
    </div>
  );
}