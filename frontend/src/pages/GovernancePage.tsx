import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiGet, apiPost } from "../api/client";
import { MathText } from "../components/MathText";
import { BANK_KIND_OPTIONS } from "../constants/bankKinds";

const SOURCE_CHAT = "chat_generation";
const SOURCE_STRUCTURED = "structured_confirm";

type SourceFilter = "" | typeof SOURCE_CHAT | typeof SOURCE_STRUCTURED;

type GroupRow = {
  id: string;
  source: string;
  status: string;
  paper_id: string;
  paper_name: string;
  knowledge_point_key?: string | null;
  kinds_summary: string[];
  created_at?: string | null;
};

type GovernanceItem = {
  id: string;
  kind: string;
  status: string;
  preview_text: string;
  download_url: string;
  reject_reason?: string | null;
};

type GroupDetail = GroupRow & {
  conversation_id: string;
  generation_id: string;
  reject_reason?: string | null;
  items: GovernanceItem[];
};

type ListResp = { items: GroupRow[]; total: number };

function sourceLabel(source: string): string {
  if (source === SOURCE_CHAT) return "聊天";
  if (source === SOURCE_STRUCTURED) return "结构化";
  return source;
}

function statusLabel(status: string): string {
  if (status === "pending_review") return "待审";
  if (status === "partial") return "部分通过";
  if (status === "approved") return "已通过";
  if (status === "rejected") return "已驳回";
  if (status === "missing") return "缺失";
  return status;
}

function kindLabel(kind: string): string {
  const hit = BANK_KIND_OPTIONS.find((o) => o.value === kind);
  return hit?.label ?? kind;
}

function pendingItem(item: GovernanceItem): boolean {
  return item.status === "pending_review";
}

async function promptRejectReason(): Promise<string | null> {
  const raw = window.prompt("驳回原因");
  if (raw === null) return null;
  const reason = raw.trim();
  if (!reason) return null;
  return reason;
}

export function GovernancePage() {
  const [searchParams] = useSearchParams();
  const [groups, setGroups] = useState<GroupRow[]>([]);
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<GroupDetail | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const selectedIdRef = useRef<string | null>(null);
  selectedIdRef.current = selectedId;

  const loadGroups = useCallback(async (): Promise<GroupRow[]> => {
    setLoadingList(true);
    try {
      const pageSize = 50;
      let page = 1;
      let next: GroupRow[] = [];
      let total = 0;
      while (true) {
        const params: Record<string, string | number | undefined> = {
          page,
          page_size: pageSize,
        };
        if (sourceFilter) params.source = sourceFilter;
        const r = await apiGet<ListResp>("/api/governance/groups", params);
        total = r.total ?? 0;
        const batch = r.items || [];
        next = next.concat(batch);
        if (batch.length === 0 || next.length >= total) {
          break;
        }
        page += 1;
      }
      setGroups(next);
      return next;
    } finally {
      setLoadingList(false);
    }
  }, [sourceFilter]);

  const loadDetail = useCallback(async (groupId: string) => {
    setLoadingDetail(true);
    try {
      const d = await apiGet<GroupDetail>(`/api/governance/groups/${groupId}`);
      if (selectedIdRef.current !== groupId) return;
      setDetail(d);
    } catch (e) {
      setDetail(null);
      setMsg(e instanceof Error ? e.message : "加载详情失败");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    void loadGroups().catch(() => {
      // ignore
    });
  }, [loadGroups]);

  useEffect(() => {
    const gid = searchParams.get("group")?.trim();
    if (!gid) return;
    if (groups.some((g) => g.id === gid)) {
      setSelectedId(gid);
    }
  }, [searchParams, groups]);

  useEffect(() => {
    setDetail(null);
    if (!selectedId) {
      return;
    }
    setMsg(null);
    void loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const refreshAfterAction = async () => {
    const next = await loadGroups();
    if (selectedId) {
      if (next.some((g) => g.id === selectedId)) {
        await loadDetail(selectedId);
      } else {
        setSelectedId(null);
        setDetail(null);
      }
    }
  };

  const runAction = async (fn: () => Promise<void>) => {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
      setMsg("操作成功");
      await refreshAfterAction();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "操作失败");
    } finally {
      setBusy(false);
    }
  };

  const approveGroup = () => {
    if (!selectedId) return;
    void runAction(async () => {
      await apiPost(`/api/governance/groups/${selectedId}/approve`);
    });
  };

  const rejectGroup = () => {
    if (!selectedId) return;
    void (async () => {
      const reason = await promptRejectReason();
      if (reason === null) return;
      await runAction(async () => {
        await apiPost(`/api/governance/groups/${selectedId}/reject`, { reason });
      });
    })();
  };

  const approveItem = (itemId: string) => {
    void runAction(async () => {
      await apiPost(`/api/governance/items/${itemId}/approve`);
    });
  };

  const rejectItem = (itemId: string) => {
    void (async () => {
      const reason = await promptRejectReason();
      if (reason === null) return;
      await runAction(async () => {
        await apiPost(`/api/governance/items/${itemId}/reject`, { reason });
      });
    })();
  };

  const detailMatchesSelection =
    detail != null && selectedId != null && detail.id === selectedId;
  const actionsDisabled = busy || loadingDetail || !detailMatchesSelection;
  const isStructured = detailMatchesSelection && detail.source === SOURCE_STRUCTURED;
  const isChat = detailMatchesSelection && detail.source === SOURCE_CHAT;

  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4 pb-10 text-sm text-slate-700">
      <div className="mx-auto flex max-w-4xl flex-col gap-4">
        <div className="rounded-2xl border border-white/60 bg-white/80 p-4 shadow-sm backdrop-blur">
          <h2 className="text-base font-semibold text-slate-800">题目治理</h2>
          <p className="mt-1 text-sm text-slate-600">待审治理组：聊天产物与结构化确认入库前的审核队列。</p>
        </div>

        <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-slate-500">来源</span>
            <select
              className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-800 shadow-sm"
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value as SourceFilter);
                setSelectedId(null);
              }}
            >
              <option value="">全部</option>
              <option value={SOURCE_CHAT}>聊天</option>
              <option value={SOURCE_STRUCTURED}>结构化</option>
            </select>
            {loadingList && <span className="text-xs text-slate-400">加载中…</span>}
          </div>

          {groups.length === 0 && !loadingList && (
            <p className="text-sm text-slate-500">暂无待审组</p>
          )}

          <div className="flex flex-col gap-2">
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                className={`rounded-xl border p-3.5 text-left transition ${
                  selectedId === g.id
                    ? "border-sky-300 bg-sky-50/80"
                    : "border-slate-200/80 bg-slate-50/80 hover:border-slate-200 hover:bg-sky-50/40"
                }`}
                onClick={() => setSelectedId(g.id)}
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-800">{g.paper_name || g.paper_id || "未命名"}</span>
                  <span className="rounded bg-slate-200/80 px-1.5 py-0.5 text-xs text-slate-600">{sourceLabel(g.source)}</span>
                  <span className="ml-auto text-xs text-slate-500">{statusLabel(g.status)}</span>
                </div>
                {g.kinds_summary?.length > 0 && (
                  <p className="mt-1 text-xs text-slate-500">{g.kinds_summary.map(kindLabel).join(" · ")}</p>
                )}
              </button>
            ))}
          </div>
        </div>

        {selectedId && (
          <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm">
            {loadingDetail && !detailMatchesSelection && (
              <p className="text-sm text-slate-500">加载详情…</p>
            )}
            {detailMatchesSelection && detail && (
              <>
                <div className="mb-3 border-b border-slate-100 pb-3">
                  <h3 className="font-semibold text-slate-800">{detail.paper_name || detail.paper_id}</h3>
                  <p className="mt-1 text-xs text-slate-500">
                    {sourceLabel(detail.source)} · {statusLabel(detail.status)}
                    {detail.knowledge_point_key ? ` · ${detail.knowledge_point_key}` : ""}
                  </p>
                  {detail.reject_reason && (
                    <p className="mt-1 text-xs text-rose-600">驳回原因：{detail.reject_reason}</p>
                  )}
                </div>

                {isChat && (
                  <div className="mb-4 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={actionsDisabled}
                      className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                      onClick={approveGroup}
                    >
                      通过本组
                    </button>
                    <button
                      type="button"
                      disabled={actionsDisabled}
                      className="rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-sm font-medium text-rose-700 shadow-sm hover:bg-rose-50 disabled:opacity-50"
                      onClick={rejectGroup}
                    >
                      驳回本组
                    </button>
                  </div>
                )}

                {isStructured && (
                  <div className="mb-4 flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={actionsDisabled}
                      className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white shadow-sm hover:opacity-95 disabled:opacity-50"
                      onClick={approveGroup}
                    >
                      本卷全部通过
                    </button>
                    <button
                      type="button"
                      disabled={actionsDisabled}
                      className="rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-sm font-medium text-rose-700 shadow-sm hover:bg-rose-50 disabled:opacity-50"
                      onClick={rejectGroup}
                    >
                      本卷全部驳回
                    </button>
                  </div>
                )}

                <div className="flex flex-col gap-3">
                  {detail.items.map((item) => (
                    <details
                      key={item.id}
                      defaultOpen
                      className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-4"
                    >
                      <summary className="flex cursor-pointer list-none flex-wrap items-start justify-between gap-2 [&::-webkit-details-marker]:hidden">
                        <p className="text-sm text-slate-600">
                          {kindLabel(item.kind)} · {statusLabel(item.status)}
                        </p>
                        {isStructured && pendingItem(item) && (
                          <div className="flex shrink-0 flex-col gap-1">
                            <button
                              type="button"
                              disabled={actionsDisabled}
                              className="rounded-lg bg-slate-800 px-2 py-1 text-xs font-medium text-white hover:opacity-95 disabled:opacity-50"
                              onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                approveItem(item.id);
                              }}
                            >
                              通过
                            </button>
                            <button
                              type="button"
                              disabled={actionsDisabled}
                              className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                              onClick={(e) => {
                                e.preventDefault();
                                e.stopPropagation();
                                rejectItem(item.id);
                              }}
                            >
                              驳回
                            </button>
                          </div>
                        )}
                      </summary>
                      <div className="mt-3 space-y-3">
                        <MathText
                          text={item.preview_text?.trim() ? item.preview_text : "暂无文本预览"}
                          className="mt-1 block text-base leading-relaxed text-slate-800"
                        />
                        {item.reject_reason && (
                          <p className="mt-1 text-sm text-rose-600">驳回：{item.reject_reason}</p>
                        )}
                        {item.download_url ? (
                          <>
                            {/\.pdf($|[?#])/i.test(item.download_url) ? (
                              <iframe
                                title={`${kindLabel(item.kind)} 附件预览`}
                                src={item.download_url}
                                className="h-[min(70vh,32rem)] w-full rounded-lg border border-slate-200 bg-white"
                              />
                            ) : null}
                            <a
                              href={item.download_url}
                              className="inline-block text-sm text-violet-600 underline decoration-violet-200/80 hover:text-violet-800"
                              target="_blank"
                              rel="noreferrer"
                            >
                              下载附件
                            </a>
                          </>
                        ) : null}
                      </div>
                    </details>
                  ))}
                </div>
              </>
            )}
            {msg && <p className="mt-3 text-xs text-slate-600">{msg}</p>}
          </div>
        )}
      </div>
    </div>
  );
}