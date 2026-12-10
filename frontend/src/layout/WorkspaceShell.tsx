import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { Chat, type ChatBootAction } from "../components/Chat";
import { ConversationSidebar } from "../components/ConversationSidebar";
import { GovernancePage } from "../pages/GovernancePage";
import { QuestionBankPage } from "../pages/QuestionBankPage";
import { ResourceDirectoryPage } from "../pages/ResourceDirectoryPage";
import { UserGuidePage } from "../pages/UserGuidePage";
import { markGateClosed } from "../auth/gate";
import { useStreamJobs } from "../context/StreamJobsContext";

const STORAGE_KEY = "exam-agent-active-cid";
const URL_CID_PARAM = "c";

function readCidFromUrl() {
  try {
    return new URLSearchParams(window.location.search).get(URL_CID_PARAM)?.trim() || null;
  } catch {
    return null;
  }
}

function replaceUrlWithCid(cid: string) {
  const url = new URL(window.location.href);
  url.searchParams.set(URL_CID_PARAM, cid);
  window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
}

const navItem = (active: boolean) =>
  `rounded-lg px-3 py-1.5 text-sm font-medium ${active ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-100"}`;

async function logout() {
  try {
    await fetch("/api/logout", { method: "POST", credentials: "include" });
  } catch {
    /* still clear local gate */
  }
  markGateClosed();
  window.location.reload();
}

function NavBar({ generatingCount }: { generatingCount: number }) {
  return (
    <nav className="relative z-[80] flex shrink-0 flex-wrap items-center gap-1 border-b border-slate-200/80 bg-white/90 px-2 py-2">
      <NavLink className={({ isActive }) => navItem(isActive)} to="/workbench" end>
        工作台
      </NavLink>
      <NavLink className={({ isActive }) => navItem(isActive)} to="/question-bank">
        题库
      </NavLink>
      <NavLink className={({ isActive }) => navItem(isActive)} to="/resources">
        资料源
      </NavLink>
      <NavLink className={({ isActive }) => navItem(isActive)} to="/governance">
        治理
      </NavLink>
      <NavLink className={({ isActive }) => navItem(isActive)} to="/guide" end>
        操作指南
      </NavLink>
      <div className="ml-auto flex flex-wrap items-center gap-1">
        {generatingCount > 0 ? (
          <Link
            to="/workbench"
            className="rounded-lg bg-amber-100 px-3 py-1.5 text-sm font-medium text-amber-950"
          >
            后台生成中（{generatingCount}）· 可去其他页
          </Link>
        ) : null}
        <button
          type="button"
          onClick={() => void logout()}
          className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100"
        >
          退出
        </button>
      </div>
    </nav>
  );
}

export function WorkspaceShell() {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [listRefreshKey, setListRefreshKey] = useState(0);
  const [bootAction, setBootAction] = useState<ChatBootAction | null>(null);
  const { abortJob, generatingIds } = useStreamJobs();
  const loc = useLocation();
  const [listOpen, setListOpen] = useState(false);

  const bumpSidebar = useCallback(() => {
    setListRefreshKey((k) => k + 1);
  }, []);

  useEffect(() => {
    if (loc.pathname !== "/workbench") setListOpen(false);
  }, [loc.pathname]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const listRes = await fetch("/api/conversations");
        const data = await listRes.json();
        const items = (data.conversations || []) as { id: string }[];
        if (cancelled) return;

        const fromUrl = readCidFromUrl();
        if (fromUrl && items.some((c) => c.id === fromUrl)) {
          setConversationId(fromUrl);
          return;
        }

        const stored = localStorage.getItem(STORAGE_KEY);
        if (stored && items.some((c) => c.id === stored)) {
          setConversationId(stored);
          return;
        }
        if (items.length > 0) {
          setConversationId(items[0].id);
          return;
        }
        const c = await fetch("/api/conversations", { method: "POST" }).then((r) => r.json());
        if (!cancelled) setConversationId(c.conversation_id as string);
      } catch {
        if (!cancelled) setConversationId(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (conversationId) {
      localStorage.setItem(STORAGE_KEY, conversationId);
      replaceUrlWithCid(conversationId);
    }
  }, [conversationId]);

  const triggerWorkflowBoot = useCallback((id: string, kind: ChatBootAction["kind"]) => {
    setConversationId(id);
    setBootAction({ conversationId: id, kind, token: Date.now() });
  }, []);

  const handleNewChat = useCallback(async () => {
    const c = await fetch("/api/conversations", { method: "POST" }).then((r) => r.json());
    setConversationId(c.conversation_id as string);
    bumpSidebar();
  }, [bumpSidebar]);

  const handleDeleted = useCallback(
    async (deletedId: string) => {
      abortJob(deletedId);
      if (deletedId !== conversationId) return;
      const listRes = await fetch("/api/conversations");
      const data = await listRes.json();
      const items = (data.conversations || []) as { id: string }[];
      if (items.length > 0) {
        setConversationId(items[0].id);
        return;
      }
      const c = await fetch("/api/conversations", { method: "POST" }).then((r) => r.json());
      setConversationId(c.conversation_id as string);
    },
    [abortJob, conversationId],
  );

  if (!conversationId) {
    return (
      <div className="flex min-h-screen items-center justify-center text-slate-600">
        <p className="text-sm">正在加载会话…</p>
      </div>
    );
  }

  const onWorkbench = loc.pathname === "/workbench";

  return (
    <div className="flex h-[100dvh] max-h-[100dvh] overflow-hidden">
      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <div className="relative z-[80] flex shrink-0 items-center gap-1 border-b border-slate-200/80 bg-white/95 px-2 py-1">
          {onWorkbench ? (
            <button
              type="button"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200/80 bg-white text-lg md:hidden"
              onClick={() => setListOpen((o) => !o)}
              aria-expanded={listOpen}
              aria-label={listOpen ? "收起对话列表" : "展开对话列表"}
            >
              {listOpen ? "◀" : "☰"}
            </button>
          ) : null}
          <Link to="/workbench" className="px-1 text-sm font-medium text-slate-700">
            试卷考点 Agent
          </Link>
        </div>
        <NavBar generatingCount={generatingIds.length} />
        <div className="relative flex min-h-0 flex-1 overflow-hidden">
          {onWorkbench ? (
            <ConversationSidebar
              activeId={conversationId}
              refreshKey={listRefreshKey}
              generatingIds={generatingIds}
              onSelect={(id) => {
                setConversationId(id);
                setListOpen(false);
              }}
              onNewChat={handleNewChat}
              onDeleted={(id) => void handleDeleted(id)}
              onContinueWorkflow={(id) => triggerWorkflowBoot(id, "continue")}
              onRegenerateLast={(id) => triggerWorkflowBoot(id, "regenerate")}
              mobileOpen={listOpen}
              onMobileOpenChange={setListOpen}
            />
          ) : null}
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <div
            id="exam-workspace-stage"
            className={onWorkbench ? "relative flex min-h-0 flex-1 flex-col overflow-hidden" : "hidden"}
          >
            <Chat
              conversationId={conversationId}
              bootAction={bootAction}
              onBootActionConsumed={() => setBootAction(null)}
              onConversationActivity={bumpSidebar}
            />
          </div>
          <Routes>
            <Route path="/" element={<Navigate to="/workbench" replace />} />
            <Route path="/workbench" element={null} />
            <Route path="/question-bank" element={<QuestionBankPage />} />
            <Route path="/resources" element={<ResourceDirectoryPage />} />
            <Route path="/governance" element={<GovernancePage />} />
            <Route path="/guide" element={<UserGuidePage />} />
            <Route path="*" element={<Navigate to="/workbench" replace />} />
          </Routes>
          </div>
        </div>
      </main>
    </div>
  );
}
