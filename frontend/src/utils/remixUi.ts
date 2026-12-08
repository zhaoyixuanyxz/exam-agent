export type RemixAction = "similar" | "explainer" | "practice" | "none";

export function remixActionForItem(item: {
  kind: string;
  group_knowledge_point_key?: string | null;
  paper_knowledge_point_keys?: string[];
  question_knowledge_point_keys?: string[];
}): RemixAction {
  if (item.kind === "structured_question") {
    return (item.question_knowledge_point_keys || []).length > 0 ? "similar" : "none";
  }
  if (item.kind === "knowledge_explainer") {
    return (item.paper_knowledge_point_keys || []).length > 0 ? "explainer" : "none";
  }
  if (item.kind === "practice_questions") {
    return item.group_knowledge_point_key ? "practice" : "none";
  }
  return "none";
}

export function similarApproachHint(hasApproach: boolean): string {
  return hasApproach ? "将按解析里的思路复刻" : "本题没有解析，将按考点出相似题";
}