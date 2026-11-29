import type { StressApplication, StressTest } from "./api";

// AL-23 / US-241: helpers for the rate-shock page.
// The repayment and DTI figures come from the backend (POST /stress-test, which uses the shared
// calculation module). Nothing is calculated here: this file only picks figures out of the response.

export const SHOCKS_BPS = [100, 200, 300] as const;
export type ShockBps = (typeof SHOCKS_BPS)[number];

export interface StressRow {
  id: string;
  reference: string;
  borrower: string;
  status: string;
  before: StressApplication["results"][number];
  after: StressApplication["results"][number];
  newlyBreaching: boolean; // within the limit now, over it after the shock
}

/** One table row per application, now (+0) against the chosen shock. */
export function rowsFor(
  data: StressTest,
  bps: number,
  names: ReadonlyMap<string, { borrower: string; reference: string }>,
): StressRow[] {
  const rows: StressRow[] = [];
  for (const a of data.applications) {
    const before = a.results.find((r) => r.shockBps === 0);
    const after = a.results.find((r) => r.shockBps === bps);
    if (!before || !after) continue;
    const who = names.get(a.applicationId);
    rows.push({
      id: a.applicationId,
      reference: who?.reference ?? a.applicationId,
      borrower: who?.borrower ?? a.applicationId,
      status: a.status,
      before,
      after,
      newlyBreaching: !before.breach && after.breach,
    });
  }
  // Highest DTI at the chosen shock first; applications without a DTI last.
  return rows.sort((x, y) => (y.after.dti ?? -1) - (x.after.dti ?? -1));
}
