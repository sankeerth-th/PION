import { fileSize } from "../lib/format";

type UploadCardProps = {
  label: string;
  file: File | null;
  onChange: (file: File | null) => void;
};

export function UploadCard({ label, file, onChange }: UploadCardProps) {
  return (
    <label className="flex min-h-40 cursor-pointer flex-col justify-between rounded-lg border border-slate-200 bg-white p-5 shadow-sm transition hover:border-slate-300">
      <span>
        <span className="block text-sm font-semibold text-slate-900">{label}</span>
        <span className="mt-1 block text-sm text-slate-500">PDF only. The file stays on this Mac.</span>
      </span>
      <span className="mt-6 rounded-md border border-dashed border-slate-300 bg-slate-50 px-4 py-5 text-sm text-slate-600">
        {file ? (
          <span>
            <span className="block truncate font-medium text-slate-900">{file.name}</span>
            <span className="mt-1 block text-xs text-slate-500">{fileSize(file.size)}</span>
          </span>
        ) : (
          <span>Choose PDF</span>
        )}
      </span>
      <input
        className="sr-only"
        type="file"
        accept="application/pdf,.pdf"
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
      />
    </label>
  );
}
