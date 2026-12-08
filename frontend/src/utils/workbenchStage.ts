export type StageStep = { key: string; state: string };

export function structureStageReached(
  paper: { structured_confirm_status?: string } | null | undefined,
  steps: StageStep[],
): boolean {
  if (!paper) return false;
  const st = String(paper.structured_confirm_status || "none");
  if (st === "pending" || st === "confirmed") return true;
  const step = steps.find((s) => s.key === "structure");
  return Boolean(step && step.state !== "not_started");
}

export function practiceStageReached(steps: StageStep[]): boolean {
  const analyze = steps.find((s) => s.key === "analyze");
  const generate = steps.find((s) => s.key === "generate");
  if (analyze && analyze.state !== "not_started") return true;
  if (generate && generate.state !== "not_started") return true;
  return false;
}
