import { useEffect, useMemo, useState } from "react";
import {
  generatePosterImage,
  getImageCreationAuthStatus,
  getImageCreationStatus,
  imageCreationLogin,
  imageCreationLogout
} from "../../lib/api";
import { STORE_PROFILES } from "../../lib/storeProfiles";
import { GeneratedImageGallery } from "./components/GeneratedImageGallery";
import { ImageCreationLogin } from "./components/ImageCreationLogin";
import { ImageGenerationProgress } from "./components/ImageGenerationProgress";
import { ImageUploadGrid } from "./components/ImageUploadGrid";
import type { ImageCreationStatus, ImageGenerationResponse, PosterIntent, PosterPrefill, PosterStoreKey } from "./types";

const prefillKey = "pion.poster.prefill";
const defaultPrompt =
  "Create a new arrival product display image for these uploaded product photos. Clean white/premium background, keep the product packaging accurate, use Novelty King branding, and make it suitable for WhatsApp.";

const intentOptions: Array<{ value: PosterIntent; label: string }> = [
  { value: "new_arrival", label: "New Arrival" },
  { value: "now_in_stock", label: "Now In Stock" },
  { value: "back_in_stock", label: "Back In Stock" },
  { value: "limited_stock", label: "Limited Stock" },
  { value: "product_promo", label: "Product Promo" },
  { value: "store_notice", label: "Store Notice" }
];

export function PosterStudioPage() {
  const [authenticated, setAuthenticated] = useState(false);
  const [authLoading, setAuthLoading] = useState(true);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [status, setStatus] = useState<ImageCreationStatus | null>(null);
  const [storeKey, setStoreKey] = useState<PosterStoreKey>("memphis");
  const [intent, setIntent] = useState<PosterIntent>("new_arrival");
  const [productGroup, setProductGroup] = useState("");
  const [variations, setVariations] = useState("");
  const [userPrompt, setUserPrompt] = useState(defaultPrompt);
  const [files, setFiles] = useState<File[]>([]);
  const [generating, setGenerating] = useState(false);
  const [result, setResult] = useState<ImageGenerationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState(false);

  useEffect(() => {
    getImageCreationAuthStatus()
      .then((response) => {
        setAuthenticated(response.authenticated);
        if (response.authenticated) {
          refreshStatus();
        }
      })
      .catch(() => setAuthenticated(false))
      .finally(() => setAuthLoading(false));
  }, []);

  useEffect(() => {
    const raw = sessionStorage.getItem(prefillKey);
    if (!raw) return;
    try {
      const prefill = JSON.parse(raw) as PosterPrefill;
      if (prefill.source !== "po_variations") return;
      setImported(true);
      setProductGroup(prefill.product_group);
      setVariations(prefill.variations.join("\n"));
      setUserPrompt(prefill.suggested_prompt || defaultPrompt);
      if (prefill.store_key) setStoreKey(prefill.store_key);
      sessionStorage.removeItem(prefillKey);
    } catch {
      sessionStorage.removeItem(prefillKey);
    }
  }, []);

  const selectedStore = STORE_PROFILES[storeKey];
  const overLimit = Boolean(status && status.remaining_today <= 0);
  const variationList = useMemo(
    () =>
      variations
        .split(/\n|,/)
        .map((value) => value.trim())
        .filter(Boolean),
    [variations]
  );

  async function refreshStatus() {
    try {
      setStatus(await getImageCreationStatus());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load image creation status.");
    }
  }

  async function handleLogin(username: string, password: string) {
    setLoginError(null);
    try {
      await imageCreationLogin(username, password);
      setAuthenticated(true);
      await refreshStatus();
    } catch {
      setLoginError("Invalid username or password.");
    }
  }

  async function logout() {
    await imageCreationLogout();
    setAuthenticated(false);
    setStatus(null);
    setResult(null);
  }

  async function generate(storeOverride?: PosterStoreKey) {
    setError(null);
    setGenerating(true);
    try {
      const selectedStoreKey = storeOverride ?? storeKey;
      const form = new FormData();
      form.append("store_key", selectedStoreKey);
      form.append("intent", intent);
      form.append("product_group", productGroup);
      form.append("variations_json", JSON.stringify(variationList));
      form.append("user_prompt", userPrompt);
      files.forEach((file) => form.append("images", file));
      const response = await generatePosterImage(form);
      setResult(response);
      await refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  if (authLoading) {
    return <section className="surface-card rounded-2xl p-5 text-sm text-slate-600">Checking Poster Studio access.</section>;
  }

  if (!authenticated) {
    return <ImageCreationLogin onLogin={handleLogin} error={loginError} />;
  }

  return (
    <div className="grid min-w-0 gap-5">
      <section className="surface-card rounded-2xl p-5">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold text-slate-950">Image Creation / Poster Studio</h1>
              {imported && (
                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                  Imported from PO Variations
                </span>
              )}
            </div>
            <p className="mt-2 text-sm leading-6 text-slate-600">
              Create warehouse posters and product promo images through the backend. OpenAI keys never reach the browser.
            </p>
          </div>
          <button type="button" className="btn-secondary" onClick={logout}>
            Log out
          </button>
        </div>
        {status && (
          <div className="mt-4 grid gap-3 md:grid-cols-4">
            <Metric label="Model" value={status.model} />
            <Metric label="Images used today" value={`${status.used_today} / ${status.daily_image_limit}`} />
            <Metric label="Remaining" value={String(status.remaining_today)} />
            <Metric label="Logo" value={status.logo_available ? "Uploaded" : "Logo not uploaded yet"} />
          </div>
        )}
        {status && !status.openai_configured && (
          <div className="mt-4 rounded-2xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
            OpenAI is not configured. Add the API key to backend/.env before generating images.
          </div>
        )}
        {overLimit && (
          <div className="mt-4 rounded-2xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            Daily image limit reached for today.
          </div>
        )}
      </section>

      <section className="grid gap-5 xl:grid-cols-[0.92fr_1.08fr]">
        <div className="grid gap-5">
          <section className="surface-card rounded-2xl p-5">
            <h3 className="text-base font-semibold text-slate-950">Store and template</h3>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <label className="grid gap-1 text-sm">
                <span className="font-medium text-slate-700">Store</span>
                <select className="input" value={storeKey} onChange={(event) => setStoreKey(event.target.value as PosterStoreKey)}>
                  <option value="memphis">Novelty King Memphis</option>
                  <option value="collierville">Novelty King Collierville</option>
                </select>
                <span className="text-xs text-slate-500">{selectedStore.address}</span>
              </label>
              <label className="grid gap-1 text-sm">
                <span className="font-medium text-slate-700">Template intent</span>
                <select className="input" value={intent} onChange={(event) => setIntent(event.target.value as PosterIntent)}>
                  {intentOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          </section>
          <ImageUploadGrid files={files} maxFiles={status?.max_input_images_per_run ?? 10} onChange={setFiles} />
        </div>

        <section className="surface-card rounded-2xl p-5">
          <h3 className="text-base font-semibold text-slate-950">Prompt and product context</h3>
          <div className="mt-4 grid gap-4">
            <label className="grid gap-1 text-sm">
              <span className="font-medium text-slate-700">Product group</span>
              <input className="input" value={productGroup} onChange={(event) => setProductGroup(event.target.value)} placeholder="Example: Geek Bar 25K" />
            </label>
            <label className="grid gap-1 text-sm">
              <span className="font-medium text-slate-700">Variations / flavors</span>
              <textarea
                className="input min-h-24"
                value={variations}
                onChange={(event) => setVariations(event.target.value)}
                placeholder="One variation per line, or comma-separated"
              />
            </label>
            <label className="grid gap-1 text-sm">
              <span className="font-medium text-slate-700">Describe what you want the image/poster to look like</span>
              <textarea
                className="input min-h-32"
                value={userPrompt}
                onChange={(event) => setUserPrompt(event.target.value)}
                placeholder={defaultPrompt}
              />
            </label>
            {error && <div className="rounded-2xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void generate()}
                className="btn-primary"
                disabled={generating || overLimit || !status?.openai_configured}
              >
                {generating ? "Creating..." : "Generate Image"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setStoreKey("memphis");
                  void generate("memphis");
                }}
                className="btn-secondary"
                disabled={generating || overLimit || !status?.openai_configured}
              >
                Generate for Novelty King Memphis
              </button>
              <button
                type="button"
                onClick={() => {
                  setStoreKey("collierville");
                  void generate("collierville");
                }}
                className="btn-secondary"
                disabled={generating || overLimit || !status?.openai_configured}
              >
                Generate for Novelty King Collierville
              </button>
            </div>
          </div>
        </section>
      </section>

      {generating && <ImageGenerationProgress />}
      <GeneratedImageGallery result={result} onRegenerate={generate} />
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white/64 px-3 py-2">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-sm font-semibold text-slate-900">{value}</div>
    </div>
  );
}
