import type {
  AnalysisContext,
  AnalyzeResponse,
  DiscrepancyReport,
  OllamaModelInfo,
  ModelSettings,
  ModelStatus,
  PoVariationRequest,
  PoVariationResponse,
  SavedAnalysis
} from "../types/report";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export async function analyzeFiles(poFile: File, invoiceFile: File, analysisContext?: AnalysisContext): Promise<AnalyzeResponse> {
  const form = new FormData();
  form.append("po_pdf", poFile);
  form.append("invoice_pdf", invoiceFile);
  if (analysisContext) {
    form.append("analysis_context", JSON.stringify(analysisContext));
  }

  const response = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    body: form
  });
  if (!response.ok) {
    const detail = await response.text();
    let message = detail || "Analysis failed.";
    try {
      const parsed = JSON.parse(detail) as { detail?: string };
      message = parsed.detail || message;
    } catch {
      // Keep plain-text backend errors readable.
    }
    throw new Error(message);
  }
  return response.json();
}

export function csvUrl(jobId: string): string {
  return `${API_BASE}/api/jobs/${jobId}/export.csv`;
}

export async function getSavedAnalyses(): Promise<SavedAnalysis[]> {
  return jsonRequest("/api/jobs");
}

export async function getJobReport(jobId: string): Promise<{ job_id: string; status: string; report: DiscrepancyReport | null }> {
  return jsonRequest(`/api/jobs/${jobId}`);
}

export async function getModelSettings(): Promise<ModelSettings> {
  return jsonRequest("/api/settings/model");
}

export async function saveModelSettings(settings: ModelSettings): Promise<ModelSettings> {
  return jsonRequest("/api/settings/model", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings)
  });
}

export async function getModelStatus(): Promise<ModelStatus> {
  return jsonRequest("/api/model/status");
}

export async function getAvailableModels(): Promise<OllamaModelInfo[]> {
  return jsonRequest("/api/model/available");
}

export async function testModelConnection(settings?: ModelSettings): Promise<{ success: boolean; error?: string; response?: unknown }> {
  return jsonRequest("/api/model/test", {
    method: "POST",
    ...(settings
      ? {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(settings)
        }
      : {})
  });
}

export async function findPoVariations(jobId: string, request: PoVariationRequest): Promise<PoVariationResponse> {
  return jsonRequest(`/api/jobs/${jobId}/po-variations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request)
  });
}

async function jsonRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || "Request failed.");
  }
  return response.json();
}
