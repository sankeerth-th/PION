import { useEffect, useMemo, useState } from "react";
import {
  analyzeFiles,
  csvUrl,
  getJobReport,
  getModelSettings,
  getModelStatus,
  getSavedAnalyses,
  saveModelSettings,
  testModelConnection
} from "./lib/api";
import { money } from "./lib/format";
import { AnalysisInstructions } from "./components/AnalysisInstructions";
import { ModelSettingsPanel } from "./components/ModelSettingsPanel";
import { ReportTables } from "./components/ReportTables";
import { SummaryCards } from "./components/SummaryCards";
import { UploadCard } from "./components/UploadCard";
import type { AnalysisContext, DiscrepancyReport, ModelSettings, ModelStatus, SavedAnalysis } from "./types/report";

const STEPS = ["Uploading", "Extracting", "Normalizing", "Comparing", "Building report"];
const defaultAnalysisContext: AnalysisContext = {
  raw_notes: null,
  include_shipping_policy: "keep_separate",
  discount_policy: "keep_separate",
  tariff_policy: "keep_separate",
  product_group_keywords: [],
  adjustment_type: "none",
  adjustment_amount: null,
  adjustment_quantity: null,
  allocation_method: "none",
  applies_to: "manual_review",
  user_flags: []
};

export default function App() {
  const [poFile, setPoFile] = useState<File | null>(null);
  const [invoiceFile, setInvoiceFile] = useState<File | null>(null);
  const [report, setReport] = useState<DiscrepancyReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [modelSettings, setModelSettings] = useState<ModelSettings | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelStatus | null>(null);
  const [modelSaving, setModelSaving] = useState(false);
  const [modelTesting, setModelTesting] = useState(false);
  const [modelMessage, setModelMessage] = useState<string | null>(null);
  const [savedAnalyses, setSavedAnalyses] = useState<SavedAnalysis[]>([]);
  const [analysisContext, setAnalysisContext] = useState<AnalysisContext>(defaultAnalysisContext);

  const canAnalyze = Boolean(poFile && invoiceFile && !loading);

  useEffect(() => {
    if (!loading) {
      setStepIndex(0);
      return;
    }
    const interval = window.setInterval(() => {
      setStepIndex((current) => Math.min(current + 1, STEPS.length - 1));
    }, 900);
    return () => window.clearInterval(interval);
  }, [loading]);

  useEffect(() => {
    Promise.all([getModelSettings(), getModelStatus()])
      .then(([settings, status]) => {
        setModelSettings(settings);
        setModelStatus(status);
      })
      .catch(() => setModelMessage("Local model settings are unavailable."));
  }, []);

  useEffect(() => {
    refreshSavedAnalyses();
  }, []);

  const thinkingSteps = useMemo(() => {
    const modelMode = modelSettings?.use_extraction_repair || modelSettings?.use_report_model_annotations;
    return [
      "Reading PDF text and word positions.",
      "Building structured rows and checking line math.",
      "Matching exact barcodes, item numbers, and SKUs first.",
      "Checking broad product families for grouped variants.",
      modelMode ? "Using local model assistance only for enabled advisory checks." : "Skipping model calls; deterministic comparison stays fast.",
      "Separating correct, incorrect, grouped, and manual-review rows."
    ];
  }, [modelSettings]);

  const reportText = useMemo(() => {
    if (!report) return "";
    const lines = [
      "Local PO Invoice Checker Report",
      `PO total: ${displayTotalForText(report.summary.po_total, report.summary.po_total_source)}`,
      `Invoice total: ${displayTotalForText(report.summary.invoice_total, report.summary.invoice_total_source)}`,
      `Difference: ${
        report.summary.po_total_source === "unavailable" || report.summary.invoice_total_source === "unavailable"
          ? "Unavailable"
          : money(report.summary.difference)
      }`,
      `PO line sum: ${report.summary.po_line_sum_available ? money(report.summary.po_line_sum) : "Unavailable"}`,
      `Invoice line sum: ${report.summary.invoice_line_sum_available ? money(report.summary.invoice_line_sum) : "Unavailable"}`,
      `PO reported total: ${money(report.summary.po_reported_total) || "not confidently extracted"}`,
      `Invoice reported total: ${money(report.summary.invoice_reported_total) || "not confidently extracted"}`,
      `Matched lines: ${report.summary.matched_lines}`,
      `Mismatches: ${report.summary.mismatches}`,
      `Manual review count: ${report.summary.manual_review_count}`,
      `Main reason: ${report.summary.main_reason}`,
      "",
      "Exact PO changes needed:",
      ...report.exact_po_changes_needed.map((row) => `- ${row.item_key} ${row.description}: ${row.action_needed}`),
      "",
      "Missing on PO:",
      ...report.missing_on_po_present_on_invoice.map((row) => `- ${row.item_key} ${row.description}: ${row.action_needed}`),
      "",
      "Present on PO but missing on invoice:",
      ...report.present_on_po_missing_on_invoice.map((row) => `- ${row.item_key} ${row.description}: ${row.action_needed}`),
      "",
      "Non-money differences:",
      ...report.non_money_changing_differences.map((row) => `- ${row.item_key}: ${row.note}`),
      "",
      "Needs manual review:",
      ...report.needs_manual_review.map((row) => `- ${row.description}: ${row.reason}`),
      "",
      "Business adjustments / user instructions:",
      ...(report.business_adjustments_review.raw_notes ? [`- Notes: ${report.business_adjustments_review.raw_notes}`] : []),
      ...report.business_adjustments_review.items.map((row) => `- ${row.adjustment_type}: ${row.status}. ${row.reason}`),
      ...report.business_adjustments_review.warnings.map((warning) => `- ${warning}`),
      "",
      "Totals / charges review:",
      ...report.totals_charges_review.warnings.map((warning) => `- ${warning}`)
    ];
    return lines.join("\n");
  }, [report]);

  const extractionBlocked = Boolean(report?.summary.main_reason.toLowerCase().includes("extraction failed"));

  async function handleAnalyze() {
    if (!poFile || !invoiceFile) return;
    setLoading(true);
    setError(null);
    setCopied(false);
    try {
      const response = await analyzeFiles(poFile, invoiceFile, analysisContext);
      setReport(response.report);
      refreshSavedAnalyses();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed.");
    } finally {
      setLoading(false);
    }
  }

  async function copyReport() {
    if (!reportText) return;
    await navigator.clipboard.writeText(reportText);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  }

  function clearJob() {
    setReport(null);
    setError(null);
    setCopied(false);
    setPoFile(null);
    setInvoiceFile(null);
  }

  async function saveSettings() {
    if (!modelSettings) return;
    setModelSaving(true);
    setModelMessage(null);
    try {
      const saved = await saveModelSettings(modelSettings);
      setModelSettings(saved);
      setModelStatus(await getModelStatus());
      setModelMessage("Settings saved.");
    } catch (err) {
      setModelMessage(err instanceof Error ? err.message : "Could not save settings.");
    } finally {
      setModelSaving(false);
    }
  }

  async function refreshSavedAnalyses() {
    try {
      setSavedAnalyses(await getSavedAnalyses());
    } catch {
      // Saved analyses are convenience history; upload/analyze should keep working if this fails.
    }
  }

  async function loadSavedAnalysis(jobId: string) {
    setError(null);
    try {
      const response = await getJobReport(jobId);
      setReport(response.report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load saved analysis.");
    }
  }

  async function testModel() {
    setModelTesting(true);
    setModelMessage(null);
    try {
      const result = await testModelConnection();
      setModelStatus(await getModelStatus());
      setModelMessage(result.success ? "Local model responded." : result.error ?? "Local model unavailable.");
    } catch (err) {
      setModelMessage(err instanceof Error ? err.message : "Could not test local model.");
    } finally {
      setModelTesting(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-100">
      <div className="mx-auto flex max-w-7xl flex-col gap-8 px-4 py-6 sm:px-6 lg:px-8">
        <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm font-medium text-slate-500">Local-only PO and invoice matching</p>
            <h1 className="mt-1 text-3xl font-semibold tracking-normal text-slate-950">Local PO Invoice Checker</h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">Upload both PDFs, analyze, then review correct rows, PO edits, grouped products, and manual checks.</p>
          </div>
          <button
            type="button"
            onClick={() => setShowSettings((value) => !value)}
            className="w-fit rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            Local model settings
          </button>
        </header>

        {showSettings && (
          <ModelSettingsPanel
            settings={modelSettings}
            status={modelStatus}
            saving={modelSaving}
            testing={modelTesting}
            message={modelMessage}
            onChange={setModelSettings}
            onSubmit={saveSettings}
            onTest={testModel}
          />
        )}

        {savedAnalyses.length > 0 && (
          <details className="rounded-lg border border-slate-200 bg-white shadow-sm">
            <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-900">
              Saved analyses · {savedAnalyses.length}
            </summary>
            <div className="divide-y divide-slate-100">
              {savedAnalyses.slice(0, 8).map((item) => (
                <button
                  key={item.job_id}
                  type="button"
                  onClick={() => loadSavedAnalysis(item.job_id)}
                  className="grid w-full gap-2 px-4 py-3 text-left text-sm hover:bg-slate-50 md:grid-cols-[1fr_auto_auto_auto]"
                >
                  <span className="font-medium text-slate-800">{item.main_reason || "Saved analysis"}</span>
                  <span className="text-slate-500">Matched {item.matched_lines}</span>
                  <span className="text-slate-500">Review {item.manual_review_count}</span>
                  <span className="text-slate-500">{new Date(item.updated_at).toLocaleString()}</span>
                </button>
              ))}
            </div>
          </details>
        )}

        <section className="grid gap-4 lg:grid-cols-[1fr_1fr_auto] lg:items-stretch">
          <UploadCard label="Purchase Order PDF" file={poFile} onChange={setPoFile} />
          <UploadCard label="Invoice PDF" file={invoiceFile} onChange={setInvoiceFile} />
          <div className="flex rounded-lg border border-slate-200 bg-white p-5 shadow-sm lg:w-64">
            <button
              type="button"
              disabled={!canAnalyze}
              onClick={handleAnalyze}
              className="min-h-28 w-full rounded-md bg-slate-950 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {loading ? STEPS[stepIndex] : report ? "Re-run analysis" : "Analyze"}
            </button>
          </div>
        </section>

        <AnalysisInstructions value={analysisContext} onChange={setAnalysisContext} />

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>
        )}

        {loading && (
          <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-3 text-sm font-medium text-slate-900">Analyzing PDFs</div>
            <ol className="grid gap-2 sm:grid-cols-5">
              {STEPS.map((step, index) => (
                <li
                  key={step}
                  className={`rounded-md px-3 py-2 text-xs font-medium ${
                    index <= stepIndex ? "bg-slate-950 text-white" : "bg-slate-100 text-slate-500"
                  }`}
                >
                  {step}
                </li>
              ))}
            </ol>
            <div className="mt-4 rounded-md bg-slate-50 p-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">Analysis trace</div>
              <ul className="mt-2 grid gap-1 text-sm text-slate-600">
                {thinkingSteps.slice(0, Math.min(stepIndex + 2, thinkingSteps.length)).map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {report && (
          <>
            {extractionBlocked && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800">
                Extraction failed for one document. Do not use this report for PO edits.
              </div>
            )}
            <SummaryCards report={report} />
            <section className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={copyReport}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
              >
                {copied ? "Copied" : "Copy report"}
              </button>
              <a
                href={csvUrl(report.job_id)}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
              >
                Export CSV
              </a>
              <button
                type="button"
                onClick={handleAnalyze}
                disabled={!canAnalyze}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Re-run analysis
              </button>
              <button
                type="button"
                onClick={clearJob}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
              >
                Clear job
              </button>
            </section>
            <ReportTables report={report} />
          </>
        )}
      </div>
    </main>
  );
}

function displayTotalForText(value: DiscrepancyReport["summary"]["po_total"], source: string): string {
  if (source === "unavailable") return "Unavailable";
  const formatted = money(value) || "Not found";
  return source === "line_sum" ? `${formatted} using line-item sum` : formatted;
}
