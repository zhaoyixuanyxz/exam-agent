export const UNREAD_HINT = "原文暂未能读取，请打开官网";

export const EDU_POLICY_PAGE_INTRO =
  "本页只链教育部教材局、人民教育出版社、北京市教委公开栏目；近一年；人教版初高中数理化生、且与课标/用书/命题尺子相关。下面三句是根据官网正文由模型归纳的备课提示，不是官方解读；以「打开原文」为准。";

export const HINT_LABELS = ["考查什么变了", "哪类题会变多 / 变少", "辅导上多练什么（对人教版初高中数理化生）"] as const;

export const SOURCE_DEGRADED = "官网暂不可达，显示上次成功结果";

export const EMPTY_LIST_NOTE = "近一年暂无符合筛选的条目，可直接打开下方官方栏目。";

export type HintFields = {
  hints_status: string;
  exam_shift: string | null;
  item_mix: string | null;
  tutoring_focus: string | null;
};

export function hintLines(item: HintFields): [string, string, string] {
  if (item.hints_status === "unread") {
    return [UNREAD_HINT, UNREAD_HINT, UNREAD_HINT];
  }
  return [
    item.exam_shift?.trim() || UNREAD_HINT,
    item.item_mix?.trim() || UNREAD_HINT,
    item.tutoring_focus?.trim() || UNREAD_HINT,
  ];
}