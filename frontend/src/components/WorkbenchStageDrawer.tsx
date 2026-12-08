import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

export const WORKSPACE_STAGE_HOST_ID = "exam-workspace-stage";

type Props = {
  title: string;
  hint?: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
  /** 铺满工作台内容区；默认是居中纸卡 */
  fill?: boolean;
  /** 只出弹窗，短条由外层自己排 */
  hideBar?: boolean;
  /** 不弹窗，短条下方就地展开 */
  inline?: boolean;
};

function stageHost(): HTMLElement | null {
  if (typeof document === "undefined") return null;
  return document.getElementById(WORKSPACE_STAGE_HOST_ID) ?? document.body;
}

export function WorkbenchStageDrawer({
  title,
  hint,
  open,
  onToggle,
  children,
  fill = false,
  hideBar = false,
  inline = false,
}: Props) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onToggle();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onToggle]);

  const bar = (
    <div className="flex min-h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 shadow-sm md:min-h-10 md:px-3 md:py-2">
      <span className="text-xs font-medium text-slate-800 md:text-sm">{title}</span>
      {hint ? <span className="min-w-0 truncate text-[11px] text-slate-500">{hint}</span> : null}
      <button
        type="button"
        aria-expanded={open}
        aria-label={`${open ? "收起" : "展开"}${title}`}
        onClick={onToggle}
        className="ml-auto shrink-0 rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800 hover:bg-slate-100 md:px-2.5 md:text-xs"
      >
        {open ? (inline ? "收起" : "查看中") : "展开"}
      </button>
    </div>
  );

  if (inline) {
    return (
      <section className="min-w-0 shrink-0">
        {bar}
        {open ? (
          <div className="mt-1 max-h-[min(40vh,22rem)] overflow-y-auto overscroll-contain rounded-lg border border-slate-200 bg-white p-3 text-xs">
            {children}
          </div>
        ) : null}
      </section>
    );
  }

  const host = open ? stageHost() : null;
  const board =
    open && host
      ? createPortal(
          <div
            className={
              fill
                ? "absolute inset-0 z-40 flex"
                : "absolute inset-0 z-40 flex items-end justify-center p-0 sm:items-center sm:p-4"
            }
          >
            {fill ? null : (
              <button
                type="button"
                className="absolute inset-0 bg-slate-900/45"
                aria-label={`关闭${title}`}
                onClick={onToggle}
              />
            )}
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby={`board-title-${title}`}
              className={
                fill
                  ? "relative z-10 flex h-full min-h-0 w-full flex-col bg-paper"
                  : "relative z-10 flex h-[min(96dvh,100%)] w-full max-w-3xl flex-col rounded-t-2xl border border-amber-100/80 bg-paper shadow-2xl sm:h-[min(88vh,52rem)] sm:rounded-2xl"
              }
            >
              <header className="flex shrink-0 items-center gap-2 border-b border-amber-100/90 bg-[#f3eee3] px-2 py-2 sm:px-3">
                <button
                  type="button"
                  onClick={onToggle}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 md:text-sm"
                >
                  关闭
                </button>
                <h2
                  id={`board-title-${title}`}
                  className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-800 md:text-base"
                >
                  {title}
                </h2>
              </header>
              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-3 md:p-4">{children}</div>
            </div>
          </div>,
          host,
        )
      : null;

  if (hideBar) return board;

  return (
    <section className="min-w-0 flex-1">
      {bar}
      {board}
    </section>
  );
}
