import { auth } from "./firebase";

const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type DecisionOutcome = "underwriter_approved" | "conditionally_approved" | "declined";

/**
 * Change an application's status through the API (docs/api.md, section 3):
 *   POST /applications/{id}/status   body: { "to": "<status>", "reason": "..." }
 *
 * Clients never write applications to Firestore (data model rule 1). The API checks the
 * token, the role and the state machine (backend/app/lifecycle.py), so a wrong move is
 * rejected there: 403 actor_not_allowed, 409 invalid_transition, 422 reason_required.
 * A reason is required for "declined" and "conditionally_approved".
 */
export async function decide(applicationId: string, to: DecisionOutcome, reason?: string) {
  const token = await auth.currentUser?.getIdToken();
  const res = await fetch(`${API_URL}/applications/${encodeURIComponent(applicationId)}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ to, reason }),
  });
  if (!res.ok) {
    // Errors always look like { error: { code, message, details } } (docs/api.md, section 4).
    let message = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (body?.error?.message) message = body.error.message;
    } catch {
      // The body was not JSON; keep the generic message.
    }
    throw new Error(message);
  }
}

/** GET /applications/{id}/audit-check (US-332): rebuilds the audit record, hashes it and compares it with the chain. */
export interface AuditCheck {
  onChainHash: string | null; // LoanNote.getAuditHash(tokenId)
  recomputedHash?: string | null; // hash of the audit record rebuilt from Firestore now
  storedHash: string | null; // loanNote.auditHash saved at approval
  matches: boolean; // recomputedHash == onChainHash
  checkedAt: string;
}

export async function getAuditCheck(applicationId: string): Promise<AuditCheck> {
  const token = await auth.currentUser?.getIdToken();
  const res = await fetch(`${API_URL}/applications/${encodeURIComponent(applicationId)}/audit-check`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`Audit check failed (${res.status}).`);
  return (await res.json()) as AuditCheck;
}

/** POST /stress-test (US-241, underwriter only, no body): repayment and DTI of every open application at +0/100/200/300 bps. */
export interface StressResult {
  shockBps: number;
  monthlyRepayment: number;
  dti: number | null; // fraction; null when income is 0
  breach: boolean;
}
export interface StressApplication {
  applicationId: string;
  status: string;
  results: StressResult[]; // always in the order 0, 100, 200, 300
}
export interface StressScenario {
  shockBps: number;
  breaches: number;
  dtiUnavailable: number;
  averageDti: number | null;
  averageMonthlyRepayment: number | null;
}
export interface StressTest {
  dtiLimit: number; // fraction, 0.4 = 40%
  checkedAt: string;
  applicationCount: number;
  scenarios: StressScenario[];
  applications: StressApplication[];
}

export async function runStressTest(): Promise<StressTest> {
  const token = await auth.currentUser?.getIdToken();
  const res = await fetch(`${API_URL}/stress-test`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    let message = `Stress test failed (${res.status}).`;
    try {
      const body = await res.json();
      if (body?.error?.message) message = body.error.message;
    } catch {
      // The body was not JSON; keep the generic message.
    }
    throw new Error(message);
  }
  return (await res.json()) as StressTest;
}
