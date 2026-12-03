/**
 * SSE 可能被代理/隧道提前断开，但服务端 Agent 仍在跑。
 * 结构化面板只靠 refreshKey（v2Tick）重载；跟跑结束时必须 bump。
 */

export function shouldFollowServerAgentRun(serverActive: boolean): boolean {
  return serverActive === true;
}

export type AgentRunSettleActions = {
  reloadThread: boolean;
  reloadPapers: boolean;
  bumpStructuredPanel: boolean;
  notifyConversationActivity: boolean;
};

/**
 * 服务端 agent-run 从 active → inactive 时，前端必须执行的收尾
 * （与 Chat startStream onComplete 对齐，且必须含结构化面板刷新）。
 */
export function actionsOnAgentRunSettled(): AgentRunSettleActions {
  return {
    reloadThread: true,
    reloadPapers: true,
    bumpStructuredPanel: true,
    notifyConversationActivity: true,
  };
}
