import type { Application, Status } from "./types";

// AL-23 / US-241: interest-rate shock simulator.
//
// The repayment and DTI formulas below are a COPY of the shared calculation module
// (ai/calc/metrics.py: MortgageCalculator.monthly_repayment, .dti, and compute_metrics with
// rate_shock_bps). The numbers in RATE_LIMITS are copied from ai/calc/config.py (Limits).
// If the module changes, change them here too. Nothing in this file reads or writes Firestore:
// it only turns the applications it is given into a what-if table, so stored data is never touched.

export const RATE_LIMITS = {
  baseApr: 0.04, // Limits.base_apr
  stressBuffer: 0.02, // Limits.stress_buffer
  maxDti: 0.4, // Limits.max_dti
} as const;

export const SHOCKS_BPS = [100, 200, 300] as const;
export type ShockBps = (typeof SHOCKS_BPS)[number];

// Applications that can still be affected by a rate change: not declined, closed or funded.
export const ACTIVE_STATUSES: Status[] = ["applied", "ai_deliberated", "conditionally_approved", "underwriter_approved"];

// Python's round(x, n) on a float: round to n decimals.
const round = (x: number, n: number) => Number(x.toFixed(n));

/** ai/calc/metrics.py: MortgageCalculator.monthly_repayment (annuity, rounded to cents). */
export function monthlyRepayment(principal: number, rate: number, years: number): number {
  const n = years * 12;
  const r = rate / 12;
  if (r === 0) return round(principal / n, 2);
  return round((principal * r) / (1 - (1 + r) ** -n), 2);
}

/** ai/calc/metrics.py: MortgageCalculator.dti, a fraction rounded to 4 decimals; null when income is 0. */
export function dti(monthlyDebts: number, repayment: number, income: number): number | null {
  if (income === 0) return null;
  return round((monthlyDebts + repayment) / (income / 12), 4);
}

export interface Scenario {
  repayment: number;
  dti: number | null;
  stressedDti: number | null;
  breaches: boolean; // DTI above the limit
}

/** One application under a rate shock of `bps` basis points (0 = today's rate). */
export function simulate(
  input: { loanAmount: number; years: number; income: number; monthlyDebts: number },
  bps: number,
): Scenario {
  const rate = RATE_LIMITS.baseApr + bps / 10_000;
  const repayment = monthlyRepayment(input.loanAmount, rate, input.years);
  const stressed = monthlyRepayment(input.loanAmount, rate + RATE_LIMITS.stressBuffer, input.years);
  const d = dti(input.monthlyDebts, repayment, input.income);
  return {
    repayment,
    dti: d,
    stressedDti: dti(input.monthlyDebts, stressed, input.income),
    breaches: d !== null && d > RATE_LIMITS.maxDti,
  };
}

export interface SimRow {
  id: string;
  reference: string;
  borrower: string;
  status: Status;
  before: Scenario;
  after: Scenario;
  newlyBreaching: boolean; // within the limit before, over it after
}

export interface Simulation {
  bps: number;
  rows: SimRow[];
  skipped: number; // active applications without the figures needed
  breachingBefore: number;
  breachingAfter: number;
}

/** What-if for one shock level over the active applications. Pure: the input is never modified. */
export function runSimulation(apps: readonly Application[], bps: number): Simulation {
  const rows: SimRow[] = [];
  let skipped = 0;
  for (const a of apps) {
    if (!ACTIVE_STATUSES.includes(a.status)) continue;
    const f = a.financials;
    if (!f || f.loanAmount == null || f.termYears == null || f.grossAnnualIncome == null || f.termYears <= 0) {
      skipped++;
      continue;
    }
    const input = {
      loanAmount: f.loanAmount,
      years: f.termYears,
      income: f.grossAnnualIncome,
      monthlyDebts: f.monthlyDebts ?? 0,
    };
    const before = simulate(input, 0);
    const after = simulate(input, bps);
    rows.push({
      id: a.id,
      reference: a.reference ?? a.id,
      borrower: a.borrowerName,
      status: a.status,
      before,
      after,
      newlyBreaching: !before.breaches && after.breaches,
    });
  }
  return {
    bps,
    rows,
    skipped,
    breachingBefore: rows.filter((r) => r.before.breaches).length,
    breachingAfter: rows.filter((r) => r.after.breaches).length,
  };
}
