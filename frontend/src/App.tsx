import { useState } from "react";
import { BrowserRouter } from "react-router-dom";

import { isGateOpen } from "./auth/gate";
import { WorkspaceShell } from "./layout/WorkspaceShell";
import { LoginPage } from "./pages/LoginPage";
import { StreamJobsProvider } from "./context/StreamJobsContext";

export default function App() {
  const [gated, setGated] = useState(() => isGateOpen());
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