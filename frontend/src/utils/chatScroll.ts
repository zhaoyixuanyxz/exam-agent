/** 仅当老师已在底部附近时才自动滚底，避免生成过程中打断上翻阅读。 */
export function shouldAutoScrollToBottom(isNearBottom: boolean): boolean {
  return isNearBottom === true;
}

/** 流式过程中禁止对每次 token 都 smooth 滚底（会叠动画卡死主线程）。 */
export function shouldScrollOnStreamTick(
  nowMs: number,
  lastScrollMs: number,
  intervalMs = 400,
): boolean {
  return nowMs - lastScrollMs >= intervalMs;
}
