/** 流式 UI 刷新节流：可见页也必须节流，否则隧道攒包后一帧内几百次 setState + 滚底会卡死。 */
export function streamFlushIntervalMs(opts: { hidden?: boolean; coarsePointer?: boolean } = {}): number {
  if (opts.hidden) return 2500;
  if (opts.coarsePointer) return 900;
  return 400;
}

export function shouldPaintStreamTokens(coarsePointer: boolean): boolean {
  return !coarsePointer;
}

export function shouldFlushStreamUi(
  nowMs: number,
  lastFlushMs: number,
  opts: {
    force?: boolean;
    hidden?: boolean;
    coarsePointer?: boolean;
    visibleIntervalMs?: number;
    hiddenIntervalMs?: number;
  } = {},
): boolean {
  if (opts.force) return true;
  if (opts.visibleIntervalMs != null || opts.hiddenIntervalMs != null) {
    const visibleMs = opts.visibleIntervalMs ?? 150;
    const hiddenMs = opts.hiddenIntervalMs ?? 2000;
    const interval = opts.hidden ? hiddenMs : visibleMs;
    return nowMs - lastFlushMs >= interval;
  }
  return nowMs - lastFlushMs >= streamFlushIntervalMs(opts);
}

/** 流式展示只保留尾部，避免练习 JSON 把 DOM 撑到主线程卡死。 */
export function clipStreamingDisplay(text: string, maxChars = 8000): string {
  if (!text || text.length <= maxChars) return text;
  return `…\n${text.slice(-maxChars)}`;
}
