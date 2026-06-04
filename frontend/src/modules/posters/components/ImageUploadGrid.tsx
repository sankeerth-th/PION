type Props = {
  files: File[];
  maxFiles: number;
  onChange: (files: File[]) => void;
};

const allowedTypes = new Set(["image/png", "image/jpeg", "image/jpg", "image/webp"]);

export function ImageUploadGrid({ files, maxFiles, onChange }: Props) {
  function addFiles(nextFiles: FileList | null) {
    if (!nextFiles) return;
    const accepted = Array.from(nextFiles).filter((file) => allowedTypes.has(file.type));
    onChange([...files, ...accepted].slice(0, maxFiles));
  }

  return (
    <section className="surface-card rounded-2xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-950">Product images</h3>
          <p className="mt-1 text-sm text-slate-600">Upload PNG, JPG, JPEG, or WEBP product photos.</p>
        </div>
        <span className="rounded-full border border-slate-200 bg-white/70 px-3 py-1 text-xs font-semibold text-slate-600">
          {files.length} / {maxFiles} images selected
        </span>
      </div>
      <label className="mt-4 flex min-h-28 cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/55 px-4 py-5 text-center text-sm text-slate-600 transition hover:bg-white/80">
        <span className="font-semibold text-slate-900">Choose product images</span>
        <span className="mt-1">Backend enforces the {maxFiles}-image run limit.</span>
        <input
          type="file"
          accept="image/png,image/jpeg,image/jpg,image/webp"
          multiple
          className="sr-only"
          onChange={(event) => {
            addFiles(event.target.files);
            event.target.value = "";
          }}
        />
      </label>
      {files.length > 0 && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {files.map((file, index) => (
            <ImageThumb key={`${file.name}-${index}`} file={file} onRemove={() => onChange(files.filter((_, fileIndex) => fileIndex !== index))} />
          ))}
        </div>
      )}
    </section>
  );
}

function ImageThumb({ file, onRemove }: { file: File; onRemove: () => void }) {
  const [url, setUrl] = useState("");

  useEffect(() => {
    const nextUrl = URL.createObjectURL(file);
    setUrl(nextUrl);
    return () => URL.revokeObjectURL(nextUrl);
  }, [file]);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white/70 p-2">
      {url && <img src={url} alt={file.name} className="h-28 w-full rounded-xl object-cover" />}
      <div className="mt-2 min-w-0 truncate text-xs font-medium text-slate-700">{file.name}</div>
      <button type="button" className="mt-2 text-xs font-semibold text-red-600" onClick={onRemove}>
        Remove
      </button>
    </div>
  );
}
import { useEffect, useState } from "react";
