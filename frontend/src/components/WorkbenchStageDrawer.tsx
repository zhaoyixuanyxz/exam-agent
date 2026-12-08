import type { ReactNode } from "react";

type Props = {
  title: string;
  hint?: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
};

export function WorkbenchStageDrawer({ title, hint, open, onToggle, children }: Props) {
  return (
    <section className="flex min-h-0 flex-col">
      <div className="flex min-h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 shadow-sm md:min-h-10 md:px-3 md:py-2">
        <span className="text-xs font-medium text-slate-800 md:text-sm">{title}</span>
        {hint ? (
          <span className="min-w-0 truncate text-[11px] text-slate-500">{hint}</span>
        ) : null}
        <button
          type="button"
          aria-expanded={open}
          aria-label={`${open ? "收起" : "展开"}${title}`}
          onClick={onToggle}
          className="ml-auto shrink-0 rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800 hover:bg-slate-100 md:px-2.5 md:text-xs"
        >
          {open ? "收起" : "展开"}
        </button>
      </div>
      {open ? (
        <div className="relative z-10 mt-2 flex min-h-0 flex-1 flex-col overflow-hidden">
          {children}
        </div>
      ) : null}
    </section>
  );
}
