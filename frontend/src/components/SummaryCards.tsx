import type { DiscrepancyReport } from "../types/report";
import { money } from "../lib/format";

type Props = {
  report: DiscrepancyReport;
};

export function SummaryCards({ report }: Props) {
  const cards = [
    ["PO total", displayTotal(report.summary.po_total, report.summary.po_total_source)],
    ["Invoice total", displayTotal(report.summary.invoice_total, report.summary.invoice_total_source)],
    ["Difference", displayDifference(report)],
    ["Matched lines", String(report.summary.matched_lines)],
    ["Mismatches", String(report.summary.mismatches)],
    ["Manual review", String(report.summary.manual_review_count)]
  ];

  return (
    <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
      {cards.map(([label, value]) => (
        <div key={label} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
          <div className="mt-2 text-2xl font-semibold text-slate-950">{value}</div>
        </div>
      ))}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:col-span-2 lg:col-span-6">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Main reason</div>
        <div className="mt-2 text-sm font-medium text-slate-900">{report.summary.main_reason}</div>
      </div>
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:col-span-2 lg:col-span-3">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Line-item sums</div>
        <div className="mt-2 text-sm text-slate-700">
          PO {report.summary.po_line_sum_available ? money(report.summary.po_line_sum) : "Unavailable"} · Invoice{" "}
          {report.summary.invoice_line_sum_available ? money(report.summary.invoice_line_sum) : "Unavailable"}
        </div>
      </div>
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:col-span-2 lg:col-span-3">
        <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Reported totals</div>
        <div className="mt-2 text-sm text-slate-700">
          PO {money(report.summary.po_reported_total) || "Not found"} · Invoice {money(report.summary.invoice_reported_total) || "Not found"}
        </div>
      </div>
    </section>
  );
}

function displayTotal(value: DiscrepancyReport["summary"]["po_total"], source: string): string {
  if (source === "unavailable") return "Unavailable";
  const formatted = money(value);
  if (!formatted) return "Not found";
  return source === "line_sum" ? `${formatted} using line-item sum` : formatted;
}

function displayDifference(report: DiscrepancyReport): string {
  if (report.summary.po_total_source === "unavailable" || report.summary.invoice_total_source === "unavailable") {
    return "Unavailable";
  }
  return money(report.summary.difference);
}
