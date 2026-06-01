import { useId, useRef, useState } from "react";
import { fileSize } from "../lib/format";

type UploadCardProps = {
  label: string;
  file: File | null;
  onChange: (file: File | null) => void;
};

export function UploadCard({ label, file, onChange }: UploadCardProps) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function chooseFile(nextFile: File | null) {
    if (!nextFile) {
      onChange(null);
      setError(null);
      return;
    }

    const isPdf = nextFile.type === "application/pdf" || nextFile.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) {
      setError("Choose a PDF file.");
      onChange(null);
      if (inputRef.current) inputRef.current.value = "";
      return;
    }

    setError(null);
    onChange(nextFile);
  }

  function removeFile() {
    chooseFile(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <section
      className={`surface-card hover-lift group flex min-h-36 flex-col justify-between rounded-2xl p-4 sm:min-h-40 sm:p-5 ${
        dragging ? "border-blue-300 bg-blue-50/70" : ""
      } ${error ? "border-red-200" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        chooseFile(event.dataTransfer.files?.[0] ?? null);
      }}
    >
      <div>
        <div className="flex items-center justify-between gap-3">
          <label htmlFor={inputId} className="block text-sm font-semibold text-slate-950">
            {label}
          </label>
          <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${file ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>
            {file ? "Ready" : "PDF"}
          </span>
        </div>
        <p className="mt-1.5 text-sm text-slate-500">Drop a PDF here, or choose one from this computer.</p>
      </div>

      <div
        className={`mt-4 rounded-2xl border border-dashed px-4 py-4 text-sm transition sm:mt-5 ${
          error
            ? "border-red-300 bg-red-50 text-red-700"
            : file
              ? "border-emerald-200 bg-emerald-50/70 text-slate-700"
              : "border-slate-300/90 bg-white/70 text-slate-600 group-hover:border-blue-300 group-hover:bg-blue-50/45"
        }`}
      >
        {file ? (
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="truncate font-medium text-slate-900">{file.name}</div>
              <div className="mt-1 text-xs text-slate-500">{fileSize(file.size)}</div>
            </div>
            <button type="button" onClick={removeFile} className="min-h-10 rounded-lg px-2 py-1 text-xs font-semibold text-slate-600 transition hover:bg-white">
              Remove
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            className="min-h-11 rounded-xl bg-slate-950 px-3 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800"
          >
            Choose PDF
          </button>
        )}
        {error && <div className="mt-2 text-xs font-medium text-red-700">{error}</div>}
      </div>
      <input
        id={inputId}
        ref={inputRef}
        className="sr-only"
        type="file"
        accept="application/pdf,.pdf"
        onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
      />
    </section>
  );
}
