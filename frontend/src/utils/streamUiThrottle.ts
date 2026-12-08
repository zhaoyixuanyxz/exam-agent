/** 流式 UI：等待生成时不得把 token 画进 React，否则主线程卡死会弹出 Chrome「页面无响应」。 */

export function streamFlushIntervalMs(opts: { hidden?: boolean; coarsePointer?: boolean } = {}): number {
  if (opts.hidden) return 4000;
  if (opts.coarsePointer) return 2500;
  return 2000;
}

/** 电脑和手机都不把模型吐字刷进 DOM。 */
export function shouldPaintStreamTokens(_coarsePointer?: boolean): boolean {
  return false;
}

export function isStreamTokenLine(line: string): boolean {
  return line.includes('"event":"token"');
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

/** 流式展示只保留尾部；默认不再用于等待中的气泡。 */
export function clipStreamingDisplay(text: string, maxChars = 8000): string {
  if (!text || text.length <= maxChars) return text;
  return `…\n${text.slice(-maxChars)}`;
}

const SYNC_SLICE_MS = 6;

export function shouldYieldStreamSlice(startedAtMs: number, nowMs: number, sliceMs = SYNC_SLICE_MS): boolean {
  return nowMs - startedAtMs >= sliceMs;
}
