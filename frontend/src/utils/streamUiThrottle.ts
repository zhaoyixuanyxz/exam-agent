/** 流式 UI 刷新节流：可见页也必须节流，否则隧道攒包后一帧内几百次 setState + 滚底会卡死。 */
export function shouldFlushStreamUi(
  nowMs: number,
  lastFlushMs: number,
  opts: { force?: boolean; hidden?: boolean; visibleIntervalMs?: number; hiddenIntervalMs?: number } = {},
): boolean {
  if (opts.force) return true;
  const visibleMs = opts.visibleIntervalMs ?? 150;
  const hiddenMs = opts.hiddenIntervalMs ?? 2000;
  const interval = opts.hidden ? hiddenMs : visibleMs;
  return nowMs - lastFlushMs >= interval;
}

/** 流式展示只保留尾部，避免练习 JSON 把 DOM 撑到主线程卡死。 */
export function clipStreamingDisplay(text: string, maxChars = 8000): string {
  if (!text || text.length <= maxChars) return text;
  return `…\n${text.slice(-maxChars)}`;
}
