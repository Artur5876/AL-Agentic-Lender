import type { Deliberation, DeliberationStep } from "../hooks/useDeliberation";

// AL-22 / US-232: do the agents agree with each other and with the final decision?
//
// Each agent's verdict is mapped to the decision it points to, using the same
// groups as the Underwriting Strategist (ai/agents/strategist.py: CLEAN and RED):
//   affordable / acceptable      -> approve
//   borderline / caution         -> conditionally approve
//   unaffordable / unacceptable  -> decline
// An agent "agrees" when the decision its verdict points to equals the final decision.
// This page only displays the committee's output; it decides nothing.

type Decision = "approve" | "conditionally_approve" | "decline";

const DECISION_LABELS: Record<Decision, string> = {
  approve: "Approve",
  conditionally_approve: "Conditionally approve",
  decline: "Decline",
};

const DECISION_COLOURS: Record<Decision, string> = {
  approve: "bg-green-100 text-green-700",
  conditionally_approve: "bg-amber-100 text-amber-800",
  decline: "bg-red-100 text-red-700",
};

const AGENT_LABELS: Record<string, string> = {
  affordability: "Affordability",
  valuation: "Valuation",
  market_research: "Market research",
  underwriting_strategist: "Underwriting strategist",
};

const VERDICT_TO_DECISION: Record<string, Decision> = {
  affordable: "approve",
  acceptable: "approve",
  borderline: "conditionally_approve",
  caution: "conditionally_approve",
  unaffordable: "decline",
  unacceptable: "decline",
};

// The step fields the real committee adds on top of the data model (docs/data-model.md, 2.4).
type VerdictStep = DeliberationStep & {
  verdict?: string | null;
  stub?: boolean;
};

function asDecision(value: unknown): Decision | null {
  return value === "approve" || value === "conditionally_approve" || value === "decline" ? value : null;
}

interface Row {
  step: VerdictStep;
  verdict: string | null;
  points: Decision | null;
  overriddenFrom: string | null; // the model's own verdict, when a rule raised it
}

export default function AgentAgreement({
  deliberation,
  steps,
}: {
  deliberation: Deliberation;
  steps: DeliberationStep[];
}) {
  const all = steps as VerdictStep[];
  const strategist = all.find((s) => s.agent === "underwriting_strategist");
  const final: Decision | null =
    asDecision(strategist?.output?.decision) ?? asDecision(deliberation.finalDecision);

  const rows: Row[] = all
    .filter((s) => s.agent !== "underwriting_strategist")
    .map((s) => {
      const verdict = typeof s.verdict === "string" ? s.verdict : null;
      const modelVerdict = s.output?.modelVerdict;
      return {
        step: s,
        verdict,
        points: verdict ? (VERDICT_TO_DECISION[verdict] ?? null) : null,
        overriddenFrom:
          s.output?.verdictOverridden === true && typeof modelVerdict === "string" ? modelVerdict : null,
      };
    });

  const judged = rows.filter((r) => r.points !== null);
  const differing = judged.filter((r) => final !== null && r.points !== final);

  // The placeholder committee records no verdicts, so there is nothing to compare.
  if (!final || judged.length === 0) {
    return (
      <section className="rounded-xl bg-white p-5 shadow">
        <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Did the agents agree?
        </h3>
        <p className="text-sm text-slate-600">
          Agent verdicts are not available for this file{deliberation.isStub ? " (placeholder committee)" : ""}, so
          agreement cannot be shown.
        </p>
      </section>
    );
  }

  const conditions = Array.isArray(strategist?.output?.conditions)
    ? (strategist?.output?.conditions as unknown[]).filter((c): c is string => typeof c === "string")
    : [];
  const strategistOverridden = strategist?.output?.decisionOverridden === true;
  const modelDecision = asDecision(strategist?.output?.modelDecision);

  return (
    <section className="rounded-xl bg-white p-5 shadow">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Did the agents agree?</h3>
        {differing.length === 0 ? (
          <span className="rounded-full bg-green-100 px-3 py-1 text-sm text-green-700">All agents agree</span>
        ) : (
          <span className="rounded-full bg-amber-100 px-3 py-1 text-sm text-amber-800">
            {differing.length} of {judged.length} {differing.length === 1 ? "agents differs" : "agents differ"} from
            the final decision
          </span>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500">
            <tr>
              <th className="py-2 pr-4">Agent</th>
              <th className="py-2 pr-4">Verdict</th>
              <th className="py-2 pr-4">Points to</th>
              <th className="py-2">Final decision</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => {
              const differs = r.points !== null && final !== null && r.points !== final;
              return (
                <tr key={r.step.id} className={differs ? "bg-amber-50" : ""}>
                  <td className="py-2 pr-4 font-medium text-slate-900">
                    {AGENT_LABELS[r.step.agent] ?? r.step.agent}
                  </td>
                  <td className="py-2 pr-4 capitalize text-slate-800">
                    {r.verdict ?? <span className="text-slate-400">not available</span>}
                    {r.overriddenFrom && (
                      <span className="ml-2 text-xs normal-case text-slate-400">
                        (model said {r.overriddenFrom}; a lending rule raised it)
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-4">
                    {r.points ? (
                      <span className={`rounded-full px-2 py-0.5 text-xs ${DECISION_COLOURS[r.points]}`}>
                        {DECISION_LABELS[r.points]}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="py-2">
                    {r.points === null ? (
                      "—"
                    ) : differs ? (
                      <span className="font-medium text-amber-800">Differs</span>
                    ) : (
                      <span className="text-green-700">Agrees</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
        <span className="text-sm text-slate-500">Final consensus:</span>
        <span className={`rounded-full px-3 py-1 text-sm ${DECISION_COLOURS[final]}`}>{DECISION_LABELS[final]}</span>
        {strategistOverridden && modelDecision && (
          <span className="text-xs text-slate-400">
            (the strategist model said {DECISION_LABELS[modelDecision].toLowerCase()}; the agents' verdicts set a
            stricter minimum)
          </span>
        )}
      </div>

      {conditions.length > 0 && (
        <div className="mt-3">
          <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Conditions</div>
          <ul className="list-disc pl-5 text-sm text-slate-800">
            {conditions.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}

      {deliberation.isStub && (
        <p className="mt-3 text-xs text-slate-400">Placeholder advice: this is the stub committee, not real AI agents.</p>
      )}
    </section>
  );
}
