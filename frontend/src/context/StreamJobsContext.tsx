import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import {
  isStreamTokenLine,
  shouldFlushStreamUi,
  shouldYieldStreamSlice,
} from "../utils/streamUiThrottle";

function yieldToBrowser(): Promise<void> {
  const sched = (globalThis as { scheduler?: { yield?: () => Promise<void> } }).scheduler;
  if (sched && typeof sched.yield === "function") return sched.yield();
  return new Promise((resolve) => setTimeout(resolve, 0));
}

const API = "";

export type StreamArtifact = {
  kind: string;
  name: string;
  path: string;
  url?: string;
  knowledge_point_key?: string | null;
  id?: string;
  category?: string;
  paper_id?: string;
  paper_display_name?: string | null;
  created_at?: string | null;
  source_tool?: string | null;
  config_snapshot?: Record<string, unknown> | null;
  output_mode?: string | null;
};

type JobSnapshot = {
  busy: boolean;
  streaming: string;
  statusHint: string;
  artifacts: StreamArtifact[];
  refreshNonce: number;
  streamError: string | null;
  /** 最近一次流式轮次 meta 中的 paper_id（用于按页拆分等） */
  streamPaperId: string | null;
};

function emptyJob(): JobSnapshot {
  return {
    busy: false,
    streaming: "",
    statusHint: "",
    artifacts: [],
    refreshNonce: 0,
    streamError: null,
    streamPaperId: null,
  };
}

function isAbortError(e: unknown): boolean {
  return (
    (e instanceof DOMException && e.name === "AbortError") ||
    (e instanceof Error && e.name === "AbortError")
  );
}

type StartStreamHooks = {
  onComplete: () => void;
};

type StreamJobsContextValue = {
  getJob: (conversationId: string) => JobSnapshot;
  generatingIds: string[];
  startStream: (conversationId: string, formData: FormData, hooks: StartStreamHooks) => void;
  abortJob: (conversationId: string) => void;
  clearStreamError: (conversationId: string) => void;
};

const StreamJobsContext = createContext<StreamJobsContextValue | null>(null);

export function StreamJobsProvider({ children }: { children: ReactNode }) {
  const [jobs, setJobs] = useState<Record<string, JobSnapshot>>({});
  const controllersRef = useRef<Map<string, AbortController>>(new Map());

  const getJob = useCallback(
    (conversationId: string): JobSnapshot => jobs[conversationId] ?? emptyJob(),
    [jobs],
  );

  const generatingIds = useMemo(
    () => Object.keys(jobs).filter((id) => jobs[id]?.busy),
    [jobs],
  );

  const abortJob = useCallback((conversationId: string) => {
    controllersRef.current.get(conversationId)?.abort();
    controllersRef.current.delete(conversationId);
    setJobs((prev) => {
      const cur = prev[conversationId];
      if (!cur) return prev;
      return {
        ...prev,
        [conversationId]: {
          ...cur,
          busy: false,
          streaming: "",
          statusHint: "",
        },
      };
    });
  }, []);

  const clearStreamError = useCallback((conversationId: string) => {
    setJobs((prev) => {
      const cur = prev[conversationId];
      if (!cur || !cur.streamError) return prev;
      return {
        ...prev,
        [conversationId]: { ...cur, streamError: null },
      };
    });
  }, []);

  const startStream = useCallback(
    (conversationId: string, formData: FormData, hooks: StartStreamHooks) => {
      controllersRef.current.get(conversationId)?.abort();
      const ac = new AbortController();
      controllersRef.current.set(conversationId, ac);
      const { signal } = ac;

      setJobs((prev) => ({
        ...prev,
        [conversationId]: {
          ...(prev[conversationId] ?? emptyJob()),
          busy: true,
          streaming: "",
          statusHint: "",
          artifacts: [],
          streamError: null,
          streamPaperId: null,
        },
      }));

      (async () => {
        let failed = false;
        let lastUiFlush = 0;
        let pendingStatus = "正在生成，页面可继续点；完成后回工作台看结果";
        let sawPaperId: string | null = null;
        const waitHint = "正在生成，页面可继续点；完成后回工作台看结果";
        const flushStatus = (force = false) => {
          const hidden =
            typeof document !== "undefined" && typeof document.hidden === "boolean"
              ? document.hidden
              : false;
          const now = Date.now();
          if (!shouldFlushStreamUi(now, lastUiFlush, { force, hidden })) return;
          lastUiFlush = now;
          const status = pendingStatus || waitHint;
          setJobs((prev) => {
            const cur = prev[conversationId] ?? emptyJob();
            if (!cur.busy) return prev;
            if (cur.statusHint === status && cur.streaming === "") return prev;
            return {
              ...prev,
              [conversationId]: {
                ...cur,
                statusHint: status,
                streaming: "",
              },
            };
          });
        };
        try {
          const res = await fetch(`${API}/api/chat/stream`, {
            method: "POST",
            body: formData,
            signal,
          });
          if (!res.ok) {
            throw new Error(`请求失败 (${res.status})`);
          }
          const reader = res.body?.getReader();
          const dec = new TextDecoder();
          let buf = "";
          if (!reader) throw new Error("无响应流");
          flushStatus(true);
          while (true) {
            const { done, value } = await reader.read();
            if (signal.aborted) break;
            if (done) break;
            buf += dec.decode(value, { stream: true });
            const parts = buf.split("\n\n");
            buf = parts.pop() || "";
            let sliceStart = performance.now();
            for (const block of parts) {
              if (signal.aborted) break;
              const line = block.startsWith("data: ") ? block.slice(6) : block;
              if (!line.trim()) continue;
              if (isStreamTokenLine(line)) {
                if (shouldYieldStreamSlice(sliceStart, performance.now())) {
                  await yieldToBrowser();
                  sliceStart = performance.now();
                }
                continue;
              }
              let ev: { event?: string; data?: Record<string, unknown> };
              try {
                ev = JSON.parse(line);
              } catch {
                continue;
              }
              if (ev.event === "meta" && ev.data?.paper_id != null) {
                const pid = String(ev.data.paper_id);
                if (pid !== sawPaperId) {
                  sawPaperId = pid;
                  setJobs((prev) => {
                    const cur = prev[conversationId] ?? emptyJob();
                    if (!cur.busy) return prev;
                    return {
                      ...prev,
                      [conversationId]: { ...cur, streamPaperId: pid },
                    };
                  });
                }
              }
              if (ev.event === "status" && ev.data?.message) {
                pendingStatus = String(ev.data.message);
                flushStatus(false);
              }
              if (ev.event === "artifacts" && ev.data?.items) {
                setJobs((prev) => {
                  const cur = prev[conversationId] ?? emptyJob();
                  if (!cur.busy) return prev;
                  return {
                    ...prev,
                    [conversationId]: {
                      ...cur,
                      artifacts: ev.data!.items as StreamArtifact[],
                    },
                  };
                });
              }
              if (ev.event === "error" && ev.data?.message) {
                pendingStatus = String(ev.data.message);
                flushStatus(true);
              }
              if (shouldYieldStreamSlice(sliceStart, performance.now())) {
                await yieldToBrowser();
                sliceStart = performance.now();
              }
            }
            await yieldToBrowser();
          }
        } catch (e) {
          if (!signal.aborted && !isAbortError(e)) {
            failed = true;
            const msg = e instanceof Error ? e.message : String(e);
            setJobs((prev) => {
              const cur = prev[conversationId] ?? emptyJob();
              return {
                ...prev,
                [conversationId]: {
                  ...cur,
                  busy: false,
                  streaming: "",
                  statusHint: "",
                  streamError: `请求失败：${msg}`,
                },
              };
            });
          }
        } finally {
          controllersRef.current.delete(conversationId);
          if (failed) return;
          if (signal.aborted) {
            setJobs((prev) => {
              const cur = prev[conversationId] ?? emptyJob();
              return {
                ...prev,
                [conversationId]: {
                  ...cur,
                  busy: false,
                  streaming: "",
                  statusHint: "",
                },
              };
            });
            return;
          }
          setJobs((prev) => {
            const cur = prev[conversationId] ?? emptyJob();
            return {
              ...prev,
              [conversationId]: {
                ...cur,
                busy: false,
                streaming: "",
                statusHint: "",
                refreshNonce: cur.refreshNonce + 1,
              },
            };
          });
          hooks.onComplete();
        }
      })();
    },
    [],
  );

  const value = useMemo(
    () => ({
      getJob,
      generatingIds,
      startStream,
      abortJob,
      clearStreamError,
    }),
    [getJob, generatingIds, startStream, abortJob, clearStreamError],
  );

  return <StreamJobsContext.Provider value={value}>{children}</StreamJobsContext.Provider>;
}

export function useStreamJobs(): StreamJobsContextValue {
  const ctx = useContext(StreamJobsContext);
  if (!ctx) throw new Error("useStreamJobs must be used within StreamJobsProvider");
  return ctx;
}
