import type { Run } from "../api/client";

export const ACTIVE_RUN_STATUSES = new Set(["pending", "running"]);

export function partitionActiveRuns(runs: Run[]): {
  active: Run[];
  rest: Run[];
} {
  const active: Run[] = [];
  const rest: Run[] = [];
  for (const r of runs) {
    if (ACTIVE_RUN_STATUSES.has(r.status)) active.push(r);
    else rest.push(r);
  }
  active.sort(
    (a, b) =>
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  );
  rest.sort(
    (a, b) =>
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
  );
  return { active, rest };
}
