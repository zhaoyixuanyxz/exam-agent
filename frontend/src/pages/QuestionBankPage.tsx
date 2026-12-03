import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../api/client";
import { MathText } from "../components/MathText";
import { BANK_KIND_OPTIONS, defaultBankKind, type BankKind } from "../constants/bankKinds";
import { TEACHER_SUBJECTS, type TeacherSubject } from "../constants/subjects";

type BankItemDTO = {
  id: string;
  kind: string;
  group_id: string;
  stem: string;
  title: string;
  subject_label?: string | null;
  grade_label?: string | null;
  source_paper_name?: string | null;
  qtype: string;
  review_status?: string;
  preview_text: string;
  download_url?: string;
  sibling_ids: string[];
  question_asset_id?: string | null;
  created_at?: string | null;
};

type ListResp = { items: BankItemDTO[]; total: number; page: number; page_size: number };

function listPreviewText(r: BankItemDTO): string {
  const t = (r.preview_text || r.stem || r.title || "").trim();
  return t;
}

function detailBodyText(r: BankItemDTO): string {
  const t = (r.preview_text || r.stem || "").trim();
  return t || r.title || "";
}

export function QuestionBankPage() {
  const [q, setQ] = useState("");
  const [subject, setSubject] = useState<TeacherSubject | "">("");
  const [kind, setKind] = useState<BankKind>(defaultBankKind);
  const [data, setData] = useState<ListResp | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [sel, setSel] = useState<BankItemDTO | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try {
      const r = await apiGet<ListResp>("/api/question-bank", {
        q: q || undefined,
        subject: subject || undefined,
        kind,
        page: 1,
        page_size: 50,
        sort: "created_desc",
      });
      setData(r);
      setSel((prev) => (prev && r.items.some((x) => x.id === prev.id) ? prev : null));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }, [q, subject, kind]);

  useEffect(() => {
    void load();
  }, [load]);

  const selectById = useCallback(
    async (id: string) => {
      const inList = data?.items.find((r) => r.id === id);
      if (inList) {
        setSel(inList);
        return;
      }
      setDetailLoading(true);
      setErr(null);
      try {
        const d = await apiGet<BankItemDTO>(`/api/question-bank/${id}`);
        setSel(d);
      } catch (e) {
        setErr(e instanceof Error ? e.message : "加载详情失败");
      } finally {
        setDetailLoading(false);
      }
    },
    [data?.items],
  );

  const kindLabel = BANK_KIND_OPTIONS.find((o) => o.value === kind)?.label ?? kind;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-hidden p-4 text-sm">
      <div className="shrink-0 rounded-2xl border border-white/60 bg-white/80 p-3 shadow-sm backdrop-blur sm:p-4">
        <h2 className="text-base font-semibold text-slate-800">题库</h2>
        <p className="mt-1 text-sm text-slate-600">
          检索已通过审核的可用资源（学科仅数理化生）。选择类型后点选左侧一行在右侧查看内容与同组条目。
        </p>
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">
            类型
            <select
              className="ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
              value={kind}
              onChange={(e) => setKind(e.target.value as BankKind)}
            >
              {BANK_KIND_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            学科
            <select
              className="ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
              value={subject}
              onChange={(e) => setSubject((e.target.value || "") as TeacherSubject | "")}
            >
              <option value="">全部（数理化生）</option>
              {TEACHER_SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-600">
            关键词
            <input
              className="ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && void load()}
              placeholder="标题或正文包含…"
            />
          </label>
          <button
            type="button"
            className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95"
            onClick={() => void load()}
          >
            检索
          </button>
          {loading && <span className="text-xs text-slate-500">加载中</span>}
          {detailLoading && <span className="text-xs text-slate-500">详情加载中</span>}
          {err && <span className="text-xs text-red-600">{err}</span>}
        </div>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 overflow-hidden md:grid-cols-2">
        <div className="min-h-0 overflow-auto rounded-2xl border border-slate-200/80 bg-white/90 shadow-sm">
          <table className="w-full min-w-full text-left text-sm">
            <thead className="sticky top-0 z-[1] border-b border-slate-200/90 bg-slate-50/95 text-xs text-slate-600">
              <tr>
                <th className="p-2">题型</th>
                <th className="p-2">学科</th>
                <th className="p-2">摘要</th>
                <th className="p-2">类型</th>
              </tr>
            </thead>
            <tbody>
              {(data?.items || []).map((r) => (
                <tr
                  key={r.id}
                  className={`cursor-pointer border-b border-slate-100 hover:bg-sky-50/50 ${
                    sel?.id === r.id ? "bg-softlilac/40" : "odd:bg-slate-50/40"
                  }`}
                  onClick={() => setSel(r)}
                >
                  <td className="p-2 text-slate-800">{r.qtype || "—"}</td>
                  <td className="p-2 text-slate-600">{r.subject_label || "—"}</td>
                  <td className="p-2 text-slate-800" title={listPreviewText(r)}>
                    <MathText text={listPreviewText(r)} clamp />
                  </td>
                  <td className="p-2 text-slate-500">
                    {BANK_KIND_OPTIONS.find((o) => o.value === r.kind)?.label ?? r.kind}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data && (
            <p className="border-t border-slate-200/80 p-2 text-xs text-slate-500">
              当前「{kindLabel}」共 {data.total} 条
            </p>
          )}
        </div>
        <div className="min-h-0 overflow-auto rounded-2xl border border-slate-200/80 bg-paper/80 p-3 text-slate-800 shadow-inner sm:p-4">
          {sel ? (
            <div className="space-y-2 text-sm text-slate-700">
              <p className="text-xs text-slate-500">id: {sel.id}</p>
              {sel.title && <p className="font-medium text-slate-800">{sel.title}</p>}
              <div className="text-slate-800">
                <MathText text={detailBodyText(sel)} />
              </div>
              {sel.download_url && (
                <p>
                  <a
                    className="text-violet-600 underline decoration-violet-200/80 hover:text-violet-800"
                    href={sel.download_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    下载附件
                  </a>
                </p>
              )}
              <p className="text-slate-600">
                来源：{sel.source_paper_name || "—"} · 创建 {sel.created_at || "—"}
              </p>
              {sel.sibling_ids.length > 0 && (
                <div className="space-y-1">
                  <p className="text-xs text-slate-500">同组条目</p>
                  <div className="flex flex-wrap gap-1">
                    {sel.sibling_ids.map((sid) => (
                      <button
                        key={sid}
                        type="button"
                        className={`rounded border px-2 py-0.5 text-xs ${
                          sel.id === sid
                            ? "border-violet-400 bg-violet-50 text-violet-800"
                            : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                        }`}
                        onClick={() => void selectById(sid)}
                      >
                        {sid.slice(0, 8)}…
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <p>
                <Link className="text-violet-600 underline decoration-violet-200/80 hover:text-violet-800" to="/governance">
                  去治理
                </Link>
              </p>
            </div>
          ) : (
            <p className="text-sm text-slate-500">请从左侧选择一条「{kindLabel}」</p>
          )}
        </div>
      </div>
    </div>
  );
}