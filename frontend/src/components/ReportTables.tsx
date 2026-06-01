import { itemKey, money, numberValue, percent } from "../lib/format";
import type { DiscrepancyReport, ManualReviewItem, NormalizedRow } from "../types/report";
import type { ReactNode } from "react";

type Props = {
  report: DiscrepancyReport;
};

export function ReportTables({ report }: Props) {
  const poWarnings = report.extraction_preview.po_analysis?.warnings ?? [];
  const invoiceWarnings = report.extraction_preview.invoice_analysis?.warnings ?? [];

  return (
    <div className="min-w-0 space-y-8">
      <Section title="Correct Matches" count={report.correct_matches.length}>
        <Table
          headers={["PO line", "Invoice line", "Item / SKU", "Description", "Qty", "Unit price", "Line total", "Confidence", "Source", "Status"]}
          rows={report.correct_matches.map((row) => [
            row.po_line,
            row.invoice_line,
            row.item_key,
            row.description,
            numberValue(row.quantity),
            money(row.unit_price),
            money(row.line_total),
            <Badge key="confidence" label={row.confidence} tone={row.confidence === "high" ? "green" : "amber"} />,
            <MatchSourceBadge key="source" source={row.match_source} />,
            "No PO edit needed"
          ])}
        />
      </Section>

      <Section title="Grouped Product Review" count={report.product_group_reviews.length}>
        <Table
          headers={["Family", "PO line", "PO product", "Invoice lines", "Invoice variants", "PO qty", "Invoice qty", "PO total", "Invoice total", "Difference", "Source", "Action"]}
          rows={report.product_group_reviews.map((row) => [
            row.family_key,
            row.po_line,
            row.po_description,
            row.invoice_lines.join(", "),
            row.invoice_descriptions.join("; "),
            numberValue(row.po_quantity),
            numberValue(row.invoice_quantity_sum),
            money(row.po_line_total),
            money(row.invoice_line_total_sum),
            money(row.difference),
            <MatchSourceBadge key="source" source={row.match_source} />,
            row.suggested_action
          ])}
        />
      </Section>

      <Section title="Exact PO Changes Needed" count={report.exact_po_changes_needed.length}>
        <Table
          headers={[
            "PO line",
            "Invoice line",
            "Item / SKU",
            "Description",
            "PO qty",
            "Invoice qty",
            "PO price",
            "Invoice price",
            "PO total",
            "Invoice total",
            "Difference",
            "Confidence",
            "Source",
            "Action"
          ]}
          rows={report.exact_po_changes_needed.map((row) => [
            row.po_line,
            row.invoice_line,
            row.item_key,
            row.description,
            numberValue(row.current_po_quantity),
            numberValue(row.invoice_quantity),
            money(row.current_po_unit_price),
            money(row.invoice_unit_price),
            money(row.current_po_line_total),
            money(row.invoice_line_total),
            money(row.difference),
            <Badge key="confidence" label={row.confidence} tone={row.confidence === "high" ? "green" : "amber"} />,
            <MatchSourceBadge key="source" source={row.match_source} />,
            row.action_needed
          ])}
        />
      </Section>

      <Section title="Missing on PO but Present on Invoice" count={report.missing_on_po_present_on_invoice.length}>
        <MissingRows rows={report.missing_on_po_present_on_invoice} lineLabel="Invoice line" />
      </Section>

      <Section title="Present on PO but Missing on Invoice" count={report.present_on_po_missing_on_invoice.length}>
        <MissingRows rows={report.present_on_po_missing_on_invoice} lineLabel="PO line" />
      </Section>

      <Section title="Non-Money-Changing Differences" count={report.non_money_changing_differences.length}>
        <Table
          headers={["PO line", "Invoice line", "Item / SKU", "PO description", "Invoice description", "Source", "Note"]}
          rows={report.non_money_changing_differences.map((row) => [
            row.po_line,
            row.invoice_line,
            row.item_key,
            row.po_description,
            row.invoice_description,
            <MatchSourceBadge key="source" source={row.match_source} />,
            row.note
          ])}
        />
      </Section>

      <Section title="Needs Manual Review" count={report.needs_manual_review.length}>
        <Table
          headers={["PO line", "Invoice line", "Item / SKU", "Description", "Source", "Reason", "Suggested action", "Confidence"]}
          rows={report.needs_manual_review.map((row) => [
            row.po_line,
            row.invoice_line,
            row.item_key,
            row.description,
            <MatchSourceBadge key="source" source={row.match_source} />,
            row.reason,
            row.suggested_action,
            row.confidence_score === null || row.confidence_score === undefined ? "" : percent(row.confidence_score)
          ])}
        />
      </Section>

      <Section
        title="Business Adjustments / User Instructions Review"
        count={
          report.business_adjustments_review.items.length +
          report.business_adjustments_review.warnings.length +
          (report.business_adjustments_review.raw_notes ? 1 : 0)
        }
      >
        <div className="space-y-3">
          {report.business_adjustments_review.raw_notes && (
            <div className="glass-card rounded-2xl px-4 py-3 text-sm text-slate-700">
              <div className="mb-1 font-semibold text-slate-900">User notes captured</div>
              <div className="whitespace-pre-wrap">{report.business_adjustments_review.raw_notes}</div>
            </div>
          )}
          {report.business_adjustments_review.warnings.map((warning) => (
            <div key={warning} className="rounded-2xl border border-amber-200 bg-amber-50/85 px-4 py-3 text-sm text-amber-800">
              {warning}
            </div>
          ))}
          <Table
            headers={["Type", "Status", "Amount", "Allocated", "Applies to", "Method", "Affected rows", "Reason"]}
            rows={report.business_adjustments_review.items.map((row) => [
              row.adjustment_type,
              <Badge key="status" label={row.status} tone={row.status === "applied" ? "green" : "amber"} />,
              money(row.amount),
              money(row.total_allocated),
              row.applies_to,
              row.allocation_method,
              row.affected_descriptions.join("; "),
              [row.reason, ...row.warnings].filter(Boolean).join(" ")
            ])}
          />
          {report.business_adjustments_review.items.some((row) => row.per_row_allocations.length > 0) && (
            <Table
              compact
              headers={["Line", "Description", "Qty", "Line total", "Allocation", "Unit impact", "Effective unit cost"]}
              rows={report.business_adjustments_review.items.flatMap((row) =>
                row.per_row_allocations.map((allocation) => [
                  allocation.line,
                  allocation.description,
                  numberValue(allocation.quantity),
                  money(allocation.line_total),
                  money(allocation.amount),
                  money(allocation.effective_unit_delta),
                  money(allocation.effective_unit_cost)
                ])
              )}
            />
          )}
        </div>
      </Section>

      <Section title="Totals / Charges Review" count={report.totals_charges_review.items.length + report.totals_charges_review.warnings.length}>
        <div className="space-y-3">
          {report.totals_charges_review.warnings.map((warning) => (
            <div key={warning} className="rounded-2xl border border-amber-200 bg-amber-50/85 px-4 py-3 text-sm text-amber-800">
              {warning}
            </div>
          ))}
          <Table
            headers={["Document", "Kind", "Label", "Amount", "Extractor", "Warning"]}
            rows={report.totals_charges_review.items.map((row) => [
              row.document_type.toUpperCase(),
              row.kind,
              row.label,
              money(row.amount),
              row.source_extractor,
              row.warning
            ])}
          />
        </div>
      </Section>

      <ExtractionOverview report={report} poWarnings={poWarnings} invoiceWarnings={invoiceWarnings} />
    </div>
  );
}

function ExtractionOverview({
  report,
  poWarnings,
  invoiceWarnings
}: {
  report: DiscrepancyReport;
  poWarnings: string[];
  invoiceWarnings: string[];
}) {
  return (
    <Section title="Extraction Preview / Debug" count={report.extraction_preview.po_rows.length + report.extraction_preview.invoice_rows.length}>
      <div className="grid gap-6">
        <PreviewTable title="PO rows" rows={report.extraction_preview.po_rows} warnings={poWarnings} analysis={report.extraction_preview.po_analysis} />
        <PreviewTable
          title="Invoice rows"
          rows={report.extraction_preview.invoice_rows}
          warnings={invoiceWarnings}
          analysis={report.extraction_preview.invoice_analysis}
        />
      </div>
    </Section>
  );
}

function MissingRows({
  rows,
  lineLabel
}: {
  rows: DiscrepancyReport["missing_on_po_present_on_invoice"];
  lineLabel: string;
}) {
  return (
    <Table
      headers={[lineLabel, "Item / SKU", "Description", "Quantity", "Unit price", "Line total", "Confidence", "Source", "Action"]}
      rows={rows.map((row) => [
        row.line,
        row.item_key,
        row.description,
        numberValue(row.quantity),
        money(row.unit_price),
        money(row.line_total),
        <Badge key="confidence" label={row.confidence} tone="green" />,
        <MatchSourceBadge key="source" source={row.match_source} />,
        row.action_needed
      ])}
    />
  );
}

function PreviewTable({
  title,
  rows,
  warnings,
  analysis
}: {
  title: string;
  rows: NormalizedRow[];
  warnings: string[];
  analysis: DiscrepancyReport["extraction_preview"]["po_analysis"];
}) {
  return (
    <details className="glass-card rounded-2xl">
      <summary className="cursor-pointer border-b border-slate-200/80 px-4 py-3 text-sm font-semibold text-slate-900">
        {title} · {rows.length} rows
      </summary>
      {analysis && (
        <div className="grid gap-2 border-b border-slate-100/80 bg-white/52 px-4 py-3 text-xs text-slate-600 sm:grid-cols-3">
          <div>Pages: {analysis.page_count}</div>
          <div>Rejected candidate lines: {analysis.rejected_line_count}</div>
          <div>
            Text lengths: {analysis.pages.map((page) => `${page.page}:${page.text_length}`).join(", ") || "not available"}
          </div>
          <div>Selected: {analysis.pages.map((page) => `${page.page}:${page.selected_strategy ?? "none"}`).join(", ")}</div>
          <div>Usable rows: {analysis.pages.reduce((sum, page) => sum + page.usable_row_count, 0)}</div>
          <div>Math-valid rows: {analysis.pages.reduce((sum, page) => sum + page.math_pass_count, 0)}</div>
        </div>
      )}
      {analysis && analysis.pages.some((page) => page.strategy_scores.length > 0) && (
        <details className="border-b border-slate-100 bg-white/62 px-4 py-3 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium text-slate-700">Extractor strategy scores</summary>
          <div className="mt-2 grid gap-2 md:grid-cols-2">
            {analysis.pages.flatMap((page) =>
              page.strategy_scores.map((score, index) => (
                <div key={`${page.page}-${index}`} className="rounded-xl border border-slate-200 bg-slate-50/80 px-3 py-2">
                  Page {page.page}: {String(score.strategy)} · rows {String(score.rows_found)} · score {String(score.quality_score)}
                </div>
              ))
            )}
          </div>
        </details>
      )}
      {warnings.length > 0 && (
        <div className="space-y-1 border-b border-slate-100 bg-amber-50/85 px-4 py-3 text-xs text-amber-800">
          {warnings.map((warning) => (
            <div key={warning}>{warning}</div>
          ))}
        </div>
      )}
      {analysis && (analysis.rejected_reasons.length > 0 || analysis.sample_rejected_lines.length > 0) && (
        <details className="border-b border-slate-100 bg-white/62 px-4 py-3 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium text-slate-700">Rejected line details</summary>
          <div className="mt-2 space-y-2">
            {analysis.rejected_reasons.map((reason) => (
              <div key={reason}>{reason}</div>
            ))}
            {analysis.sample_rejected_lines.map((line, index) => (
              <pre key={`${line}-${index}`} className="overflow-x-auto rounded-xl bg-slate-50 p-2 font-mono text-[11px] text-slate-700">
                {line}
              </pre>
            ))}
          </div>
        </details>
      )}
      <Table
        compact
        headers={["Line", "Item / SKU", "Description", "Qty", "Unit", "Total", "Extractor", "Strategy", "Confidence", "Quality", "Review", "Warnings"]}
        rows={rows.slice(0, 30).map((row) => [
          row.line_number,
          itemKey(row.barcode, row.item_number, row.sku),
          row.description,
          numberValue(row.quantity),
          money(row.unit_price),
          money(row.line_total),
          row.source_extractor ?? row.source,
          row.source_strategy ?? "",
          <Badge key="confidence" label={percent(row.extraction_confidence)} tone={confidenceTone(row.extraction_confidence, row.needs_review)} />,
          row.extraction_quality_score !== null && row.extraction_quality_score !== undefined ? percent(row.extraction_quality_score) : "",
          row.needs_review ? <Badge key="review" label="Review" tone="amber" /> : <Badge key="review" label="OK" tone="green" />,
          row.warnings.join("; ")
        ])}
      />
    </details>
  );
}

function ManualReviewCard({ row }: { row: ManualReviewItem }) {
  return (
    <details className="glass-card rounded-2xl">
      <summary className="cursor-pointer px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-sm font-semibold text-slate-900">{row.description || "Review extracted row"}</div>
            <div className="mt-1 text-xs text-slate-500">{row.reason}</div>
          </div>
          <Badge label="Manual review" tone="amber" />
        </div>
      </summary>
      <div className="grid gap-3 border-t border-slate-100 p-4 lg:grid-cols-2">
        <RowDetail title="PO row" row={row.po_row} />
        <RowDetail title="Invoice row" row={row.invoice_row} />
        <div className="rounded-xl bg-slate-50/90 p-3 text-sm text-slate-700 lg:col-span-2">{row.suggested_action}</div>
      </div>
    </details>
  );
}

function RowDetail({ title, row }: { title: string; row: NormalizedRow | null }) {
  if (!row) {
    return <div className="rounded-md border border-slate-200 p-3 text-sm text-slate-500">{title}: not matched</div>;
  }
  return (
    <div className="rounded-xl border border-slate-200 bg-white/64 p-3 text-sm">
      <div className="mb-2 font-semibold text-slate-900">{title}</div>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-slate-600">
        <dt>Line</dt>
        <dd>{row.line_number}</dd>
        <dt>Item</dt>
        <dd>{itemKey(row.barcode, row.item_number, row.sku)}</dd>
        <dt>Qty</dt>
        <dd>{numberValue(row.quantity)} {row.unit_of_measure ?? ""}</dd>
        <dt>Unit</dt>
        <dd>{money(row.unit_price)}</dd>
        <dt>Total</dt>
        <dd>{money(row.line_total)}</dd>
        <dt>Raw qty</dt>
        <dd>{row.quantity_raw}</dd>
        <dt>Raw unit</dt>
        <dd>{row.unit_price_raw}</dd>
      </dl>
    </div>
  );
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  return (
    <section className="min-w-0 rounded-2xl">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-slate-950">{title}</h2>
        <span className="rounded-full border border-slate-200 bg-white/72 px-3 py-1 text-xs font-semibold text-slate-600">{count}</span>
      </div>
      {count === 0 ? (
        <div className="glass-card rounded-2xl px-4 py-5 text-sm text-slate-500">No rows in this section.</div>
      ) : (
        children
      )}
    </section>
  );
}

function Table({ headers, rows, compact = false }: { headers: string[]; rows: Array<Array<ReactNode>>; compact?: boolean }) {
  return (
    <div className="table-scroll max-w-full overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
      <table className="min-w-max border-collapse text-left text-sm">
        <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
          <tr>
            {headers.map((header) => (
              <th key={header} className="whitespace-nowrap border-b border-slate-200 px-3 py-3">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="align-top transition hover:bg-slate-50/80">
              {row.map((cell, cellIndex) => (
                <td
                  key={cellIndex}
                  className={`${compact ? "px-3 py-2" : "px-3 py-3"} max-w-[28rem] text-slate-700`}
                >
                  {cell || ""}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Badge({ label, tone }: { label: string; tone: "green" | "amber" | "slate" }) {
  const classes = {
    green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    amber: "bg-amber-50 text-amber-700 ring-amber-200",
    slate: "bg-slate-100 text-slate-700 ring-slate-200"
  };
  return (
    <span className={`inline-flex whitespace-nowrap rounded-full px-2 py-1 text-xs font-medium ring-1 ${classes[tone]}`}>
      {label}
    </span>
  );
}

function MatchSourceBadge({ source }: { source: string }) {
  if (source === "gemma_assisted") return <Badge label="Gemma-assisted" tone="slate" />;
  if (source === "manual_review") return <Badge label="Manual review" tone="amber" />;
  return <Badge label="Rule-based" tone="slate" />;
}

function confidenceTone(value: number | null | undefined, needsReview: boolean): "green" | "amber" | "slate" {
  if (needsReview) return "amber";
  if (value === null || value === undefined) return "slate";
  return value >= 0.85 ? "green" : "amber";
}
