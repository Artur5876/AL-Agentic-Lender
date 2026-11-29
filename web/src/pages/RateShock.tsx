import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { useApplications } from "../hooks/useApplications";
import { RATE_LIMITS, SHOCKS_BPS, runSimulation, type ShockBps } from "../rateShock";
import { STATUS_LABELS } from "../types";

const euro2 = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 2 });
const pct = (n: number | null) => (n == null ? "—" : `${(n * 100).toFixed(1)}%`);

// AL-23 / US-241: what-if view of an interest-rate rise on the applications this user can see.
// Everything is calculated in the browser from the loaded applications; nothing is saved.
export default function RateShock() {
  const { user, role, logout } = useAuth();
  const { apps, loading, error } = useApplications(role, user?.uid);
  const [bps, setBps] = useState<ShockBps>(200);

  const sims = useMemo(() => [0, ...SHOCKS_BPS].map((b) => runSimulation(apps, b)), [apps]);
  const sim = useMemo(() => runSimulation(apps, bps), [apps, bps]);

  const sorted = useMemo(
    () => [...sim.rows].sort((a, b) => (b.after.dti ?? -1) - (a.after.dti ?? -1)),
    [sim.rows],
  );
  const newly = sim.breachingAfter - sim.breachingBefore;

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="flex items-center justify-between bg-white px-6 py-3 shadow-sm">
        <h1 className="font-semibold text-slate-900">AL Agentic Lender</h1>
        <div className="flex items-center gap-3 text-sm text-slate-600">
          <span>{user?.email}</span>
          <span className="rounded-full bg-indigo-100 px-2 py-0.5 capitalize text-indigo-700">{role}</span>
          <button onClick={logout} className="underline">
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-4 p-6">
        <Link to="/" className="text-sm text-indigo-700 hover:underline">
          ← Back to queue
        </Link>
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Interest-rate shock simulator</h2>
          <p className="text-sm text-slate-500">
            What a rate rise would do to repayments and DTI on active applications (applied, AI deliberated,
            conditionally approved and approved). This is a what-if only: nothing is saved or changed.
          </p>
        </div>

        {loading && <p className="text-slate-500">Loading…</p>}
        {error && <p className="rounded bg-red-50 p-3 text-sm text-red-700">Could not load applications: {error}</p>}

        {!loading && !error && (
          <>
            <section className="rounded-xl bg-white p-5 shadow">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm text-slate-600">Rate shock:</span>
                {SHOCKS_BPS.map((b) => (
                  <button
                    key={b}
                    onClick={() => setBps(b)}
                    aria-pressed={bps === b}
                    className={`rounded px-3 py-1.5 text-sm ${
                      bps === b ? "bg-indigo-600 text-white" : "border border-slate-300 text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    +{b} bps
                  </button>
                ))}
                <span className="text-xs text-slate-400">
                  Rate {(RATE_LIMITS.baseApr * 100).toFixed(1)}% → {((RATE_LIMITS.baseApr + bps / 10_000) * 100).toFixed(1)}%
                </span>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-4">
                <Tile label="Applications simulated" value={String(sim.rows.length)} />
                <Tile label={`Over the ${RATE_LIMITS.maxDti * 100}% DTI limit now`} value={String(sim.breachingBefore)} />
                <Tile
                  label={`Over the limit at +${bps} bps`}
                  value={String(sim.breachingAfter)}
                  tone={newly > 0 ? "bad" : undefined}
                />
                <Tile label="Newly over the limit" value={newly > 0 ? `+${newly}` : String(Math.max(newly, 0))} tone={newly > 0 ? "bad" : undefined} />
              </div>
              {sim.skipped > 0 && (
                <p className="mt-3 text-xs text-amber-700">
                  {sim.skipped} active application{sim.skipped === 1 ? "" : "s"} left out: missing income, loan amount or term.
                </p>
              )}
            </section>

            <section className="rounded-xl bg-white p-5 shadow">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Applications over the DTI limit, before vs after
              </h3>
              <BreachChart
                bars={sims.map((s) => ({ label: s.bps === 0 ? "Now" : `+${s.bps} bps`, value: s.breachingAfter, active: s.bps === 0 || s.bps === bps }))}
                total={sim.rows.length}
              />
            </section>

            <section className="rounded-xl bg-white p-5 shadow">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Repayment and DTI per application (now → +{bps} bps)
              </h3>
              {sorted.length === 0 ? (
                <p className="text-sm text-slate-500">No active applications to simulate.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs uppercase text-slate-500">
                      <tr>
                        <th className="py-2 pr-4">Applicant</th>
                        <th className="py-2 pr-4">Status</th>
                        <th className="py-2 pr-4">Monthly repayment</th>
                        <th className="py-2 pr-4">DTI</th>
                        <th className="py-2">Limit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {sorted.map((r) => (
                        <tr key={r.id} className={r.newlyBreaching ? "bg-red-50" : ""}>
                          <td className="py-2 pr-4">
                            <Link to={`/applications/${r.id}`} className="font-medium text-indigo-700 hover:underline">
                              {r.borrower}
                            </Link>
                            <div className="text-xs text-slate-400">{r.reference}</div>
                          </td>
                          <td className="py-2 pr-4 text-slate-700">{STATUS_LABELS[r.status]}</td>
                          <td className="py-2 pr-4 text-slate-900">
                            {euro2.format(r.before.repayment)} → {euro2.format(r.after.repayment)}
                            <div className="text-xs text-slate-400">+{euro2.format(r.after.repayment - r.before.repayment)} a month</div>
                          </td>
                          <td className="py-2 pr-4 text-slate-900">
                            {pct(r.before.dti)} → {pct(r.after.dti)}
                          </td>
                          <td className="py-2">
                            {r.newlyBreaching ? (
                              <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700">Newly over</span>
                            ) : r.after.breaches ? (
                              <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700">Over</span>
                            ) : (
                              <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-700">Within</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="mt-3 text-xs text-slate-400">
                Same formulas as the calculation module (repayment over the loan term, DTI = (monthly debts + repayment)
                ÷ monthly income, limit {RATE_LIMITS.maxDti * 100}%). The rate shock is added to the {(RATE_LIMITS.baseApr * 100).toFixed(0)}% base rate.
              </p>
            </section>
          </>
        )}
      </main>
    </div>
  );
}

function Tile({ label, value, tone }: { label: string; value: string; tone?: "bad" }) {
  return (
    <div className={`rounded-lg border p-3 ${tone === "bad" ? "border-red-300 bg-red-50" : "border-slate-200"}`}>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-2xl font-semibold text-slate-900">{value}</div>
    </div>
  );
}

// A small SVG bar chart (no chart library): one bar per scenario, the current and chosen ones in colour.
function BreachChart({ bars, total }: { bars: { label: string; value: number; active: boolean }[]; total: number }) {
  const max = Math.max(1, total, ...bars.map((b) => b.value));
  const W = 560;
  const H = 180;
  const pad = { top: 18, bottom: 28, left: 8, right: 8 };
  const slot = (W - pad.left - pad.right) / bars.length;
  const barW = Math.min(64, slot * 0.6);
  const plotH = H - pad.top - pad.bottom;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-xl" role="img" aria-label="Applications over the DTI limit for each rate shock">
      <line x1={pad.left} x2={W - pad.right} y1={H - pad.bottom} y2={H - pad.bottom} stroke="#cbd5e1" />
      {bars.map((b, i) => {
        const h = (b.value / max) * plotH;
        const x = pad.left + slot * i + (slot - barW) / 2;
        const y = H - pad.bottom - h;
        return (
          <g key={b.label}>
            <rect x={x} y={y} width={barW} height={h} rx={3} fill={b.active ? "#4f46e5" : "#c7d2fe"} />
            <text x={x + barW / 2} y={y - 5} textAnchor="middle" fontSize="12" fill="#0f172a">
              {b.value}
            </text>
            <text x={x + barW / 2} y={H - 10} textAnchor="middle" fontSize="11" fill="#64748b">
              {b.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
