import type { ImageGenerationResponse } from "../types";

type Props = {
  result: ImageGenerationResponse | null;
  onRegenerate: () => void;
};

export function GeneratedImageGallery({ result, onRegenerate }: Props) {
  if (!result) return null;
  return (
    <section className="surface-card rounded-2xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-950">Generated images</h3>
          <p className="mt-1 text-sm text-slate-600">Saved locally and served through protected backend URLs.</p>
        </div>
        <button type="button" onClick={onRegenerate} className="btn-secondary">
          Regenerate
        </button>
      </div>
      {result.warnings.map((warning) => (
        <div key={warning} className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {warning}
        </div>
      ))}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {result.images.map((image) => (
          <figure key={image.image_id} className="rounded-2xl border border-slate-200 bg-white/70 p-3">
            <img src={image.url} alt="Generated poster preview" className="w-full rounded-xl object-contain" />
            <figcaption className="mt-3 flex flex-wrap gap-2">
              <a className="btn-secondary" href={image.url} download={image.filename}>
                Download
              </a>
              <button type="button" className="btn-secondary" onClick={() => navigator.clipboard.writeText(image.url)}>
                Copy local link
              </button>
            </figcaption>
          </figure>
        ))}
      </div>
      <details className="mt-4 rounded-2xl border border-slate-200 bg-slate-50/80">
        <summary className="cursor-pointer px-3 py-2 text-sm font-semibold text-slate-700">Prompt used</summary>
        <pre className="whitespace-pre-wrap px-3 pb-3 text-sm leading-6 text-slate-700">{result.prompt_used}</pre>
      </details>
    </section>
  );
}
