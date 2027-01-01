import { API_URL } from "../chat";

export type Problem = {
  semester: number;
  course: string;
  missing_one_of: string[];
  catalog_text: string | null;
  catalog_url: string | null;
};

export type CheckResult = { ok: boolean; problems: Problem[] };

export async function checkPlan(semesters: string[][], completed: string[]): Promise<CheckResult> {
  const resp = await fetch(`${API_URL}/plans/check`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ semesters, completed }),
  });
  if (!resp.ok) throw new Error(`plan check failed (${resp.status})`);
  return resp.json();
}

export type SharedPlan = { semesters: string[][]; completed: string[] };

/** Store the plan on the backend; returns the id for a shareable /plan?id= link. */
export async function sharePlan(plan: SharedPlan): Promise<string> {
  const resp = await fetch(`${API_URL}/plans`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(plan),
  });
  if (!resp.ok) throw new Error(`sharing failed (${resp.status})`);
  return (await resp.json()).id;
}

export async function loadPlan(id: string): Promise<SharedPlan> {
  const resp = await fetch(`${API_URL}/plans/${encodeURIComponent(id)}`);
  if (resp.status === 404) throw new Error("that shared plan doesn't exist");
  if (!resp.ok) throw new Error(`loading the shared plan failed (${resp.status})`);
  return resp.json();
}

/** "csci  1133" or "csci1133" → "CSCI 1133", matching how the backend names
 * courses so problems line up with their chips. */
export function tidyCode(raw: string): string {
  const code = raw.trim().toUpperCase().replace(/\s+/g, " ");
  return code.includes(" ") ? code : code.replace(/^([A-Z]+)(\d)/, "$1 $2");
}

/** Move one course to the end of another semester (same semester is a no-op). */
export function moveCourse(semesters: string[][], from: number, index: number, to: number): string[][] {
  if (from === to) return semesters;
  const next = semesters.map((s) => [...s]);
  const [course] = next[from].splice(index, 1);
  next[to].push(course);
  return next;
}
