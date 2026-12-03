export const defaultBankKind = "structured_question" as const;

export const BANK_KIND_OPTIONS = [
  { value: "structured_question", label: "题目" },
  { value: "knowledge_explainer", label: "考点说明" },
  { value: "practice_questions", label: "练习题" },
  { value: "practice_answers", label: "答案" },
] as const;

export type BankKind = (typeof BANK_KIND_OPTIONS)[number]["value"];