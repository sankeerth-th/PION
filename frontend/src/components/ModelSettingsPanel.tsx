import type { FormEvent, ReactNode } from "react";
import type { ModelSettings, ModelStatus } from "../types/report";

type Props = {
  settings: ModelSettings | null;
  status: ModelStatus | null;
  saving: boolean;
  testing: boolean;
  message: string | null;
  onChange: (settings: ModelSettings) => void;
  onSubmit: () => void;
  onTest: () => void;
};

export function ModelSettingsPanel({ settings, status, saving, testing, message, onChange, onSubmit, onTest }: Props) {
  if (!settings) {
    return (
      <section className="surface-card rounded-2xl p-5 text-sm text-slate-600">
        Loading settings.
      </section>
    );
  }
  const currentSettings = settings;
  const availableModels = status?.available_models ?? [];
  const selectedModel = settings.selected_model ?? settings.ollama_model_name;
  const recommendedModel = status?.recommended_model ?? settings.recommended_model ?? "gemma3:12b";

  function update<K extends keyof ModelSettings>(key: K, value: ModelSettings[K]) {
    onChange({ ...currentSettings, [key]: value });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit();
  }

  function updateSelectedModel(modelName: string) {
    onChange({ ...currentSettings, ollama_model_name: modelName, selected_model: modelName });
  }

  return (
    <section className="surface-card grid gap-5 rounded-2xl p-4 sm:p-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(18rem,0.8fr)]">
      <form className="space-y-4" onSubmit={submit}>
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold text-slate-950">Local Model</h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">Optional</span>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Choose an installed model for optional wording and review hints.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-end">
          <Field label="Model">
            {availableModels.length > 0 ? (
              <select value={selectedModel} onChange={(event) => updateSelectedModel(event.target.value)} className="input">
                {!availableModels.some((model) => model.name === selectedModel) && (
                  <option value={selectedModel}>{selectedModel} (not installed)</option>
                )}
                {availableModels.map((model) => (
                  <option key={model.name} value={model.name}>
                    {model.name}
                    {model.name === recommendedModel ? " (Recommended)" : ""}
                    {model.parameter_size ? ` · ${model.parameter_size}` : ""}
                  </option>
                ))}
              </select>
            ) : (
              <input
                value={selectedModel}
                onChange={(event) => updateSelectedModel(event.target.value)}
                className="input"
                placeholder={recommendedModel}
              />
            )}
          </Field>

          <label className="flex min-h-11 items-center gap-3 rounded-xl border border-slate-200 bg-white/70 px-3 py-2 text-sm font-medium text-slate-800">
            <input
              type="checkbox"
              checked={settings.use_local_model}
              onChange={(event) => update("use_local_model", event.target.checked)}
              className="h-4 w-4 rounded border-slate-300"
            />
            Enabled
          </label>
        </div>

        <details className="rounded-2xl border border-slate-200/80 bg-white/70">
          <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-800">Advanced local model settings</summary>
          <div className="grid gap-4 border-t border-slate-200/80 p-4 md:grid-cols-2">
            <Field label="Model endpoint">
              <input
                value={settings.ollama_base_url}
                onChange={(event) => update("ollama_base_url", event.target.value)}
                className="input"
                placeholder="http://localhost:11434"
              />
            </Field>
            <Field label="Temperature">
              <input
                type="number"
                step="0.1"
                min="0"
                max="1"
                value={settings.temperature}
                onChange={(event) => update("temperature", Number(event.target.value))}
                className="input"
              />
            </Field>
            <Field label="Context length">
              <input
                type="number"
                min="512"
                value={settings.num_ctx}
                onChange={(event) => update("num_ctx", Number(event.target.value))}
                className="input"
              />
            </Field>
            <Field label="Timeout seconds">
              <input
                type="number"
                min="5"
                value={settings.timeout_seconds}
                onChange={(event) => update("timeout_seconds", Number(event.target.value))}
                className="input"
              />
            </Field>
            <label className="flex min-h-11 items-center gap-3 text-sm font-medium text-slate-800">
              <input
                type="checkbox"
                checked={settings.use_extraction_repair}
                onChange={(event) => update("use_extraction_repair", event.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              Help repair low-confidence rows
            </label>
            <label className="flex min-h-11 items-center gap-3 text-sm font-medium text-slate-800">
              <input
                type="checkbox"
                checked={settings.use_report_model_annotations}
                onChange={(event) => update("use_report_model_annotations", event.target.checked)}
                className="h-4 w-4 rounded border-slate-300"
              />
              Add review notes
            </label>
            <Field label="Max repaired rows per document">
              <input
                type="number"
                min="0"
                max="50"
                value={settings.max_extraction_repair_rows}
                onChange={(event) => update("max_extraction_repair_rows", Number(event.target.value))}
                className="input"
              />
            </Field>
          </div>
        </details>

        <div className="rounded-2xl border border-slate-200 bg-slate-50/80 px-3 py-2 text-sm text-slate-600">
          PO edits and totals are still calculated by the app.
        </div>

        <div className="flex flex-wrap gap-3">
          <button type="submit" className="btn-primary" disabled={saving}>
            {saving ? "Saving..." : "Save settings"}
          </button>
          <button type="button" className="btn-secondary" onClick={onTest} disabled={testing || saving}>
            {testing ? "Testing..." : "Test model"}
          </button>
        </div>
        {message && <p className="text-sm text-slate-600">{message}</p>}
      </form>

      <div className="rounded-2xl border border-slate-200/80 bg-white/62 p-4">
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-sm font-semibold text-slate-950">Status</h3>
          <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${status?.reachable ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>
            {status?.reachable ? "Reachable" : "Not reachable"}
          </span>
        </div>
        <dl className="mt-4 space-y-3 text-sm">
          <StatusRow label="Enabled" value={status?.enabled ? "Yes" : "No"} />
          <StatusRow label="Reachable" value={status?.reachable ? "Yes" : "No"} warning={!status?.reachable} />
          <StatusRow label="Model" value={status?.selected_model ?? status?.model_name ?? selectedModel} />
          <StatusRow
            label="Installed"
            value={status?.selected_model_available ? "Available" : "Not detected"}
            warning={Boolean(status && !status.selected_model_available)}
          />
          <StatusRow label="Loaded" value={status?.model_loaded ? "Loaded" : "Not detected"} />
          <StatusRow label="Last tested" value={status?.last_tested_at ?? "Not tested"} />
        </dl>
        {status?.message && (
          <div className="mt-4 rounded-2xl border border-slate-200 bg-slate-50/85 px-3 py-2 text-sm text-slate-700">
            {status.message}
          </div>
        )}
        {status?.warnings?.slice(0, 2).map((warning) => (
          <div key={warning} className="mt-3 rounded-2xl border border-blue-100 bg-blue-50/75 px-3 py-2 text-sm text-blue-800">
            {shortWarning(warning)}
          </div>
        ))}
        {status?.error && (
          <div className="mt-4 rounded-2xl border border-amber-200 bg-amber-50/85 px-3 py-2 text-sm text-amber-800">
            {status.error}
          </div>
        )}
      </div>
    </section>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      {label}
      <div className="mt-1">{children}</div>
    </label>
  );
}

function StatusRow({ label, value, warning = false }: { label: string; value: string; warning?: boolean }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-start gap-3">
      <dt className="text-slate-500">{label}</dt>
      <dd className={`${warning ? "font-medium text-amber-700" : "font-medium text-slate-800"} min-w-0 break-words text-right`}>{value}</dd>
    </div>
  );
}

function shortWarning(warning: string) {
  if (warning.includes("recommended local model")) {
    return "gemma3:12b is recommended, but the selected installed model can be used.";
  }
  return warning;
}
