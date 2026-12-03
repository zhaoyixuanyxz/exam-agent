/** 老师产品科目锁定：数理化生四门。 */
export const TEACHER_SUBJECTS = ["数学", "物理", "化学", "生物"] as const;

export type TeacherSubject = (typeof TEACHER_SUBJECTS)[number];

export function isTeacherSubject(v: string | null | undefined): v is TeacherSubject {
  return !!v && (TEACHER_SUBJECTS as readonly string[]).includes(v);
}
