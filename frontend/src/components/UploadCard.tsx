import { fileSize } from "../lib/format";

type UploadCardProps = {
  label: string;
  file: File | null;
  onChange: (file: File | null) => void;
};

export function UploadCard({ label, file, onChange }: UploadCardProps) {
  return (
    <label className="glass-card hover-lift group flex min-h-44 cursor-pointer flex-col justify-between rounded-2xl p-5">
      <span>
        <span className="flex items-center justify-between gap-3">
          <span className="block text-sm font-semibold text-slate-950">{label}</span>
          <span className="rounded-full bg-white/70 px-2.5 py-1 text-xs font-medium text-slate-500">PDF</span>
        </span>
        <span className="mt-1.5 block text-sm text-slate-500">PDF only. The file stays on this Mac.</span>
      </span>
      <span className="mt-6 rounded-2xl border border-dashed border-slate-300/90 bg-white/62 px-4 py-5 text-sm text-slate-600 transition group-hover:border-blue-300 group-hover:bg-blue-50/40">
        {file ? (
          <span>
            <span className="block truncate font-medium text-slate-900">{file.name}</span>
            <span className="mt-1 block text-xs text-slate-500">{fileSize(file.size)}</span>
          </span>
        ) : (
          <span className="font-medium text-slate-700">Choose PDF</span>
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
