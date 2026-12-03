import katex from "katex";
import "katex/dist/katex.min.css";

import { segmentStemMath } from "../utils/mathStem";

type Props = {
  text: string;
  className?: string;
  /** 列表摘要可截断；详情传 false */
  clamp?: boolean;
};

function renderMath(tex: string, displayMode: boolean): string {
  try {
    return katex.renderToString(tex, {
      throwOnError: false,
      displayMode,
      strict: "ignore",
    });
  } catch {
    return tex;
  }
}

/** 题干：混排中文 + LaTeX，前端 KaTeX 渲染（不再露出 $ \\sqrt 生码）。 */
export function MathText({ text, className, clamp }: Props) {
  if (!text?.trim()) {
    return <span className={className}>—</span>;
  }
  const segs = segmentStemMath(text);
  return (
    <span className={`${clamp ? "line-clamp-2" : ""} ${className ?? ""}`.trim()}>
      {segs.map((s, i) => {
        if (s.kind === "text") {
          return (
            <span key={i} className={clamp ? undefined : "whitespace-pre-wrap"}>
              {s.value}
            </span>
          );
        }
        const html = renderMath(s.value, s.kind === "display");
        return (
          <span
            key={i}
            className={s.kind === "display" ? "my-1 block overflow-x-auto" : "inline"}
            dangerouslySetInnerHTML={{ __html: html }}
          />
        );
      })}
    </span>
  );
}
