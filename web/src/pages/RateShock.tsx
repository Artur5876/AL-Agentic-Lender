import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { runStressTest, type StressTest } from "../api";
import { useApplications } from "../hooks/useApplications";
import { SHOCKS_BPS, rowsFor, type ShockBps } from "../rateShock";
import { STATUS_LABELS, type Status } from "../types";

const euro2 = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 2 });
const pct = (n: number | null | undefined) => (n == null ? "—" : `${(n * 100).toFixed(1)}%`);

// AL-23 / US-241: what-if view of an interest-rate rise on the open applications.
// The numbers come from POST /stress-test (shared calculation module). Nothing is saved.
export default function RateShock() {
  const { user, role, logout } = useAuth();
  // Only used to show borrower names and references next to the IDs the API returns.
  const { apps } = useApplications(role, user?.uid);
  const [bps, setBps] = useState<ShockBps>(200);
  const [data, setData] = useState<StressTest | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await runStressTest());
    } catch (e) {
      setData(null);
      setError(e instanceof Error ? e.message : "Could not run the stress test.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Underwriters only: the API answers 403 to everyone else.
    if (role !== "underwriter") return;
    let cancelled = false;
    runStressTest()
      .then((result) => {
        if (!cancelled) setData(result);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "Could not run the stress test.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [role]);

  const names = useMemo(
    () => new Map(apps.map((a) => [a.id, { borrower: a.borrowerName, reference: a.reference ?? a.id }])),
    [apps],
  );
  const rows = useMemo(() => (data ? rowsFor(data, bps, names) : []), [data, bps, names]);
  const scenario = (b: number) => data?.scenarios.find((s) => s.shockBps === b);
  const now = scenario(0);
  const after = scenario(bps);
  const newly = rows.filter((r) => r.newlyBreaching).length;
  const limitPct = data ? `${Math.round(data.dtiLimit * 100)}%` : "40%";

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
            What a rate rise would do to repayments and DTI on open applications (everything except declined and
            closed). Calculated by the API with the calculation module. This is a what-if only: nothing is saved or
            changed.
          </p>
        </div>

        {role !== "underwriter" && (
          <p className="rounded bg-amber-50 p-3 text-sm text-amber-800">Only underwriters can run the stress test.</p>
        )}
        {loading && role === "underwriter" && <p className="text-slate-500">Running the stress test…</p>}
        {error && (
          <p className="rounded bg-red-50 p-3 text-sm text-red-700">
            {error}{" "}
            <button onClick={run} className="underline">
              Try again
            </button>
          </p>
        )}

        {data && now && after && (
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
                <button onClick={run} disabled={loading} className="ml-auto text-xs text-indigo-700 underline disabled:opacity-50">
                  {loading ? "Refreshing…" : "Run again"}
                </button>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-4">
                <Tile label="Applications simulated" value={String(data.applicationCount)} />
                <Tile label={`Over the ${limitPct} DTI limit now`} value={String(now.breaches)} />
                <Tile
                  label={`Over the limit at +${bps} bps`}
                  value={String(after.breaches)}
                  tone={after.breaches > now.breaches ? "bad" : undefined}
                />
                <Tile label="Newly over the limit" value={newly > 0 ? `+${newly}` : "0"} tone={newly > 0 ? "bad" : undefined} />
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Average DTI {pct(now.averageDti)} → {pct(after.averageDti)} · average repayment{" "}
                {now.averageMonthlyRepayment == null ? "—" : euro2.format(now.averageMonthlyRepayment)} →{" "}
                {after.averageMonthlyRepayment == null ? "—" : euro2.format(after.averageMonthlyRepayment)}
              </p>
              {now.dtiUnavailable > 0 && (
                <p className="mt-1 text-xs text-amber-700">
                  {now.dtiUnavailable} application{now.dtiUnavailable === 1 ? "" : "s"} have no DTI (income is 0) and are never
                  counted as over the limit.
                </p>
              )}
            </section>

            <section className="rounded-xl bg-white p-5 shadow">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Applications over the DTI limit, before vs after
              </h3>
              <BreachChart
                bars={data.scenarios.map((s) => ({
                  label: s.shockBps === 0 ? "Now" : `+${s.shockBps} bps`,
                  value: s.breaches,
                  active: s.shockBps === 0 || s.shockBps === bps,
                }))}
                total={data.applicationCount}
              />
            </section>

            <section className="rounded-xl bg-white p-5 shadow">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                Repayment and DTI per application (now → +{bps} bps)
              </h3>
              {rows.length === 0 ? (
                <p className="text-sm text-slate-500">No open applications to simulate.</p>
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
                      {rows.map((r) => (
                        <tr key={r.id} className={r.newlyBreaching ? "bg-red-50" : ""}>
                          <td className="py-2 pr-4">
                            <Link to={`/applications/${r.id}`} className="font-medium text-indigo-700 hover:underline">
                              {r.borrower}
                            </Link>
                            <div className="text-xs text-slate-400">{r.reference}</div>
                          </td>
                          <td className="py-2 pr-4 text-slate-700">{STATUS_LABELS[r.status as Status] ?? r.status}</td>
                          <td className="py-2 pr-4 text-slate-900">
                            {euro2.format(r.before.monthlyRepayment)} → {euro2.format(r.after.monthlyRepayment)}
                            <div className="text-xs text-slate-400">
                              +{euro2.format(r.after.monthlyRepayment - r.before.monthlyRepayment)} a month
                            </div>
                          </td>
                          <td className="py-2 pr-4 text-slate-900">
                            {pct(r.before.dti)} → {pct(r.after.dti)}
                          </td>
                          <td className="py-2">
                            {r.after.dti == null ? (
                              <span className="text-slate-400">No DTI</span>
                            ) : r.newlyBreaching ? (
                              <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700">Newly over</span>
                            ) : r.after.breach ? (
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
                Figures come from the API's calculation module (POST /stress-test), recomputed from each application's
                stored financials with the shock added to the base rate. Checked {new Date(data.checkedAt).toLocaleString("en-IE")}.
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
  const slot = (W - pad.left - pad.right) / Math.max(1, bars.length);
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
