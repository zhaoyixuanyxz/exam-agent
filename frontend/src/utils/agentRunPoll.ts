/**
 * agent-run 跟跑轮询：active 期间只探活，不要每票重载整段 thread
 * （重载会触发气泡替换 + 强制滚底，造成卡顿与「一拉就下去」）。
 * 收尾仍由 actionsOnAgentRunSettled 决定是否 reloadThread。
 */
export function shouldReloadThreadWhileAgentActive(): boolean {
  return false;
}
