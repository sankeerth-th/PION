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
import { PoVariationFinder } from "./components/PoVariationFinder";
import { ReportTables } from "./components/ReportTables";
import { SummaryCards } from "./components/SummaryCards";
import { UploadCard } from "./components/UploadCard";
import { AppShell } from "./core/AppShell";
import { DashboardHome } from "./core/DashboardHome";
import type { AppRoute } from "./core/routes";
import { routeFromPath } from "./core/routes";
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
  const [currentPath, setCurrentPath] = useState<AppRoute>(() => routeFromPath(window.location.pathname));

  useEffect(() => {
    const handlePopState = () => setCurrentPath(routeFromPath(window.location.pathname));
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  function navigate(path: AppRoute) {
    if (path !== currentPath) {
      window.history.pushState({}, "", path);
      setCurrentPath(path);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  return (
    <AppShell currentPath={currentPath} onNavigate={navigate}>
      {currentPath === "/" && <DashboardHome onNavigate={navigate} />}
      {currentPath === "/pion" && <PionPage onNavigate={navigate} />}
      {currentPath === "/posters" && <PosterStudioPage />}
      {currentPath === "/settings" && <WarehouseSettingsPage />}
      {currentPath === "/settings/ai" && <AIProviderSettingsPage />}
    </AppShell>
  );
}

function PionPage({ onNavigate }: { onNavigate: (path: AppRoute) => void }) {
  const [poFile, setPoFile] = useState<File | null>(null);
  const [invoiceFile, setInvoiceFile] = useState<File | null>(null);
  const [report, setReport] = useState<DiscrepancyReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [modelSettings, setModelSettings] = useState<ModelSettings | null>(null);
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
    getModelSettings()
      .then(setModelSettings)
      .catch(() => setModelSettings(null));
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

  return (
    <div className="grid min-w-0 gap-7">
        <section className="glass-card rounded-2xl p-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div className="max-w-3xl">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl font-semibold text-slate-950">PION — PO vs Invoice Checker</h2>
                <span className="rounded-full border border-emerald-200 bg-emerald-50/90 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                  Deterministic accounting
                </span>
              </div>
              <p className="mt-2 text-sm leading-6 text-slate-600">
                Upload one purchase order PDF and one invoice PDF. PION extracts rows, compares quantities and prices,
                separates totals/charges, and produces safe PO review sections.
              </p>
            </div>
            <button type="button" onClick={() => onNavigate("/settings/ai")} className="btn-secondary">
              AI Provider Settings
            </button>
          </div>
        </section>

        {savedAnalyses.length > 0 && (
          <details className="glass-card rounded-2xl">
            <summary className="cursor-pointer px-5 py-4 text-sm font-semibold text-slate-900">
              Saved analyses · {savedAnalyses.length}
            </summary>
            <div className="divide-y divide-slate-100/80">
              {savedAnalyses.slice(0, 8).map((item) => (
                <button
                  key={item.job_id}
                  type="button"
                  onClick={() => loadSavedAnalysis(item.job_id)}
                  className="grid w-full gap-2 px-5 py-3 text-left text-sm transition hover:bg-white/70 md:grid-cols-[1fr_auto_auto_auto]"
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

        <section className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-[1fr_1fr_minmax(14rem,16rem)] xl:items-stretch">
          <UploadCard label="Purchase Order PDF" file={poFile} onChange={setPoFile} />
          <UploadCard label="Invoice PDF" file={invoiceFile} onChange={setInvoiceFile} />
          <div className="glass-card flex rounded-2xl p-4 md:col-span-2 xl:col-span-1">
            <button
              type="button"
              disabled={!canAnalyze}
              onClick={handleAnalyze}
              className="btn-primary shimmer-line min-h-32 w-full overflow-hidden px-5 py-4 text-sm"
            >
              <span className="relative z-10 flex h-full min-h-20 flex-col items-center justify-center gap-2">
                {loading && <span className="analysis-spinner" />}
                <span>{loading ? STEPS[stepIndex] : report ? "Re-run analysis" : "Analyze"}</span>
                <span className="text-xs font-medium text-white/72">
                  {loading ? "Local processing" : poFile && invoiceFile ? "Ready when you are" : "Upload both PDFs"}
                </span>
              </span>
            </button>
          </div>
        </section>

        <AnalysisInstructions value={analysisContext} onChange={setAnalysisContext} />

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50/90 px-4 py-3 text-sm font-medium text-red-700 shadow-sm">{error}</div>
        )}

        {loading && (
          <div className="glass-card rounded-2xl p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-slate-900">Analyzing PDFs</div>
                <div className="mt-1 text-sm text-slate-500">Extraction, matching, and report building are running locally.</div>
              </div>
              <span className="rounded-full bg-white/80 px-3 py-1 text-xs font-semibold text-slate-600">{STEPS[stepIndex]}</span>
            </div>
            <ol className="grid gap-2 sm:grid-cols-5">
              {STEPS.map((step, index) => (
                <li
                  key={step}
                  className={`rounded-xl px-3 py-2 text-xs font-semibold transition ${
                    index <= stepIndex ? "bg-slate-950 text-white shadow-sm" : "bg-white/72 text-slate-500"
                  }`}
                >
                  {step}
                </li>
              ))}
            </ol>
            <div className="mt-4 rounded-2xl border border-slate-200/70 bg-white/70 p-3">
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
                className="btn-secondary"
              >
                {copied ? "Copied" : "Copy report"}
              </button>
              <a
                href={csvUrl(report.job_id)}
                className="btn-secondary"
              >
                Export CSV
              </a>
              <button
                type="button"
                onClick={handleAnalyze}
                disabled={!canAnalyze}
                className="btn-secondary"
              >
                Re-run analysis
              </button>
              <button
                type="button"
                onClick={clearJob}
                className="btn-secondary"
              >
                Clear job
              </button>
            </section>
            <ReportTables report={report} />
            <PoVariationFinder jobId={report.job_id} />
          </>
        )}
      </div>
  );
}

function PosterStudioPage() {
  const templates = ["New Arrival Poster", "Back In Stock Poster", "Store Notice", "Product Promo"];
  return (
    <div className="grid min-w-0 gap-5">
      <section className="glass-card rounded-2xl p-5">
        <h2 className="text-xl font-semibold text-slate-950">Image Creation / Poster Studio</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Template-first poster creation with optional AI-generated artwork.
        </p>
        <div className="mt-4 rounded-2xl border border-blue-200 bg-blue-50/75 px-4 py-3 text-sm font-medium text-blue-800">
          OpenAI image generation will be configured server-side in the next step.
        </div>
      </section>
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {templates.map((template) => (
          <div key={template} className="glass-card rounded-2xl p-5">
            <div className="text-sm font-semibold text-slate-950">{template}</div>
            <p className="mt-2 text-sm leading-6 text-slate-600">Coming soon as a local workflow scaffold.</p>
          </div>
        ))}
      </section>
    </div>
  );
}

function WarehouseSettingsPage() {
  const stores = [
    {
      name: "Novelty King Collierville",
      address: "325 S Byhalia Rd, Collierville, TN 38017"
    },
    {
      name: "Novelty King Memphis",
      address: "3090 Broad Ave, Memphis, TN 38112"
    }
  ];
  return (
    <div className="grid min-w-0 gap-5">
      <section className="glass-card rounded-2xl p-5">
        <h2 className="text-xl font-semibold text-slate-950">Warehouse Settings</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Store profiles and brand assets will live here as the platform grows.
        </p>
      </section>
      <section className="grid gap-4 md:grid-cols-2">
        {stores.map((store) => (
          <div key={store.name} className="glass-card rounded-2xl p-5">
            <h3 className="text-base font-semibold text-slate-950">{store.name}</h3>
            <p className="mt-2 text-sm text-slate-600">{store.address}</p>
            <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white/55 px-4 py-5 text-sm text-slate-500">
              Logo and brand asset placeholder
            </div>
          </div>
        ))}
      </section>
    </div>
  );
}

function AIProviderSettingsPage() {
  const [modelSettings, setModelSettings] = useState<ModelSettings | null>(null);
  const [modelStatus, setModelStatus] = useState<ModelStatus | null>(null);
  const [modelSaving, setModelSaving] = useState(false);
  const [modelTesting, setModelTesting] = useState(false);
  const [modelMessage, setModelMessage] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getModelSettings(), getModelStatus()])
      .then(([settings, status]) => {
        setModelSettings(settings);
        setModelStatus(status);
      })
      .catch(() => setModelMessage("Local model settings are unavailable."));
  }, []);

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

  async function testModel() {
    setModelTesting(true);
    setModelMessage(null);
    try {
      const result = await testModelConnection(modelSettings ?? undefined);
      setModelStatus(await getModelStatus());
      setModelMessage(result.success ? "Local model responded." : result.error ?? "Local model unavailable.");
    } catch (err) {
      setModelMessage(err instanceof Error ? err.message : "Could not test local model.");
    } finally {
      setModelTesting(false);
    }
  }

  return (
    <div className="grid min-w-0 gap-5">
      <section className="glass-card rounded-2xl p-5">
        <h2 className="text-xl font-semibold text-slate-950">AI Provider Settings</h2>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Local Ollama settings remain advisory for PION. Future OpenAI image generation will be configured server-side
          and is not active in this build.
        </p>
        <div className="mt-4 grid gap-3 md:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white/62 p-4">
            <div className="text-sm font-semibold text-slate-950">OpenAI API</div>
            <p className="mt-2 text-sm text-slate-600">Not configured.</p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white/62 p-4">
            <div className="text-sm font-semibold text-slate-950">Image generation</div>
            <p className="mt-2 text-sm text-slate-600">Coming soon.</p>
          </div>
        </div>
      </section>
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
    </div>
  );
}

function displayTotalForText(value: DiscrepancyReport["summary"]["po_total"], source: string): string {
  if (source === "unavailable") return "Unavailable";
  const formatted = money(value) || "Not found";
  return source === "line_sum" ? `${formatted} using line-item sum` : formatted;
}
