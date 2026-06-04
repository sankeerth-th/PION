const phrases = [
  "Reading uploaded product images...",
  "Building prompt...",
  "Applying store context...",
  "Generating image...",
  "Preparing preview..."
];

export function ImageGenerationProgress() {
  return (
    <div className="surface-card overflow-hidden rounded-2xl p-5">
      <div className="flex items-center gap-3">
        <span className="analysis-spinner bg-slate-950" />
        <div>
          <div className="text-sm font-semibold text-slate-950">Creating image...</div>
          <div className="mt-1 text-sm text-slate-600">This runs through the backend only.</div>
        </div>
      </div>
      <div className="poster-progress mt-4 grid gap-2">
        {phrases.map((phrase, index) => (
          <div key={phrase} className="poster-progress-line rounded-xl bg-white/70 px-3 py-2 text-sm text-slate-600" style={{ animationDelay: `${index * 0.5}s` }}>
            {phrase}
          </div>
        ))}
      </div>
    </div>
  );
}
