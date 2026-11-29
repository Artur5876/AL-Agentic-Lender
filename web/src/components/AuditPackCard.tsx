import { useState } from "react";
import { getAuditCheck, type AuditCheck } from "../api";
import type { Application } from "../types";
import { useDeliberation } from "../hooks/useDeliberation";
import { buildAuditPack, downloadBlob, hasDecision, toCsv, toPdf } from "../auditPack";

// AL-26 / US-253: download the audit pack (CSV or PDF) so a decision can be reviewed later.
// Shown once the application has a decision. The pack only repeats stored data; it decides nothing.
export default function AuditPackCard({ app }: { app: Application }) {
  const { deliberation } = useDeliberation(app.id);

  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<"match" | "mismatch" | "unavailable" | null>(null);
  const onChain = !!(app.loanNote?.auditHash && app.loanNote?.auditTxHash);

  if (!hasDecision(app)) return null;

  // Ask the API to compare the stored hash with the chain. If it fails the pack still downloads.
  const verify = async (): Promise<AuditCheck | null> => {
    if (!onChain) return null;
    try {
      const check = await getAuditCheck(app.id);
      setStatus(check.matches ? "match" : "mismatch");
      return check;
    } catch {
      setStatus("unavailable");
      return null;
    }
  };

  const make = (check: AuditCheck | null) =>
    buildAuditPack({
      app,
      creditMemo: deliberation?.creditMemo ?? null,
      creditMemoIsStub: deliberation?.isStub === true,
      check,
    });

  const onCsv = async () => {
    setBusy(true);
    const pack = make(await verify());
    downloadBlob(toCsv(pack), `${pack.fileBase}.csv`, "text/csv;charset=utf-8");
    setBusy(false);
  };
  const onPdf = async () => {
    setBusy(true);
    const pack = make(await verify());
    downloadBlob(toPdf(pack) as BlobPart, `${pack.fileBase}.pdf`, "application/pdf");
    setBusy(false);
  };

  return (
    <section className="rounded-xl bg-white p-5 shadow">
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Audit pack</h3>
      <p className="text-sm text-slate-600">
        Decision, credit memo summary, valuation, LTV and DTI, approver, date, audit hash and transaction hash, for
        reviewing this decision later.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          onClick={onPdf}
          disabled={busy}
          className="rounded bg-indigo-600 px-3 py-1.5 text-sm text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {busy ? "Preparing…" : "Download PDF"}
        </button>
        <button
          onClick={onCsv}
          disabled={busy}
          className="rounded border border-indigo-600 px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
        >
          Download CSV
        </button>
        {status === "match" && (
          <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-700">Hash matches on-chain</span>
        )}
        {status === "mismatch" && (
          <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs text-red-700">Hash does NOT match on-chain</span>
        )}
        {status === "unavailable" && (
          <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
            Not verified (check unavailable)
          </span>
        )}
      </div>
      <p className="mt-3 text-xs text-slate-400">
        {onChain
          ? "When you download, the API reads the audit hash back from the chain and the pack includes the result."
          : "This decision has no on-chain record: only approved loans are minted and hashed."}
      </p>
    </section>
  );
}
