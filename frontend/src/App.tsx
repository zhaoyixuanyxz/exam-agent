import { useEffect, useState } from "react";
import { BrowserRouter } from "react-router-dom";

import { isGateOpen, markGateClosed, markGateOpen } from "./auth/gate";
import { WorkspaceShell } from "./layout/WorkspaceShell";
import { LoginPage } from "./pages/LoginPage";
import { StreamJobsProvider } from "./context/StreamJobsContext";

export default function App() {
  const [gated, setGated] = useState(() => isGateOpen());

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await fetch("/api/session", { credentials: "include" });
        if (cancelled) return;
        if (r.status === 200) {
          markGateOpen();
          setGated(true);
        } else if (r.status === 401) {
          markGateClosed();
          setGated(false);
        }
      } catch {
        if (!cancelled) {
          markGateClosed();
          setGated(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!gated) {
    return <LoginPage onSuccess={() => setGated(true)} />;
  }
  return (
    <BrowserRouter>
      <StreamJobsProvider>
        <WorkspaceShell />
      </StreamJobsProvider>
    </BrowserRouter>
  );
}