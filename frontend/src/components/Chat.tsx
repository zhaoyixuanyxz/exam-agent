import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useStreamJobs, type StreamArtifact } from "../context/StreamJobsContext";
import {
  actionsOnAgentRunSettled,
  shouldFollowServerAgentRun,
} from "../utils/agentRunFollowUp";
import { shouldReloadThreadWhileAgentActive } from "../utils/agentRunPoll";
import { displayUserMessageContent, textForChatDisplay } from "../utils/chatDisplay";
import { shouldAutoScrollToBottom, shouldScrollOnStreamTick } from "../utils/chatScroll";
import { practiceStageReached, structureStageReached } from "../utils/workbenchStage";
import { AlignmentChoicePanel } from "./AlignmentChoicePanel";
import { MaterialSelector, type PaperListItem } from "./MaterialSelector";
import {
  defaultPracticeConfig,
  mergeServerPracticeConfig,
  practiceConfigToJson,
  PracticeGenerateConfigPanel,
  type PracticeGenerateConfig,
} from "./PracticeGenerateConfigPanel";
import { StructuredResultPanel } from "./StructuredResultPanel";
import { ArtifactCenter } from "./ArtifactCenter";
import { WorkbenchStageDrawer } from "./WorkbenchStageDrawer";
import { WorkflowStepper, type WorkflowStep } from "./WorkflowStepper";

type Bubble = { role: "user" | "assistant"; text: string };

export type ChatBootAction = {
  conversationId: string;
  kind: "continue" | "regenerate";
  token: number;
};

const API = "";

function uploadKind(name: string): "doc" | "img" | "other" {
  const s = name.toLowerCase();
  if (s.endsWith(".pdf") || s.endsWith(".docx") || s.endsWith(".doc")) return "doc";
  if (/\.(jpe?g|png)$/.test(s)) return "img";
  return "other";
}

function filesAreMixed(list: File[]): boolean {
  const kinds = list.map((f) => uploadKind(f.name));
  const set = new Set(kinds);
  if (set.has("doc") && set.has("img")) return true;
  // Multiple PDFs/Word would only ingest the first; reject up front.
  return kinds.filter((k) => k === "doc").length > 1;
}

type ChatProps = {
  conversationId: string;
  /** 发送一轮完成后用于刷新侧边栏排序与预览 */
  onConversationActivity?: () => void;
  /** 侧栏「继续流程 / 重试练习」等快捷入口 */
  bootAction?: ChatBootAction | null;
  onBootActionConsumed?: () => void;
};

function parsePageRanges(s: string): number[][] | null {
  const parts = s
    .split(/[,，]/)
    .map((x) => x.trim())
    .filter(Boolean);
  const out: number[][] = [];
  for (const p of parts) {
    const m = p.match(/^(\d+)\s*[-–~～]\s*(\d+)$/);
    if (!m) return null;
    const a = parseInt(m[1], 10);
    const b = parseInt(m[2], 10);
    if (a < 1 || b < 1 || a > b) return null;
    out.push([a, b]);
  }
  return out.length ? out : null;
}

function formatRangesFromApi(ranges: number[][]): string {
  return ranges.map(([a, b]) => `${a}-${b}`).join(", ");
}

export function Chat({
  conversationId,
  onConversationActivity,
  bootAction,
  onBootActionConsumed,
}: ChatProps) {
  const { getJob, startStream, clearStreamError } = useStreamJobs();
  const job = getJob(conversationId);
  const streamRefreshNonce = job.refreshNonce;

  const [input, setInput] = useState("");
  const [sourceType, setSourceType] = useState("pdf");
  const [url, setUrl] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [uploadNote, setUploadNote] = useState<string | null>(null);
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const [artifacts, setArtifacts] = useState<StreamArtifact[]>([]);
  const [papers, setPapers] = useState<PaperListItem[]>([]);
  const [targetPaperId, setTargetPaperId] = useState<string | null>(null);
  const [v2Tick, setV2Tick] = useState(0);
  const [clientStreamErrorHint, setClientStreamErrorHint] = useState<string | null>(null);
  const [splitRanges, setSplitRanges] = useState("");
  const [splitLabels, setSplitLabels] = useState<string[]>([]);
  const [splitBusy, setSplitBusy] = useState(false);
  const [splitNote, setSplitNote] = useState<string | null>(null);
  const [uncoveredHint, setUncoveredHint] = useState<string | null>(null);
  const autoSuggestForRef = useRef<string | null>(null);
  const suggestLoadedForRef = useRef<string | null>(null);
  const [practiceConfig, setPracticeConfig] = useState<PracticeGenerateConfig>(() => ({
    ...defaultPracticeConfig,
  }));
  const [workflowSteps, setWorkflowSteps] = useState<WorkflowStep[]>([]);
  const [structureOpen, setStructureOpen] = useState(false);
  const [practiceOpen, setPracticeOpen] = useState(false);
  const [setupOpen, setSetupOpen] = useState(false);
  const [artifactOpen, setArtifactOpen] = useState(false);
  const [splitOpen, setSplitOpen] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const chatScrollRef = useRef<HTMLDivElement>(null);
  const nearBottomRef = useRef(true);
  const lastAutoScrollMsRef = useRef(0);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const conversationIdRef = useRef(conversationId);
  const lastBootTokenRef = useRef<number>(0);

  conversationIdRef.current = conversationId;

  const busy = job.busy;
  const streaming = job.streaming;
  const statusHint = job.statusHint;
  const displayArtifacts =
    job.busy && job.artifacts.length > 0 ? job.artifacts : artifacts;

  const loadPapers = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/conversations/${conversationId}/papers`);
      if (!r.ok) return;
      const j = await r.json();
      setPapers(j.papers || []);
    } catch {
      setPapers([]);
    }
  }, [conversationId]);

  useEffect(() => {
    void loadPapers();
  }, [conversationId, streamRefreshNonce, loadPapers]);

  useEffect(() => {
    setBubbles([]);
    setArtifacts([]);
    setTargetPaperId(null);
    setV2Tick(0);
    setClientStreamErrorHint(null);
    setWorkflowSteps([]);
    setStructureOpen(false);
    setPracticeOpen(false);
    setArtifactOpen(false);
    setSplitOpen(false);
  }, [conversationId]);

  useEffect(() => {
    if (papers.length === 0) return;
    setTargetPaperId((cur) => {
      if (cur && papers.some((p) => p.id === cur)) return cur;
      return papers[0].id;
    });
  }, [papers]);

  useEffect(() => {
    if (job.streamPaperId) {
      setTargetPaperId(job.streamPaperId);
    }
  }, [job.streamPaperId]);

  useEffect(() => {
    if (!targetPaperId) {
      setPracticeConfig({ ...defaultPracticeConfig });
      return;
    }
    const p = papers.find((x) => x.id === targetPaperId);
    setPracticeConfig(mergeServerPracticeConfig(p?.last_practice_config ?? null));
  }, [targetPaperId, papers]);

  const handleStepsChange = useCallback((steps: WorkflowStep[]) => {
    setWorkflowSteps(steps);
  }, []);

  const targetPaper = papers.find((p) => p.id === targetPaperId) ?? null;
  const structureReached = structureStageReached(targetPaper, workflowSteps);
  const practiceReached = practiceStageReached(workflowSteps);
  const structureAutoRef = useRef(false);
  const practiceAutoRef = useRef(false);

  const openStructureBoard = useCallback(() => {
    setSetupOpen(false);
    setPracticeOpen(false);
    setArtifactOpen(false);
    setSplitOpen(false);
    setStructureOpen((v) => !v);
  }, []);

  const openPracticeBoard = useCallback(() => {
    setSetupOpen(false);
    setStructureOpen(false);
    setArtifactOpen(false);
    setSplitOpen(false);
    setPracticeOpen((v) => !v);
  }, []);

  const openSetupBoard = useCallback(() => {
    setStructureOpen(false);
    setPracticeOpen(false);
    setArtifactOpen(false);
    setSplitOpen(false);
    setSetupOpen((v) => !v);
  }, []);

  const openArtifactBoard = useCallback(() => {
    setSetupOpen(false);
    setStructureOpen(false);
    setPracticeOpen(false);
    setSplitOpen(false);
    setArtifactOpen((v) => !v);
  }, []);

  const openSplitBoard = useCallback(() => {
    setSetupOpen(false);
    setStructureOpen(false);
    setPracticeOpen(false);
    setArtifactOpen(false);
    setSplitOpen((v) => !v);
  }, []);

  useEffect(() => {
    structureAutoRef.current = false;
    practiceAutoRef.current = false;
    setStructureOpen(false);
    setPracticeOpen(false);
    setSetupOpen(false);
    setArtifactOpen(false);
    setSplitOpen(false);
  }, [conversationId, targetPaperId]);

  useEffect(() => {
    if (!targetPaperId) return;
    if (structureReached && !structureAutoRef.current) {
      structureAutoRef.current = true;
      if (!practiceReached) {
        setStructureOpen(false);
        setPracticeOpen(false);
      }
    }
    if (practiceReached && !practiceAutoRef.current) {
      practiceAutoRef.current = true;
      structureAutoRef.current = true;
      setPracticeOpen(false);
      setStructureOpen(false);
    }
  }, [structureReached, practiceReached, targetPaperId]);

  useEffect(() => {
    if (!bootAction || bootAction.conversationId !== conversationId) return;
    if (busy) return;
    if (bootAction.token === lastBootTokenRef.current) return;
    lastBootTokenRef.current = bootAction.token;
    setClientStreamErrorHint(null);
    const msg =
      bootAction.kind === "continue"
        ? "请根据当前材料与主流程进度继续：不要重复已成功的步骤；若结构化未确认请先引导确认；然后按需执行对齐保存、考点分析与练习生成。"
        : "请基于当前已完成的考点分析，为主要考点调用 generate_chunk_practice_pdfs_batch 或 generate_chunk_practice_pdf 生成分块练习 PDF（按考点批量、避免遗漏），并遵守界面练习生成配置。";
    const display =
      bootAction.kind === "continue" ? "（侧栏：继续主流程）" : "（侧栏：重试练习生成）";
    const fd = new FormData();
    fd.append("conversation_id", conversationId);
    fd.append("message", msg);
    fd.append("client_display", display);
    fd.append("source_type", "text");
    if (targetPaperId) fd.append("target_paper_id", targetPaperId);
    fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));
    setBubbles((b) => [
      ...b,
      {
        role: "user",
        text: display,
      },
    ]);
    startStream(conversationId, fd, {
      onComplete: () => {
        onBootActionConsumed?.();
        onConversationActivity?.();
        void loadPapers();
        setV2Tick((t) => t + 1);
        setClientStreamErrorHint(null);
      },
    });
  }, [
    bootAction,
    busy,
    conversationId,
    loadPapers,
    onBootActionConsumed,
    onConversationActivity,
    practiceConfig,
    startStream,
  ]);

  const handleRegenerateFromArtifact = useCallback(
    (art: StreamArtifact) => {
      if (busy || !targetPaperId || !art.knowledge_point_key) return;
      setClientStreamErrorHint(null);
      const kp = String(art.knowledge_point_key);
      const display = `（产物中心：按考点再生成 · ${kp.slice(0, 10)}…）`;
      const fd = new FormData();
      fd.append("conversation_id", conversationId);
      fd.append(
        "message",
        `请仅针对考点 knowledge_point_key=${kp} 调用 generate_chunk_practice_pdf（若用户还要求多考点再用批量工具），参数须与界面练习生成配置一致。`,
      );
      fd.append("client_display", display);
      fd.append("source_type", "text");
      fd.append("target_paper_id", targetPaperId);
      fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));
      setBubbles((b) => [
        ...b,
        { role: "user", text: display },
      ]);
      startStream(conversationId, fd, {
        onComplete: () => {
          onConversationActivity?.();
          void loadPapers();
          setV2Tick((t) => t + 1);
          setClientStreamErrorHint(null);
        },
      });
    },
    [
      busy,
      conversationId,
      loadPapers,
      onConversationActivity,
      practiceConfig,
      startStream,
      targetPaperId,
    ],
  );

  const applySuggestToForm = useCallback(
    (ranges: number[][], labels: string[], message?: string) => {
      setUncoveredHint(null);
      if (ranges.length > 0) {
        setSplitRanges(ranges.map(([a, b]) => `${a}-${b}`).join(", "));
        setSplitLabels(labels.length === ranges.length ? labels : []);
      } else {
        setSplitRanges("");
        setSplitLabels([]);
      }
      if (message) setSplitNote(message);
    },
    [],
  );

  const runSuggestForPaper = useCallback(
    async (paperId: string, opts?: { markNeeded?: boolean }) => {
      setSplitBusy(true);
      setSplitNote(null);
      try {
        if (opts?.markNeeded) {
          const mk = await fetch(`${API}/api/exam-papers/${paperId}/anthology-split/mark-needed`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ conversation_id: conversationId }),
          });
          const mj = await mk.json().catch(() => ({}));
          if (!mk.ok) {
            setSplitNote(typeof mj.detail === "string" ? mj.detail : "标记合订本失败");
            return;
          }
        }
        const sgg = await fetch(`${API}/api/exam-papers/${paperId}/suggest-page-ranges`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ conversation_id: conversationId }),
        });
        const body = await sgg.json().catch(() => ({}));
        if (!sgg.ok) {
          setSplitNote(typeof body.detail === "string" ? body.detail : "建议页码失败，请手填");
          applySuggestToForm([], []);
          return;
        }
        applySuggestToForm(
          (body.ranges as number[][]) || [],
          (body.labels as string[]) || [],
          (body.message as string) || undefined,
        );
        await loadPapers();
        setV2Tick((t) => t + 1);
      } catch {
        setSplitNote("网络错误，请重试。");
      } finally {
        setSplitBusy(false);
      }
    },
    [applySuggestToForm, conversationId, loadPapers],
  );

  useEffect(() => {
    const p = papers.find((x) => x.id === targetPaperId);
    const st = (p?.anthology_split_status || "none").trim() || "none";
    if (!targetPaperId || st !== "needed" || splitRanges.trim()) return;
    if (autoSuggestForRef.current === targetPaperId) return;
    autoSuggestForRef.current = targetPaperId;
    void runSuggestForPaper(targetPaperId);
  }, [papers, targetPaperId, splitRanges, runSuggestForPaper]);

  const splitTarget = useMemo(() => {
    const pdf = papers.filter((x) => (x.raw_path ?? "").trim().toLowerCase().endsWith(".pdf"));
    if (!pdf.length) return null;
    if (targetPaperId) {
      const byTarget = pdf.find((x) => x.id === targetPaperId);
      if (byTarget) return byTarget;
    }
    const sid = job.streamPaperId;
    if (sid) {
      const hit = pdf.find((x) => x.id === sid);
      if (hit) return hit;
    }
    return pdf[0] ?? null;
  }, [papers, job.streamPaperId, targetPaperId]);

  const fetchSuggestPrefill = useCallback(
    async (paperId: string) => {
      const sgg = await fetch(`${API}/api/exam-papers/${paperId}/suggest-page-ranges`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversationId }),
      });
      if (!sgg.ok) return;
      const body = (await sgg.json()) as {
        ranges?: number[][];
        labels?: string[];
        message?: string;
      };
      if (body.ranges?.length) {
        setSplitRanges(formatRangesFromApi(body.ranges));
        setSplitLabels(body.labels ?? []);
      }
      if (body.message) {
        setSplitNote(body.message);
      }
    },
    [conversationId],
  );

  useEffect(() => {
    if (!splitTarget) return;
    const st = papers.find((p) => p.id === splitTarget.id)?.anthology_split_status ?? "none";
    if (st !== "needed") return;
    if (splitRanges.trim()) return;
    if (suggestLoadedForRef.current === splitTarget.id) return;
    suggestLoadedForRef.current = splitTarget.id;
    void fetchSuggestPrefill(splitTarget.id);
  }, [splitTarget, papers, splitRanges, fetchSuggestPrefill]);

  useEffect(() => {
    if (!shouldAutoScrollToBottom(nearBottomRef.current)) return;
    const now = Date.now();
    // 流式 token 期间禁止每次 smooth 滚底（动画叠层会卡死 Chrome）。
    if (streaming) {
      if (!shouldScrollOnStreamTick(now, lastAutoScrollMsRef.current, 400)) return;
      lastAutoScrollMsRef.current = now;
      bottomRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
      return;
    }
    lastAutoScrollMsRef.current = now;
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [bubbles, streaming]);

  useEffect(() => {
    const err = job.streamError;
    if (!err) return;
    setClientStreamErrorHint(err);
    setBubbles((b) => [...b, { role: "assistant", text: err }]);
    clearStreamError(conversationId);
  }, [job.streamError, conversationId, clearStreamError]);

  const loadThread = useCallback(async (cid: string, isStale?: () => boolean) => {
    const stale = isStale ?? (() => conversationIdRef.current !== cid);
    try {
      const [mRes, aRes] = await Promise.all([
        fetch(`${API}/api/conversations/${cid}/messages`),
        fetch(`${API}/api/conversations/${cid}/artifacts`),
      ]);
      if (stale()) return;
      if (!mRes.ok) {
        setBubbles([]);
        setArtifacts([]);
        return;
      }
      const mj = await mRes.json();
      if (stale()) return;
      const next: Bubble[] = [];
      for (const msg of mj.messages || []) {
        if (msg.role === "user") {
          next.push({
            role: "user",
            text: displayUserMessageContent(String(msg.content || "")),
          });
        } else if (msg.role === "assistant") {
          next.push({
            role: "assistant",
            text: textForChatDisplay(String(msg.content || "")),
          });
        }
      }
      setBubbles(next);
      if (aRes.ok) {
        const aj = await aRes.json();
        if (stale()) return;
        setArtifacts((aj.items || []) as StreamArtifact[]);
      } else {
        setArtifacts([]);
      }
    } catch {
      if (!stale() && conversationIdRef.current === cid) {
        setBubbles([]);
        setArtifacts([]);
      }
    }
  }, []);

  useEffect(() => {
    const cid = conversationId;
    let cancelled = false;
    const stale = () => cancelled || conversationIdRef.current !== cid;
    void loadThread(cid, stale);
    return () => {
      cancelled = true;
    };
  }, [conversationId, streamRefreshNonce, loadThread]);

  /**
   * SSE 被隧道/代理掐断后，服务端 Agent 常仍在跑。
   * 本地 busy 结束后若 agent-run-active 仍为 true，继续跟跑；
   * settle 时必须 bump 结构化面板（与 startStream onComplete 对齐）。
   */
  useEffect(() => {
    const cid = conversationId;
    let cancelled = false;
    let interval: ReturnType<typeof setInterval> | undefined;
    const stale = () => cancelled || conversationIdRef.current !== cid;

    void (async () => {
      try {
        // 本地流仍占线时由 onComplete 负责；断流后 busy=false 再检查服务端。
        if (busy) return;
        const st = await fetch(`${API}/api/conversations/${cid}/agent-run-active`);
        if (!st.ok || stale()) return;
        const j = (await st.json()) as { active?: boolean };
        if (!shouldFollowServerAgentRun(!!j.active)) return;
        // 进入跟跑时拉一次；active 轮询只探活，避免反复 reloadThread 卡顿/强制滚底。
        await loadThread(cid, stale);
        interval = setInterval(() => {
          void (async () => {
            try {
              const st2 = await fetch(`${API}/api/conversations/${cid}/agent-run-active`);
              if (!st2.ok || stale()) return;
              const j2 = (await st2.json()) as { active?: boolean };
              if (stale()) return;
              if (j2.active) {
                if (shouldReloadThreadWhileAgentActive()) {
                  await loadThread(cid, stale);
                }
                return;
              }
              if (interval) clearInterval(interval);
              interval = undefined;
              const actions = actionsOnAgentRunSettled();
              if (actions.reloadThread) await loadThread(cid, stale);
              if (stale()) return;
              if (actions.reloadPapers) await loadPapers();
              if (stale()) return;
              if (actions.bumpStructuredPanel) setV2Tick((t) => t + 1);
              if (actions.notifyConversationActivity) onConversationActivity?.();
            } catch {
              /* ignore */
            }
          })();
        }, 2200);
      } catch {
        /* ignore */
      }
    })();

    return () => {
      cancelled = true;
      if (interval) clearInterval(interval);
    };
  }, [busy, conversationId, loadPapers, loadThread, onConversationActivity, streamRefreshNonce]);

  const handleRestructure = useCallback(() => {
    if (busy || !targetPaperId) return;
    setClientStreamErrorHint(null);
    const display = "（重新结构化：请运行拆题）";
    const fd = new FormData();
    fd.append("conversation_id", conversationId);
    fd.append("message", "请仅对当前目标试卷调用 structure_exam_paper 工具完成拆题，不要跳过。");
    fd.append("client_display", display);
    fd.append("source_type", "text");
    fd.append("target_paper_id", targetPaperId);
    fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));
    setBubbles((b) => [...b, { role: "user", text: display }]);
    startStream(conversationId, fd, {
      onComplete: () => {
        onConversationActivity?.();
        void loadPapers();
        setV2Tick((t) => t + 1);
        setClientStreamErrorHint(null);
      },
    });
  }, [busy, conversationId, loadPapers, onConversationActivity, practiceConfig, startStream, targetPaperId]);

  const handleRetryAnalyze = useCallback(() => {
    if (busy || !targetPaperId) return;
    setClientStreamErrorHint(null);
    const display = "（主流程重试：考点分析）";
    const fd = new FormData();
    fd.append("conversation_id", conversationId);
    fd.append(
      "message",
      "请对当前目标材料：若尚未完成 save_alignment_metadata，请先向用户确认并保存年级、科目与题型数量；在结构化结果已确认的前提下，调用 run_knowledge_analysis 完成考点分析。",
    );
    fd.append("client_display", display);
    fd.append("source_type", "text");
    fd.append("target_paper_id", targetPaperId);
    fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));
    setBubbles((b) => [...b, { role: "user", text: display }]);
    startStream(conversationId, fd, {
      onComplete: () => {
        onConversationActivity?.();
        void loadPapers();
        setV2Tick((t) => t + 1);
        setClientStreamErrorHint(null);
      },
    });
  }, [busy, conversationId, loadPapers, onConversationActivity, practiceConfig, startStream, targetPaperId]);

  const handleRetryGenerate = useCallback(() => {
    if (busy || !targetPaperId) return;
    setClientStreamErrorHint(null);
    const display = "（主流程重试：生成练习）";
    const fd = new FormData();
    fd.append("conversation_id", conversationId);
    fd.append(
      "message",
      "请基于当前已完成的考点分析，为主要考点调用 generate_chunk_practice_pdfs_batch 或 generate_chunk_practice_pdf 生成分块练习 PDF 与答案（按考点批量、避免遗漏）。",
    );
    fd.append("client_display", display);
    fd.append("source_type", "text");
    fd.append("target_paper_id", targetPaperId);
    fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));
    setBubbles((b) => [...b, { role: "user", text: display }]);
    startStream(conversationId, fd, {
      onComplete: () => {
        onConversationActivity?.();
        void loadPapers();
        setV2Tick((t) => t + 1);
        setClientStreamErrorHint(null);
      },
    });
  }, [busy, conversationId, loadPapers, onConversationActivity, practiceConfig, startStream, targetPaperId]);

  const handleRetryDownload = useCallback(() => {
    setClientStreamErrorHint(null);
    void loadThread(conversationId);
    setV2Tick((t) => t + 1);
  }, [conversationId, loadThread]);

  const handleDeleteArtifact = useCallback(
    async (art: StreamArtifact) => {
      if (!art.id) return;
      let r: Response;
      try {
        r = await fetch(
          `${API}/api/conversations/${conversationId}/artifacts/${encodeURIComponent(art.id)}`,
          { method: "DELETE" },
        );
      } catch {
        alert("删除失败，请稍后重试");
        return;
      }
      if (!r.ok) {
        alert("删除失败，请稍后重试");
        return;
      }
      const body = await r.json().catch(() => ({ ok: false }));
      if (body.ok === false) {
        alert("删除失败，请稍后重试");
        return;
      }
      await loadThread(conversationId);
    },
    [conversationId, loadThread],
  );

  const handleRetryUpload = useCallback(() => {
    setClientStreamErrorHint(null);
    fileInputRef.current?.click();
  }, []);

  const send = useCallback(async () => {
    if (busy) return;
    setClientStreamErrorHint(null);
    const requestCid = conversationId;
    const fd = new FormData();
    fd.append("conversation_id", requestCid);
    fd.append("message", input);
    fd.append("source_type", sourceType);
    if (url.trim()) fd.append("url", url.trim());
    if (filesAreMixed(files)) {
      setClientStreamErrorHint("请分开交");
      setUploadNote("请分开交");
      return;
    }
    for (const f of files) {
      fd.append("files", f);
    }
    if (targetPaperId) fd.append("target_paper_id", targetPaperId);
    fd.append("practice_generate_config", practiceConfigToJson(practiceConfig));

    const userLine =
      input.trim() ||
      (files.length
        ? `📎 上传：${files.map((f) => f.name).join("、")}`
        : url.trim()
          ? `🔗 ${url}`
          : "请开始分析");
    fd.append("client_display", userLine);
    setBubbles((b) => [...b, { role: "user", text: userLine }]);
    setInput("");
    setFiles([]);
    setUploadNote(null);
    if (fileInputRef.current) fileInputRef.current.value = "";

    startStream(requestCid, fd, {
      onComplete: () => {
        onConversationActivity?.();
        void loadPapers();
        setV2Tick((t) => t + 1);
        setClientStreamErrorHint(null);
      },
    });
  }, [
    busy,
    conversationId,
    files,
    input,
    loadPapers,
    onConversationActivity,
    practiceConfig,
    sourceType,
    startStream,
    targetPaperId,
    url,
  ]);

  return (
    <div className="flex h-full min-h-0 flex-col px-3 py-2 md:pl-2">
      <div className="flex min-h-0 flex-1 flex-col gap-2">
        <div className="flex shrink-0 flex-col gap-2">
          <WorkbenchStageDrawer
            title="主流程与材料"
            hint={
              targetPaper
                ? `${(targetPaper.display_name || "").trim() || "未命名材料"} · ${
                    workflowSteps.find((s) => s.state === "in_progress" || s.state === "pending_confirm")?.name ??
                    (workflowSteps.some((s) => s.state === "completed") ? "可查看进度" : "点开查看")
                  }`
                : workflowSteps.find((s) => s.state === "in_progress" || s.state === "pending_confirm")?.name ??
                  "点开同时看进度和材料"
            }
            open={setupOpen}
            onToggle={openSetupBoard}
          >
            <div className="flex flex-col gap-4">
              <p className="text-sm font-semibold text-slate-800">主流程</p>
              <WorkflowStepper
                conversationId={conversationId}
                paperId={targetPaperId}
                refreshKey={v2Tick}
                busy={busy}
                clientErrorHint={clientStreamErrorHint}
                onClearClientErrorHint={() => setClientStreamErrorHint(null)}
                onRetryUpload={handleRetryUpload}
                onRetryStructure={handleRestructure}
                onRetryAnalyze={handleRetryAnalyze}
                onRetryGenerate={handleRetryGenerate}
                onRetryDownload={handleRetryDownload}
                onStepsChange={handleStepsChange}
                hideTitle
              />
              <p className="text-sm font-semibold text-slate-800">当前目标材料</p>
              <MaterialSelector
                conversationId={conversationId}
                papers={papers}
                targetPaperId={targetPaperId}
                onTargetChange={setTargetPaperId}
                onPapersChanged={() => {
                  void loadPapers();
                  setV2Tick((t) => t + 1);
                }}
                hideTitle
              />
            </div>
          </WorkbenchStageDrawer>
          {(structureReached || practiceReached) && (
            <div className="flex min-h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 shadow-sm md:min-h-10 md:px-3 md:py-2">
              <span className="shrink-0 text-xs font-medium text-slate-800 md:text-sm">阶段工作</span>
              <span className="min-w-0 flex-1 truncate text-[11px] text-slate-500">
                {practiceReached ? "结构化结果 · 练习生成配置" : "结构化结果"}
              </span>
              <div className="ml-auto flex shrink-0 gap-1.5">
                {structureReached ? (
                  <button
                    type="button"
                    aria-expanded={structureOpen}
                    aria-label={`${structureOpen ? "收起" : "展开"}结构化结果`}
                    onClick={openStructureBoard}
                    className="rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800 hover:bg-slate-100 md:px-2.5 md:text-xs"
                  >
                    {structureOpen ? "结构化·查看中" : "展开结构化"}
                  </button>
                ) : null}
                {practiceReached ? (
                  <button
                    type="button"
                    aria-expanded={practiceOpen}
                    aria-label={`${practiceOpen ? "收起" : "展开"}练习生成配置`}
                    onClick={openPracticeBoard}
                    className="rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800 hover:bg-slate-100 md:px-2.5 md:text-xs"
                  >
                    {practiceOpen ? "练习配置·查看中" : "展开练习配置"}
                  </button>
                ) : null}
              </div>
            </div>
          )}
          {structureReached ? (
            <WorkbenchStageDrawer
              title="结构化结果"
              hint="确认拆题、对齐后再继续"
              open={structureOpen}
              onToggle={openStructureBoard}
              hideBar
            >
              <div className="flex flex-col gap-3">
                <AlignmentChoicePanel
                  conversationId={conversationId}
                  paperId={targetPaperId}
                  refreshKey={v2Tick}
                  busy={busy}
                  onSaved={() => setV2Tick((t) => t + 1)}
                />
                <StructuredResultPanel
                  conversationId={conversationId}
                  paperId={targetPaperId}
                  refreshKey={v2Tick}
                  onAfterSave={() => setV2Tick((t) => t + 1)}
                  onRestructure={handleRestructure}
                  busy={busy}
                  layout="board"
                />
              </div>
            </WorkbenchStageDrawer>
          ) : null}
          {practiceReached ? (
            <WorkbenchStageDrawer
              title="练习生成配置"
              hint="出练习前可改题量与题型"
              open={practiceOpen}
              onToggle={openPracticeBoard}
              fill
              hideBar
            >
              <PracticeGenerateConfigPanel
                value={practiceConfig}
                onChange={setPracticeConfig}
                disabled={busy}
                hideTitle
              />
            </WorkbenchStageDrawer>
          ) : null}
          {displayArtifacts.length > 0 ? (
            <WorkbenchStageDrawer
              title="产物中心"
              hint={`${displayArtifacts.length} 份文件`}
              open={artifactOpen}
              onToggle={openArtifactBoard}
            >
              <ArtifactCenter
                items={displayArtifacts}
                busy={busy}
                onRegenerateFromArtifact={handleRegenerateFromArtifact}
                onDeleteArtifact={handleDeleteArtifact}
                hideTitle
              />
            </WorkbenchStageDrawer>
          ) : null}
          {splitTarget ? (
            <WorkbenchStageDrawer
              title="按页拆分"
              hint={
                (splitTarget.anthology_split_status || "none") !== "none"
                  ? `合订状态 ${splitTarget.anthology_split_status}`
                  : "合订本可按页拆成多套"
              }
              open={splitOpen}
              onToggle={openSplitBoard}
            >
              <div className="text-xs text-slate-600">
          <div className="font-medium text-slate-800">
            目标材料 id：{splitTarget.id.slice(0, 8)}…
            {(splitTarget.anthology_split_status || "none") !== "none" ? (
              <span className="ml-2 font-normal text-amber-800">
                · 合订状态 {splitTarget.anthology_split_status}
              </span>
            ) : null}
          </div>
          <p className="mt-1">
            用逗号分隔多个区间，如 <span className="rounded bg-white px-1 font-mono">1-3, 5-7</span>
            （从 1 起算，闭区间）。合订本请先点「这是合订本」预填建议页码后再改、再拆分。
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={splitBusy}
              className="rounded-lg border border-violet-300 bg-violet-50 px-3 py-1 text-violet-900 hover:bg-violet-100 disabled:opacity-50"
              onClick={() =>
                void (async () => {
                  setSplitBusy(true);
                  setSplitNote(null);
                  try {
                    const r = await fetch(
                      `${API}/api/exam-papers/${splitTarget.id}/anthology-split/mark-needed`,
                      {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ conversation_id: conversationId }),
                      },
                    );
                    if (!r.ok) {
                      setSplitNote("无法标记为合订本");
                      return;
                    }
                    await fetchSuggestPrefill(splitTarget.id);
                    await loadPapers();
                    setV2Tick((t) => t + 1);
                  } finally {
                    setSplitBusy(false);
                  }
                })()
              }
            >
              这是合订本 / 需要分套
            </button>
            {(papers.find((p) => p.id === splitTarget.id)?.anthology_split_status ?? "none") ===
              "needed" && (
              <button
                type="button"
                disabled={splitBusy}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1 hover:bg-slate-50 disabled:opacity-50"
                onClick={() =>
                  void (async () => {
                    setSplitBusy(true);
                    try {
                      const r = await fetch(
                        `${API}/api/conversations/${conversationId}/papers/${splitTarget.id}/anthology-split/single-ok`,
                        { method: "POST" },
                      );
                      if (!r.ok) {
                        setSplitNote("无法切换为单套模式");
                        return;
                      }
                      await loadPapers();
                      setV2Tick((t) => t + 1);
                      setSplitNote("已按单套继续，可直接确认结构化。");
                    } finally {
                      setSplitBusy(false);
                    }
                  })()
                }
              >
                按单套继续
              </button>
            )}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={splitBusy || (splitTarget.anthology_split_status || "") === "done"}
              className="rounded-lg border border-violet-300 bg-violet-50 px-3 py-1 text-violet-950 hover:bg-violet-100 disabled:opacity-50"
              onClick={() => void runSuggestForPaper(splitTarget.id, { markNeeded: true })}
            >
              这是合订本
            </button>
            {(splitTarget.anthology_split_status || "") === "needed" ? (
              <button
                type="button"
                disabled={splitBusy}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1 text-slate-800 hover:bg-slate-100 disabled:opacity-50"
                onClick={() =>
                  void (async () => {
                    setSplitBusy(true);
                    setSplitNote(null);
                    try {
                      const res = await fetch(
                        `${API}/api/conversations/${conversationId}/papers/${splitTarget.id}/anthology-split/single-ok`,
                        { method: "POST" },
                      );
                      const j = await res.json().catch(() => ({}));
                      if (!res.ok) {
                        setSplitNote(typeof j.detail === "string" ? j.detail : "按单套继续失败");
                        return;
                      }
                      setSplitNote("已按单套继续，可确认结构化。");
                      await loadPapers();
                      setV2Tick((t) => t + 1);
                      onConversationActivity?.();
                    } catch {
                      setSplitNote("网络错误，请重试。");
                    } finally {
                      setSplitBusy(false);
                    }
                  })()
                }
              >
                按单套继续
              </button>
            ) : null}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <input
              className="min-w-[180px] flex-1 rounded-lg border border-slate-200 bg-white px-2 py-1 font-mono"
              placeholder="例：1-4, 5-10"
              value={splitRanges}
              onChange={(e) => {
                setSplitRanges(e.target.value);
                setSplitLabels([]);
              }}
              disabled={splitBusy}
            />
            <button
              type="button"
              disabled={splitBusy}
              className="rounded-lg border border-sky-300 bg-sky-50 px-3 py-1 text-sky-900 hover:bg-sky-100 disabled:opacity-50"
              onClick={() => void (async () => {
                setSplitNote(null);
                setUncoveredHint(null);
                const ranges = parsePageRanges(splitRanges);
                if (!ranges) {
                  setSplitNote("页码格式不对，请使用 起始-结束，多个用逗号分隔。");
                  return;
                }
                setSplitBusy(true);
                try {
                  const payload: {
                    conversation_id: string;
                    ranges: number[][];
                    labels?: string[];
                  } = {
                    conversation_id: conversationId,
                    ranges,
                  };
                  if (splitLabels.length === ranges.length && splitLabels.length > 0) {
                    payload.labels = splitLabels;
                  }
                  const res = await fetch(
                    `${API}/api/exam-papers/${splitTarget.id}/split-by-pages`,
                    {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify(payload),
                    },
                  );
                  const j = await res.json().catch(() => ({}));
                  if (!res.ok) {
                    const d = j.detail as unknown;
                    const msg =
                      typeof d === "string"
                        ? d
                        : Array.isArray(d)
                          ? d
                              .map((x: { msg?: string }) =>
                                typeof x === "object" && x && "msg" in x
                                  ? String((x as { msg?: string }).msg)
                                  : JSON.stringify(x),
                              )
                              .join("; ")
                          : "拆分失败";
                    setSplitNote(msg);
                    return;
                  }
                  const ids = (j.new_papers || []) as { id: string; label?: string }[];
                  const first = ids[0];
                  const idLine = ids.map((x) => `${x.label ?? "新材料"}: ${x.id.slice(0, 8)}…`).join("；");
                  const hint = String((j.uncovered_pages_hint as string) || "").trim();
                  const firstLabel = (first?.label || "").trim() || "第一套";
                  setSplitNote(
                    first
                      ? `拆分完成。已选第一套（${firstLabel}），请拆题并确认后出考点说明。新材料：${idLine}`
                      : `${j.message || "拆分完成。"} 新材料：${idLine || "（见响应）"}`,
                  );
                  setUncoveredHint(hint || null);
                  setSplitRanges("");
                  setSplitLabels([]);
                  autoSuggestForRef.current = null;
                  suggestLoadedForRef.current = null;
                  await loadPapers();
                  if (first?.id) {
                    setTargetPaperId(first.id);
                  }
                  onConversationActivity?.();
                } catch {
                  setSplitNote("网络错误，请重试。");
                } finally {
                  setSplitBusy(false);
                }
              })()}
            >
              {splitBusy ? "拆分中…" : "拆分"}
            </button>
          </div>
          {splitNote && (
            <p
              className={`mt-2 whitespace-pre-wrap ${
                splitNote.includes("请按套") ? "text-amber-900" : "text-emerald-900"
              }`}
            >
              {splitNote}
            </p>
          )}
          {uncoveredHint && (
            <p className="mt-1 whitespace-pre-wrap text-amber-900">{uncoveredHint}</p>
          )}
              </div>
            </WorkbenchStageDrawer>
          ) : null}
        </div>

        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3">
          <div
            ref={chatScrollRef}
            className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto rounded-2xl border border-slate-200/80 bg-paper/90 p-4 shadow-inner"
            onScroll={() => {
              const el = chatScrollRef.current;
              if (!el) return;
              nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
            }}
          >
        {bubbles.length === 0 && !streaming && !statusHint && (
          <div className="rounded-xl border border-dashed border-sky-200 bg-softblue/40 p-6 text-center text-slate-600">
            <p className="mb-2 text-3xl">🎯</p>
            <p className="text-sm">
              你好！我是朱老师的试卷小助手 🌿 试试上传一份试卷，或者说一下年级和科目～
            </p>
          </div>
        )}
        {bubbles.map((m, i) => (
          <div
            key={i}
            className={`max-w-[92%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
              m.role === "user"
                ? "ml-auto bg-gradient-to-br from-sky-100 to-indigo-50 text-slate-800"
                : "mr-auto border border-slate-100 bg-white text-slate-800"
            }`}
          >
            {m.role === "assistant" && (
              <span className="mr-1 text-base" aria-hidden>
                🤖
              </span>
            )}
            <span className="whitespace-pre-wrap">{m.text}</span>
          </div>
        ))}
        {(statusHint || streaming) && (
          <div className="mr-auto max-w-[92%] rounded-2xl border border-violet-100 bg-softlilac/50 px-4 py-3 text-sm text-slate-800">
            {statusHint && (
              <p className="mb-2 text-xs text-violet-700/90">{statusHint}</p>
            )}
            {streaming && (
              <>
                <span className="mr-1" aria-hidden>
                  ✍️
                </span>
                <span className="whitespace-pre-wrap">{streaming}</span>
              </>
            )}
          </div>
        )}
            <div ref={bottomRef} aria-hidden className="h-0 shrink-0" />
          </div>

          <div className="shrink-0 space-y-2 rounded-2xl border border-white/60 bg-white/80 p-3 shadow-md backdrop-blur">
        <div className="flex flex-wrap gap-2 text-xs text-slate-600">
          <label className="flex items-center gap-1">
            <span>🗂️</span>
            <select
              className="rounded-lg border border-slate-200 bg-white px-2 py-1"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
            >
              <option value="pdf">PDF</option>
              <option value="docx">Word</option>
              <option value="url">URL</option>
              <option value="text">粘贴文本</option>
            </select>
          </label>
          <label className="flex flex-1 min-w-[200px] items-center gap-1">
            <span>🔗</span>
            <input
              className="w-full rounded-lg border border-slate-200 px-2 py-1"
              placeholder="网页链接（选 URL 时）"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </label>
          <label className="flex cursor-pointer items-center gap-1 rounded-lg border border-dashed border-slate-300 bg-mist px-2 py-1 hover:bg-slate-50">
            <span>📎</span>
            <span>选择文件</span>
            <input
              ref={fileInputRef}
              type="file"
              className="hidden"
              accept=".pdf,.docx,.jpg,.jpeg,.png"
              multiple
              onChange={(e) => {
                const list = Array.from(e.target.files ?? []);
                if (filesAreMixed(list)) {
                  setClientStreamErrorHint("请分开交");
                  setUploadNote("请分开交");
                  setFiles([]);
                  if (fileInputRef.current) fileInputRef.current.value = "";
                  return;
                }
                setClientStreamErrorHint(null);
                setUploadNote(null);
                setFiles(list);
              }}
            />
          </label>
        </div>
        {files.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <span>已选：{files.map((f) => f.name).join("、")}（一份卷）</span>
            <button
              type="button"
              className="rounded-md border border-slate-300 bg-white px-2 py-0.5 text-slate-600 hover:bg-slate-50"
              onClick={() => {
                setFiles([]);
                setUploadNote(null);
                if (fileInputRef.current) fileInputRef.current.value = "";
              }}
            >
              清除
            </button>
          </div>
        )}
        {uploadNote && <p className="text-xs text-rose-700">{uploadNote}</p>}
        <div className="flex gap-2">
          <textarea
            className="min-h-[72px] flex-1 resize-y rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 placeholder:text-slate-400 focus:border-sky-300 focus:outline-none focus:ring-1 focus:ring-sky-200"
            placeholder="说点什么… 例如：这是初三数学月考，请结构化并问我题型数量 🌸"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void send();
              }
            }}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => void send()}
            className="self-end rounded-xl bg-gradient-to-br from-sky-500 to-indigo-500 px-5 py-2 text-sm font-medium text-white shadow-md transition hover:opacity-95 disabled:opacity-50"
          >
            {busy ? "⏳" : "发送 🚀"}
          </button>
        </div>
          </div>
        </div>
      </div>
    </div>
  );
}
