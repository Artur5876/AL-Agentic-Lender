import type { Application } from "./types";
import { STATUS_LABELS } from "./types";
import type { AuditCheck } from "./api";

// AL-26 / US-253: the audit pack an underwriter downloads to review a decision later.
// Everything here is built from data already on the application and its deliberation.
// Nothing is calculated or decided: the hashes are shown exactly as the API stored them.

export interface PackRow {
  label: string;
  value: string;
}

export interface PackSection {
  title: string;
  rows: PackRow[];
}

export interface AuditPack {
  title: string;
  fileBase: string; // file name without extension
  sections: PackSection[];
}

const NOT_RECORDED = "Not recorded";

const euro0 = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const euro2 = new Intl.NumberFormat("en-IE", { style: "currency", currency: "EUR", maximumFractionDigits: 2 });
const money0 = (n?: number | null) => (n == null ? NOT_RECORDED : euro0.format(n));
const money2 = (n?: number | null) => (n == null ? NOT_RECORDED : euro2.format(n));
// Ratios are fractions: 0.2671 -> 26.7%
const pct = (n?: number | null) => (n == null ? NOT_RECORDED : `${(n * 100).toFixed(1)}%`);
const times = (n?: number | null) => (n == null ? NOT_RECORDED : `${n.toFixed(2)}x`);
const text = (s?: string | null) => (s && s.trim() ? s.trim() : NOT_RECORDED);
const passFail = (ok?: boolean) => (ok === undefined ? "not checked" : ok ? "Pass" : "Fail");

/** Inputs the pack needs. creditMemo comes from deliberations/{id}; isStub marks placeholder advice. */
export interface PackInput {
  app: Application;
  creditMemo?: string | null;
  creditMemoIsStub?: boolean;
  // Result of GET /applications/{id}/audit-check. null = the check was not run or failed.
  check?: AuditCheck | null;
  generatedAt?: Date;
}

/** True when there is a decision to put in a pack. */
export function hasDecision(app: Application | null | undefined): boolean {
  return !!app?.decision?.outcome;
}

export function buildAuditPack({ app, creditMemo, creditMemoIsStub, check = null, generatedAt = new Date() }: PackInput): AuditPack {
  const d = app.decision ?? null;
  const n = app.loanNote ?? null;
  const m = app.metrics ?? null;
  const v = app.valuation ?? null;
  const f = app.financials ?? null;
  const p = app.property ?? null;
  const ref = app.reference ?? app.id;

  const decidedAt = d?.at ? d.at.toDate().toISOString() : null;
  const hasChainRecord = !!(n?.auditHash && n?.auditTxHash);
  const chainNote = hasChainRecord
    ? check
      ? "The audit hash was written on-chain in the audit transaction above. The API read it back from the chain " +
        "and compared it with the hash recomputed from the stored record."
      : "The audit hash was written on-chain in the audit transaction above. It was not compared with the chain " +
        "when this pack was made."
    : "No on-chain record. Only approved loans are minted and have an audit hash written on-chain.";

  // On-chain check (US-331 audit-check endpoint). If it could not run, the pack still downloads.
  let checkRows: PackRow[] = [];
  if (hasChainRecord) {
    checkRows = check
      ? [
          { label: "On-chain hash", value: text(check.onChainHash) },
          { label: "Recomputed hash (from Firestore now)", value: text(check.recomputedHash) },
          { label: "Stored hash (saved at approval)", value: text(check.storedHash) },
          { label: "Hash matches on-chain", value: check.matches ? "Yes" : "NO, the record has changed since approval or differs from the chain" },
          { label: "Checked at (UTC)", value: text(check.checkedAt) },
        ]
      : [
          { label: "On-chain hash", value: "Not verified" },
          { label: "Hash matches on-chain", value: "Not verified (the on-chain check was not available when this pack was made)" },
        ];
  }

  let memo = text(creditMemo);
  if (creditMemo && creditMemoIsStub) memo = `${memo} (placeholder advice from the stub committee, not real AI output)`;

  return {
    title: `Audit pack ${ref}`,
    fileBase: `audit-pack-${ref}`,
    sections: [
      {
        title: "Application",
        rows: [
          { label: "Reference", value: ref },
          { label: "Borrower", value: text(app.borrowerName) },
          { label: "Current status", value: STATUS_LABELS[app.status] ?? app.status },
        ],
      },
      {
        title: "Decision",
        rows: [
          { label: "Decision", value: d?.outcome ? (STATUS_LABELS[d.outcome] ?? d.outcome) : NOT_RECORDED },
          { label: "Reason", value: text(d?.reason) },
          { label: "Approver (user ID)", value: text(d?.by) },
          { label: "Decision date (UTC)", value: text(decidedAt) },
          { label: "Credit memo summary", value: memo },
        ],
      },
      {
        title: "Valuation",
        rows: [
          { label: "Asking price", value: money0(p?.askingPrice) },
          { label: "ML estimate", value: money0(v?.estimate) },
          { label: "Estimate range (80%)", value: v?.low != null && v?.high != null ? `${money0(v.low)} to ${money0(v.high)}` : NOT_RECORDED },
          { label: "Valuation model", value: text(v?.modelVersion) },
        ],
      },
      {
        title: "Affordability and loan",
        rows: [
          { label: "Loan amount", value: money0(f?.loanAmount) },
          { label: "Term", value: f?.termYears != null ? `${f.termYears} years` : NOT_RECORDED },
          { label: "LTV", value: `${pct(m?.ltv)} (${passFail(m?.checks?.ltvOk)})` },
          { label: "DTI", value: `${pct(m?.dti)} (${passFail(m?.checks?.dtiOk)})` },
          { label: "Stress-tested DTI", value: `${pct(m?.stressedDti)} (${passFail(m?.checks?.stressedDtiOk)})` },
          { label: "LTI", value: `${times(m?.lti)} (${passFail(m?.checks?.ltiOk)})` },
          { label: "Monthly repayment", value: money2(m?.monthlyRepayment) },
        ],
      },
      {
        title: "On-chain record",
        rows: [
          { label: "Loan note token ID", value: n?.tokenId != null ? `#${n.tokenId}` : NOT_RECORDED },
          { label: "Chain status", value: text(n?.chainStatus) },
          { label: "Mint transaction hash", value: text(n?.txHash) },
          { label: "Audit hash (SHA-256)", value: text(n?.auditHash) },
          { label: "Audit transaction hash", value: text(n?.auditTxHash) },
          ...checkRows,
          { label: "Note", value: chainNote },
        ],
      },
      {
        title: "Pack",
        rows: [{ label: "Generated (UTC)", value: generatedAt.toISOString() }],
      },
    ],
  };
}

// ---------------------------------------------------------------- CSV

// A cell starting with = + - @ can be run as a formula by Excel. The credit memo comes from AI
// output, so neutralise those cells with a leading apostrophe (plain negatives like -5.0% are kept).
function csvCell(value: string): string {
  let s = value;
  if (/^[=+@\t\r]/.test(s) || /^-(?!\d)/.test(s)) s = `'${s}`;
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(pack: AuditPack): string {
  const lines = ["Section,Field,Value"];
  for (const s of pack.sections) {
    for (const r of s.rows) lines.push([s.title, r.label, r.value].map(csvCell).join(","));
  }
  // BOM so Excel reads the euro sign and accents as UTF-8.
  return "﻿" + lines.join("\r\n") + "\r\n";
}

// ---------------------------------------------------------------- PDF
// A small text-only PDF writer (A4, built-in Helvetica and Courier), so no library is needed.

const PAGE_W = 595;
const PAGE_H = 842;
const MARGIN = 50;
const LABEL_W = 150;

// WinAnsi (cp1252) codes for the characters outside plain ASCII that we can meet in names and memos.
const WIN_ANSI: Record<string, number> = {
  "€": 0x80, "‘": 0x91, "’": 0x92, "“": 0x93, "”": 0x94, "–": 0x96, "—": 0x97, "…": 0x85, "•": 0x95,
};

function winAnsi(s: string): string {
  let out = "";
  for (const ch of s.normalize("NFC")) {
    const code = ch.codePointAt(0)!;
    if (code === 0x0a || code === 0x0d || code === 0x09) out += " ";
    else if (code >= 0x20 && code < 0x7f) out += ch;
    else if (code >= 0xa0 && code <= 0xff) out += String.fromCharCode(code);
    else if (WIN_ANSI[ch] !== undefined) out += String.fromCharCode(WIN_ANSI[ch]);
    else out += "?";
  }
  return out;
}

const pdfEscape = (s: string) => s.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");

// Conservative width estimate in points, so wrapped lines never run off the page.
function wrap(s: string, maxWidth: number, size: number, mono: boolean): string[] {
  const charW = size * (mono ? 0.6 : 0.56);
  const perLine = Math.max(8, Math.floor(maxWidth / charW));
  const lines: string[] = [];
  {
    let line = "";
    for (const word of winAnsi(s).split(" ")) {
      let w = word;
      while (w.length > perLine) {
        if (line) {
          lines.push(line);
          line = "";
        }
        lines.push(w.slice(0, perLine));
        w = w.slice(perLine);
      }
      if (!line) line = w;
      else if ((line + " " + w).length <= perLine) line += " " + w;
      else {
        lines.push(line);
        line = w;
      }
    }
    lines.push(line);
  }
  return lines;
}

const isHashLike = (label: string) => /hash/i.test(label) && !/matches/i.test(label);

export function toPdf(pack: AuditPack): Uint8Array {
  const pages: string[][] = [[]];
  let y = PAGE_H - MARGIN;
  const ensure = (h: number) => {
    if (y - h < MARGIN) {
      pages.push([]);
      y = PAGE_H - MARGIN;
    }
  };
  const put = (font: "F1" | "F2" | "F3", size: number, x: number, s: string) => {
    pages[pages.length - 1].push(`BT /${font} ${size} Tf ${x} ${y} Td (${pdfEscape(s)}) Tj ET`);
  };

  put("F2", 18, MARGIN, winAnsi(pack.title));
  y -= 26;

  for (const section of pack.sections) {
    ensure(40);
    y -= 8;
    put("F2", 12, MARGIN, winAnsi(section.title));
    y -= 6;
    pages[pages.length - 1].push(`${MARGIN} ${y} m ${PAGE_W - MARGIN} ${y} l 0.8 G S`);
    y -= 16;
    for (const row of section.rows) {
      const mono = isHashLike(row.label);
      const size = mono ? 8.5 : 10;
      const valueLines = wrap(row.value, PAGE_W - 2 * MARGIN - LABEL_W, size, mono);
      const labelLines = wrap(row.label, LABEL_W - 10, 10, false);
      const n = Math.max(valueLines.length, labelLines.length);
      ensure(n * 13 + 4);
      labelLines.forEach((l, i) => {
        const keep = y;
        y -= i * 13;
        put("F1", 10, MARGIN, l);
        y = keep;
      });
      valueLines.forEach((l, i) => {
        const keep = y;
        y -= i * 13;
        put(mono ? "F3" : "F1", size, MARGIN + LABEL_W, l);
        y = keep;
      });
      y -= n * 13 + 4;
    }
  }

  // Assemble the objects: 1 catalog, 2 pages, 3-5 fonts, then a page + content stream per page.
  const objects: string[] = [];
  const kids: number[] = [];
  const fonts =
    "/Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >>";
  objects[1] = "<< /Type /Catalog /Pages 2 0 R >>";
  objects[3] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>";
  objects[4] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>";
  objects[5] = "<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>";
  let next = 6;
  for (const ops of pages) {
    const pageNo = next++;
    const contentNo = next++;
    kids.push(pageNo);
    const stream = ops.join("\n");
    objects[pageNo] =
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_W} ${PAGE_H}] /Resources << ${fonts} >> /Contents ${contentNo} 0 R >>`;
    objects[contentNo] = `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`;
  }
  objects[2] = `<< /Type /Pages /Kids [${kids.map((k) => `${k} 0 R`).join(" ")}] /Count ${kids.length} >>`;

  // Every character is code <= 0xFF, so one string character is one byte.
  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  for (let i = 1; i < objects.length; i++) {
    offsets[i] = out.length;
    out += `${i} 0 obj\n${objects[i]}\nendobj\n`;
  }
  const xref = out.length;
  out += `xref\n0 ${objects.length}\n0000000000 65535 f \n`;
  for (let i = 1; i < objects.length; i++) out += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  out += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;

  const bytes = new Uint8Array(out.length);
  for (let i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i) & 0xff;
  return bytes;
}

// ---------------------------------------------------------------- download

export function downloadBlob(data: BlobPart, fileName: string, mime: string): void {
  const url = URL.createObjectURL(new Blob([data], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
