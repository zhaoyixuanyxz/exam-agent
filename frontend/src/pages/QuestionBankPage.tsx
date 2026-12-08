import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet, apiPatch, apiPost } from "../api/client";
import { MathText } from "../components/MathText";
import { BANK_KIND_OPTIONS, defaultBankKind, type BankKind } from "../constants/bankKinds";
import { TEACHER_SUBJECTS, type TeacherSubject } from "../constants/subjects";
import {
  catalogEmptyMessage,
  fillBlankMessage,
  filterCanonicalByQuery,
  noMatchMessage,
  type CanonicalOpt,
} from "../utils/bankAssignKp";
import { REMIX_TIMEOUT_MSG } from "../utils/remixResultCopy";
import { remixActionForItem, similarApproachHint } from "../utils/remixUi";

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
  group_knowledge_point_key?: string | null;
  paper_knowledge_point_keys?: string[];
  question_knowledge_point_keys?: string[];
  question_knowledge_point_name?: string | null;
  has_similar_approach?: boolean;
  latest_remix?: {
    job_id: string;
    remix_kind: string;
    questions: {
      qtype: string;
      stem: string;
      options?: string[];
      answer_outline?: string;
    }[];
    practice_download_url: string;
    answer_download_url: string;
  } | null;
};

type RemixJobDTO = {
  job_id: string;
  status: string;
  governance_group_id?: string | null;
  message?: string | null;
};

type RemixDifficulty = "easy" | "medium" | "hard";

const REMIX_POLL_MS = 1500;
const REMIX_POLL_MAX_MS = 10 * 60 * 1000;

async function pollRemixJob(jobId: string): Promise<RemixJobDTO> {
  const start = Date.now();
  while (Date.now() - start < REMIX_POLL_MAX_MS) {
    const job = await apiGet<RemixJobDTO>(`/api/question-bank/remix-jobs/${jobId}`);
    if (job.status === "succeeded" || job.status === "failed") {
      return job;
    }
    await new Promise((resolve) => setTimeout(resolve, REMIX_POLL_MS));
  }
  throw new Error(REMIX_TIMEOUT_MSG);
}

type ListResp = { items: BankItemDTO[]; total: number; page: number; page_size: number };

function listPreviewText(r: BankItemDTO): string {
  const t = (r.preview_text || r.stem || r.title || "").trim();
  return t;
}

function detailBodyText(r: BankItemDTO): string {
  const t = (r.preview_text || r.stem || "").trim();
  return t || r.title || "";
}

function formatCreatedAt(raw: string | null | undefined): string {
  const s = (raw || "").trim();
  if (!s) return "—";
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`;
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
  const [similarCount, setSimilarCount] = useState(3);
  const [practiceCount, setPracticeCount] = useState(5);
  const [remixDifficulty, setRemixDifficulty] = useState<RemixDifficulty>("medium");
  const [includeFigures, setIncludeFigures] = useState(true);
  const [remixBusy, setRemixBusy] = useState(false);
  const [remixMsg, setRemixMsg] = useState<string | null>(null);
  const [kpCatalog, setKpCatalog] = useState<CanonicalOpt[] | null>(null);
  const [kpQuery, setKpQuery] = useState("");
  const [kpPicked, setKpPicked] = useState<string | null>(null);
  const [kpEditing, setKpEditing] = useState(false);
  const [kpBusy, setKpBusy] = useState(false);
  const [kpMsg, setKpMsg] = useState<string | null>(null);
  const [kpDraft, setKpDraft] = useState("");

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

  useEffect(() => {
    setRemixMsg(null);
    setSimilarCount(3);
    setPracticeCount(5);
    setRemixDifficulty("medium");
    setIncludeFigures(true);
  }, [sel?.id]);

  const applyBankItem = useCallback((d: BankItemDTO) => {
    setSel(d);
    setData((prev) => {
      if (!prev) return prev;
      const idx = prev.items.findIndex((x) => x.id === d.id);
      if (idx < 0) return prev;
      const items = prev.items.slice();
      items[idx] = d;
      return { ...prev, items };
    });
  }, []);

  const postKnowledgePoint = useCallback(
    async (body: { generate?: boolean; name?: string }) => {
      if (!sel || kpBusy) return;
      setKpBusy(true);
      setKpMsg(null);
      try {
        const d = await apiPost<BankItemDTO>(
          `/api/question-bank/${sel.id}/knowledge-point`,
          body,
        );
        applyBankItem(d);
        setKpEditing(false);
        setKpPicked(null);
        setKpQuery("");
        setKpDraft("");
      } catch (e) {
        setKpMsg(e instanceof Error ? e.message : "保存失败");
      } finally {
        setKpBusy(false);
      }
    },
    [applyBankItem, kpBusy, sel],
  );

  useEffect(() => {
    setKpQuery("");
    setKpPicked(null);
    setKpMsg(null);
    setKpDraft("");
    if (!sel?.id) {
      setKpCatalog(null);
      setKpEditing(false);
      return;
    }
    const hasKeys = (sel.question_knowledge_point_keys || []).length > 0;
    setKpEditing(!hasKeys);
    setKpCatalog(null);
    if (sel.kind !== "structured_question") {
      return;
    }
    void apiGet<{ items: CanonicalOpt[]; total: number }>("/api/knowledge-master", {
      subject: sel.subject_label || undefined,
      page: 1,
      page_size: 200,
    })
      .then((r) => setKpCatalog(r.items || []))
      .catch(() => setKpCatalog([]));
  }, [sel?.id, sel?.kind, sel?.subject_label]);

  const saveKnowledgePoint = useCallback(async () => {
    if (!sel || !kpPicked || kpBusy) return;
    setKpBusy(true);
    setKpMsg(null);
    try {
      await apiPatch(`/api/question-bank/${sel.id}`, { knowledge_point_ids: [kpPicked] });
      const d = await apiGet<BankItemDTO>(`/api/question-bank/${sel.id}`);
      applyBankItem(d);
      setKpEditing(false);
      setKpPicked(null);
      setKpQuery("");
    } catch (e) {
      setKpMsg(e instanceof Error ? e.message : "保存失败");
    } finally {
      setKpBusy(false);
    }
  }, [applyBankItem, kpBusy, kpPicked, sel]);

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

  const startRemix = useCallback(
    async (post: () => Promise<RemixJobDTO>) => {
      if (!sel || remixBusy) return;
      setRemixBusy(true);
      setRemixMsg(null);
      try {
        const started = await post();
        const done = await pollRemixJob(started.job_id);
        if (done.status === "failed") {
          setRemixMsg(done.message?.trim() || "复刻失败");
          return;
        }
        const d = await apiGet<BankItemDTO>(`/api/question-bank/${sel.id}`);
        applyBankItem(d);
      } catch (e) {
        setRemixMsg(e instanceof Error ? e.message : "复刻失败");
      } finally {
        setRemixBusy(false);
      }
    },
    [applyBankItem, remixBusy, sel],
  );

  const kindLabel = BANK_KIND_OPTIONS.find((o) => o.value === kind)?.label ?? kind;
  const remixAction = sel ? remixActionForItem(sel) : "none";
  const explainerKeyCount = (sel?.paper_knowledge_point_keys || []).length;
  const questionKpKeys = sel?.question_knowledge_point_keys || [];
  const kpFiltered =
    kpCatalog && kpCatalog.length > 0 && kpEditing
      ? filterCanonicalByQuery(kpCatalog, kpQuery)
      : [];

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
                来源：{sel.source_paper_name || "—"} · 入库 {formatCreatedAt(sel.created_at)}
              </p>
              {sel.sibling_ids.length > 0 && (
                <div className="space-y-1">
                  <p className="text-xs text-slate-500">同一批还有</p>
                  <div className="flex flex-wrap gap-1">
                    {sel.sibling_ids.map((sid, i) => (
                      <button
                        key={sid}
                        type="button"
                        className="rounded border border-slate-200 bg-white px-2 py-0.5 text-xs text-slate-700 hover:bg-slate-50"
                        onClick={() => void selectById(sid)}
                      >
                        第 {i + 1} 份
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {sel.kind === "structured_question" && (
                <div className="space-y-2 rounded-xl border border-slate-200/80 bg-slate-50/50 p-3">
                  <p className="text-xs font-medium text-slate-700">标准考点</p>
                  {!kpEditing && questionKpKeys.length > 0 ? (
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
                      <span>
                        {sel.question_knowledge_point_name || questionKpKeys[0]}
                      </span>
                      <button
                        type="button"
                        disabled={kpBusy}
                        className="rounded border border-slate-200 bg-white px-2 py-0.5 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        onClick={() => void postKnowledgePoint({ generate: true })}
                      >
                        再生成
                      </button>
                      <button
                        type="button"
                        disabled={kpBusy}
                        className="rounded border border-slate-200 bg-white px-2 py-0.5 text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        onClick={() => {
                          setKpEditing(true);
                          setKpPicked(null);
                          setKpQuery("");
                          setKpDraft("");
                          setKpMsg(null);
                        }}
                      >
                        更换
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {kpCatalog === null && (
                        <p className="text-xs text-slate-500">加载考点列表…</p>
                      )}
                      {kpCatalog !== null && kpCatalog.length === 0 && (
                        <p className="text-xs text-slate-600">{catalogEmptyMessage}</p>
                      )}
                      <button
                        type="button"
                        disabled={kpBusy}
                        className="rounded-lg bg-violet-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                        onClick={() => void postKnowledgePoint({ generate: true })}
                      >
                        生成考点
                      </button>
                      <label className="block text-xs text-slate-600">
                        自填考点名
                        <div className="mt-1 flex flex-wrap gap-2">
                          <input
                            className="min-w-[12rem] flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
                            value={kpDraft}
                            disabled={kpBusy}
                            placeholder="例如：二次根式"
                            onChange={(e) => setKpDraft(e.target.value)}
                            onKeyDown={(e) => {
                              if (e.key !== "Enter") return;
                              const trimmed = kpDraft.trim();
                              if (!trimmed) {
                                setKpMsg(fillBlankMessage);
                                return;
                              }
                              void postKnowledgePoint({ name: trimmed });
                            }}
                          />
                          <button
                            type="button"
                            disabled={kpBusy}
                            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                            onClick={() => {
                              const trimmed = kpDraft.trim();
                              if (!trimmed) {
                                setKpMsg(fillBlankMessage);
                                return;
                              }
                              void postKnowledgePoint({ name: trimmed });
                            }}
                          >
                            确定
                          </button>
                        </div>
                      </label>
                      {kpCatalog !== null && kpCatalog.length > 0 && (
                        <>
                          <label className="block text-xs text-slate-600">
                            搜索考点
                            <input
                              className="mt-1 block w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
                              value={kpQuery}
                              disabled={kpBusy}
                              placeholder="名称或标准编号"
                              onChange={(e) => setKpQuery(e.target.value)}
                            />
                          </label>
                          <ul className="max-h-40 space-y-0.5 overflow-auto rounded-lg border border-slate-200/80 bg-white p-1">
                            {kpFiltered.map((row) => (
                              <li key={row.id}>
                                <button
                                  type="button"
                                  disabled={kpBusy}
                                  className={`w-full rounded px-2 py-1.5 text-left text-xs ${
                                    kpPicked === row.id
                                      ? "bg-violet-100 text-violet-900"
                                      : "text-slate-700 hover:bg-slate-50"
                                  }`}
                                  onClick={() => setKpPicked(row.id)}
                                >
                                  {row.name}
                                </button>
                              </li>
                            ))}
                          </ul>
                          {kpQuery.trim() && kpFiltered.length === 0 && (
                            <p className="text-xs text-slate-600">{noMatchMessage}</p>
                          )}
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="button"
                              disabled={!kpPicked || kpBusy}
                              className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                              onClick={() => void saveKnowledgePoint()}
                            >
                              保存
                            </button>
                          </div>
                        </>
                      )}
                      {questionKpKeys.length > 0 && (
                        <button
                          type="button"
                          disabled={kpBusy}
                          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                          onClick={() => {
                            setKpEditing(false);
                            setKpPicked(null);
                            setKpQuery("");
                            setKpDraft("");
                            setKpMsg(null);
                          }}
                        >
                          取消
                        </button>
                      )}
                    </div>
                  )}
                  {kpMsg && <p className="text-xs text-red-600">{kpMsg}</p>}
                </div>
              )}
              {remixAction === "none" && sel.kind === "knowledge_explainer" && (
                <p className="text-xs text-slate-600">
                  这份说明里还没有考点列表。请回工作台对该卷做「考点分析」后再来出卷。
                  <Link className="ml-1 text-violet-600 underline" to="/">
                    去工作台
                  </Link>
                </p>
              )}
              {remixAction !== "none" && (
                <div className="space-y-2 rounded-xl border border-violet-200/80 bg-violet-50/40 p-3">
                  {remixAction === "similar" && (
                    <div className="space-y-1">
                      <label className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        数量（1–10）
                        <input
                          type="number"
                          min={1}
                          max={10}
                          className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-800"
                          value={similarCount}
                          disabled={remixBusy}
                          onChange={(e) => {
                            const n = Number.parseInt(e.target.value, 10);
                            if (!Number.isNaN(n)) setSimilarCount(Math.min(10, Math.max(1, n)));
                          }}
                        />
                        <button
                          type="button"
                          disabled={remixBusy}
                          className="rounded-lg bg-violet-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                          onClick={() =>
                            void startRemix(() =>
                              apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-similar`, {
                                count: similarCount,
                              }),
                            )
                          }
                        >
                          复刻相似题
                        </button>
                      </label>
                      <p className="text-xs text-slate-500">
                        {similarApproachHint(Boolean(sel.has_similar_approach))}
                      </p>
                    </div>
                  )}
                  {remixAction === "explainer" && (
                    <div className="space-y-2">
                      <p className="text-xs text-slate-600">
                        将生成 {explainerKeyCount} 道，每个考点一道
                      </p>
                      <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                        <label>
                          难度
                          <select
                            className="ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-800"
                            value={remixDifficulty}
                            disabled={remixBusy}
                            onChange={(e) => setRemixDifficulty(e.target.value as RemixDifficulty)}
                          >
                            <option value="easy">简单</option>
                            <option value="medium">中等</option>
                            <option value="hard">困难</option>
                          </select>
                        </label>
                        <label className="flex items-center gap-1">
                          <input
                            type="checkbox"
                            checked={includeFigures}
                            disabled={remixBusy}
                            onChange={(e) => setIncludeFigures(e.target.checked)}
                          />
                          含配图
                        </label>
                        <button
                          type="button"
                          disabled={remixBusy}
                          className="rounded-lg bg-violet-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                          onClick={() =>
                            void startRemix(() =>
                              apiPost<RemixJobDTO>(
                                `/api/question-bank/${sel.id}/remix-explainer-paper`,
                                { difficulty: remixDifficulty, include_figures: includeFigures },
                              ),
                            )
                          }
                        >
                          按说明出一份新卷
                        </button>
                      </div>
                    </div>
                  )}
                  {remixAction === "practice" && (
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                      <label>
                        数量（1–10）
                        <input
                          type="number"
                          min={1}
                          max={10}
                          className="ml-1 w-16 rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-800"
                          value={practiceCount}
                          disabled={remixBusy}
                          onChange={(e) => {
                            const n = Number.parseInt(e.target.value, 10);
                            if (!Number.isNaN(n)) setPracticeCount(Math.min(10, Math.max(1, n)));
                          }}
                        />
                      </label>
                      <label>
                        难度
                        <select
                          className="ml-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-sm text-slate-800"
                          value={remixDifficulty}
                          disabled={remixBusy}
                          onChange={(e) => setRemixDifficulty(e.target.value as RemixDifficulty)}
                        >
                          <option value="easy">简单</option>
                          <option value="medium">中等</option>
                          <option value="hard">困难</option>
                        </select>
                      </label>
                      <label className="flex items-center gap-1">
                        <input
                          type="checkbox"
                          checked={includeFigures}
                          disabled={remixBusy}
                          onChange={(e) => setIncludeFigures(e.target.checked)}
                        />
                        含配图
                      </label>
                      <button
                        type="button"
                        disabled={remixBusy}
                        className="rounded-lg bg-violet-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                        onClick={() =>
                          void startRemix(() =>
                            apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-practice`, {
                              count: practiceCount,
                              difficulty: remixDifficulty,
                              include_figures: includeFigures,
                            }),
                          )
                        }
                      >
                        按此考点出题
                      </button>
                    </div>
                  )}
                  {remixBusy && <p className="text-xs text-slate-500">复刻进行中…</p>}
                  {remixMsg && <p className="text-xs text-red-600">{remixMsg}</p>}
                </div>
              )}
              <p>
                <Link className="text-violet-600 underline decoration-violet-200/80 hover:text-violet-800" to="/governance">
                  去治理
                </Link>
              </p>
              {sel.latest_remix && (
                <div className="space-y-2 rounded-xl border border-slate-200 bg-white p-3">
                  <p className="text-sm font-medium text-slate-800">本次复刻</p>
                  <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-800">
                    {sel.latest_remix.questions.map((q, i) => (
                      <li key={`${sel.latest_remix!.job_id}-${i}`}>
                        <MathText text={q.stem} />
                        {q.options?.length ? (
                          <ul className="mt-1 list-disc space-y-0.5 pl-4 text-sm text-slate-700">
                            {q.options.map((opt, j) => (
                              <li key={j}>
                                <MathText text={opt} />
                              </li>
                            ))}
                          </ul>
                        ) : null}
                        <details className="mt-1 text-xs text-slate-600">
                          <summary>答案</summary>
                          <MathText text={q.answer_outline || ""} />
                        </details>
                      </li>
                    ))}
                  </ol>
                  <p className="flex flex-wrap gap-3 text-sm">
                    <a className="text-violet-600 underline" href={sel.latest_remix.practice_download_url}>
                      下载练习
                    </a>
                    <a className="text-violet-600 underline" href={sel.latest_remix.answer_download_url}>
                      下载答案
                    </a>
                  </p>
                  <button
                    type="button"
                    disabled={remixBusy}
                    className="rounded-lg border border-violet-300 bg-white px-3 py-1.5 text-sm text-violet-800"
                    onClick={() => {
                      if (remixAction === "similar") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-similar`, {
                            count: similarCount,
                          }),
                        );
                      } else if (remixAction === "explainer") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-explainer-paper`, {
                            difficulty: remixDifficulty,
                            include_figures: includeFigures,
                          }),
                        );
                      } else if (remixAction === "practice") {
                        void startRemix(() =>
                          apiPost<RemixJobDTO>(`/api/question-bank/${sel.id}/remix-practice`, {
                            count: practiceCount,
                            difficulty: remixDifficulty,
                            include_figures: includeFigures,
                          }),
                        );
                      }
                    }}
                  >
                    重新生成
                  </button>
                </div>
              )}
            </div>
          ) : (
            <p className="text-sm text-slate-500">请从左侧选择一条「{kindLabel}」</p>
          )}
        </div>
      </div>
    </div>
  );
}