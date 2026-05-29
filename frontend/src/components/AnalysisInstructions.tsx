import type { AnalysisContext, AdjustmentPolicy } from "../types/report";
import type { ReactNode } from "react";

type Props = {
  value: AnalysisContext;
  onChange: (value: AnalysisContext) => void;
};

const policyOptions: Array<{ value: AdjustmentPolicy; label: string }> = [
  { value: "keep_separate", label: "No, keep separate" },
  { value: "allocate_all_by_quantity", label: "Allocate all by quantity" },
  { value: "allocate_all_by_line_total", label: "Allocate all by line total" },
  { value: "allocate_group_by_quantity", label: "Allocate group by quantity" },
  { value: "allocate_group_by_line_total", label: "Allocate group by line total" },
  { value: "manual_review", label: "Manual review / not sure" }
];

export function AnalysisInstructions({ value, onChange }: Props) {
  function update<K extends keyof AnalysisContext>(key: K, nextValue: AnalysisContext[K]) {
    onChange({ ...value, [key]: nextValue });
  }

  function updateKeywords(text: string) {
    update(
      "product_group_keywords",
      text
        .split(",")
        .map((item) => item.trim())
        .filter(Boolean)
    );
  }

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3">
        <h2 className="text-base font-semibold text-slate-950">Analysis Instructions</h2>
        <p className="mt-1 text-sm text-slate-600">Capture vendor notes before analysis. Only structured values are applied deterministically.</p>
      </div>
      <textarea
        value={value.raw_notes ?? ""}
        onChange={(event) => update("raw_notes", event.target.value || null)}
        placeholder={[
          "Vendor said the $48 discount applies only to Geek Bar 25K.",
          "Do not include shipping in product cost for this invoice.",
          "Flying Horse has $1 discount per box.",
          "Ignore payment/account rows."
        ].join("\n")}
        className="min-h-28 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
      />

      <details className="mt-4 rounded-md border border-slate-200 bg-slate-50">
        <summary className="cursor-pointer px-4 py-3 text-sm font-semibold text-slate-800">Advanced adjustments</summary>
        <div className="grid gap-4 border-t border-slate-200 p-4 md:grid-cols-3">
          <Select label="Include shipping in cost?" value={value.include_shipping_policy} onChange={(next) => update("include_shipping_policy", next as AdjustmentPolicy)} options={policyOptions} />
          <Select label="Include discount in cost?" value={value.discount_policy} onChange={(next) => update("discount_policy", next as AdjustmentPolicy)} options={policyOptions} />
          <Select label="Include tariff/duty in cost?" value={value.tariff_policy} onChange={(next) => update("tariff_policy", next as AdjustmentPolicy)} options={policyOptions} />
          <Field label="Product/group keywords">
            <input
              value={value.product_group_keywords.join(", ")}
              onChange={(event) => updateKeywords(event.target.value)}
              className="input"
              placeholder="Geek Bar 25K, Flying Horse"
            />
          </Field>
          <Select
            label="Adjustment type"
            value={value.adjustment_type}
            onChange={(next) => update("adjustment_type", next as AnalysisContext["adjustment_type"])}
            options={[
              { value: "none", label: "None" },
              { value: "discount", label: "Discount" },
              { value: "shipping", label: "Shipping" },
              { value: "freight", label: "Freight" },
              { value: "tariff", label: "Tariff" },
              { value: "credit", label: "Credit" },
              { value: "missing_quantity", label: "Missing quantity" },
              { value: "missing_item", label: "Missing item" },
              { value: "other", label: "Other" }
            ]}
          />
          <Field label="Adjustment amount">
            <input
              type="number"
              step="0.01"
              value={value.adjustment_amount ?? ""}
              onChange={(event) => update("adjustment_amount", event.target.value || null)}
              className="input"
              placeholder="48.00"
            />
          </Field>
          <Field label="Adjustment quantity">
            <input
              type="number"
              step="1"
              value={value.adjustment_quantity ?? ""}
              onChange={(event) => update("adjustment_quantity", event.target.value || null)}
              className="input"
              placeholder="-1"
            />
          </Field>
          <Select
            label="Allocation method"
            value={value.allocation_method}
            onChange={(next) => update("allocation_method", next as AnalysisContext["allocation_method"])}
            options={[
              { value: "none", label: "None" },
              { value: "by_quantity", label: "By quantity" },
              { value: "by_line_total", label: "By line total" },
              { value: "by_unit", label: "By unit / box" },
              { value: "by_cost", label: "By product cost" },
              { value: "manual_review", label: "Manual review" }
            ]}
          />
          <Select
            label="Applies to"
            value={value.applies_to}
            onChange={(next) => update("applies_to", next as AnalysisContext["applies_to"])}
            options={[
              { value: "manual_review", label: "Manual review" },
              { value: "all_products", label: "All products" },
              { value: "product_group", label: "Product group" }
            ]}
          />
        </div>
      </details>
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

function Select({
  label,
  value,
  onChange,
  options
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: Array<{ value: string; label: string }>;
}) {
  return (
    <Field label={label}>
      <select value={value} onChange={(event) => onChange(event.target.value)} className="input">
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
  );
}
