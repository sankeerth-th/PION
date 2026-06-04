import { useMemo, useState } from "react";
import { findPoVariations } from "../lib/api";
import { itemKey, money, numberValue, percent } from "../lib/format";
import { STORE_PROFILES, type StoreKey } from "../lib/storeProfiles";
import {
  buildWhatsAppVariationMessage,
  cleanVariationLabel,
  WHATSAPP_MESSAGE_TYPES,
  type WhatsAppMessageType
} from "../lib/whatsappMessages";
import type { PosterPrefill } from "../modules/posters/types";
import type { PoVariationRequest, PoVariationResponse } from "../types/report";

type Props = {
  jobId: string;
  onDirectToImage?: () => void;
};

const defaultRequest: PoVariationRequest = {
  query: "",
  match_mode: "strict",
  require_size_count_match: true,
  use_local_model_advisory: false
};

export function PoVariationFinder({ jobId, onDirectToImage }: Props) {
  const [request, setRequest] = useState<PoVariationRequest>(defaultRequest);
  const [result, setResult] = useState<PoVariationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [messageType, setMessageType] = useState<WhatsAppMessageType>("now_in_stock");
  const [ageFooterOverride, setAgeFooterOverride] = useState<boolean | null>(null);

  const whatsappBase = useMemo(() => {
    if (!result) return null;
    return {
      productGroup: result.detected_group || result.query || request.query,
      variationLabels:
        result.variations.length > 0
          ? result.variations.map((variation) => variation.label)
          : result.rows.map((row) => row.detected_variation),
      rowDescriptions: result.rows.map((row) => row.description_raw)
    };
  }, [request.query, result]);

  const whatsappPreview = useMemo(() => {
    if (!whatsappBase) return null;
    return buildWhatsAppVariationMessage({
      ...whatsappBase,
      store: STORE_PROFILES.memphis,
      messageType,
      includeAgeFooter: ageFooterOverride ?? undefined
    });
  }, [ageFooterOverride, messageType, whatsappBase]);

  const detailedList = useMemo(() => {
    if (!result || result.rows.length === 0) return "";
    return [
      `${result.detected_group || result.query} PO variations:`,
      ...result.rows.map(
        (row, index) =>
          `${index + 1}. ${row.detected_variation} - Qty ${numberValue(row.quantity)} - ${money(row.unit_price) || "unit not found"}`
      )
    ].join("\n");
  }, [result]);

  async function runSearch() {
    if (!request.query.trim()) {
      setMessage("Enter a product group to search PO rows.");
      return;
    }
    setLoading(true);
    setMessage(null);
    try {
      setResult(await findPoVariations(jobId, request));
      setAgeFooterOverride(null);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not search PO variations.");
    } finally {
      setLoading(false);
    }
  }

  async function copyText(text: string, successMessage: string) {
    if (!text) return;
    await navigator.clipboard.writeText(text);
    setMessage(successMessage);
    window.setTimeout(() => setMessage(null), 1800);
  }

  async function copyWhatsApp(storeKey: StoreKey) {
    if (!whatsappBase) return;
    const resultMessage = buildWhatsAppVariationMessage({
      ...whatsappBase,
      store: STORE_PROFILES[storeKey],
      messageType,
      includeAgeFooter: ageFooterOverride ?? whatsappPreview?.classification.age_restricted
    });
    await copyText(
      resultMessage.message,
      storeKey === "memphis" ? "Copied Memphis WhatsApp message." : "Copied Collierville WhatsApp message."
    );
  }

  function downloadCsv() {
    if (!result) return;
    const rows = [
      ["variation", "po_line", "item_or_sku", "description", "quantity", "unit_price", "line_total", "confidence", "warnings"],
      ...result.rows.map((row) => [
        row.detected_variation,
        row.line_number ?? "",
        itemKey(row.barcode, row.item_number, row.sku),
        row.description_raw,
        numberValue(row.quantity),
        money(row.unit_price),
        money(row.line_total),
        percent(row.confidence),
        row.warnings.join("; ")
      ])
    ];
    const csv = rows.map((row) => row.map(csvCell).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `po-variations-${safeFilename(result.query)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  }

  function directToImage() {
    if (!result) return;
    const productGroup = result.detected_group || result.query || request.query;
    const variationLabels =
      result.variations.length > 0
        ? result.variations.map((variation) => variation.label)
        : result.rows.map((row) => row.detected_variation);
    const cleanVariations = variationLabels
      .map((label) => cleanVariationLabel(label, productGroup))
      .filter(Boolean);
    const payload: PosterPrefill = {
      source: "po_variations",
      product_group: productGroup,
      variations: cleanVariations,
      message_type: messageType,
      suggested_prompt: `Create a clean product promo image for ${productGroup}. Use these variations/flavors if text is included: ${cleanVariations.join(", ")}. Keep the look professional for Novelty King. Do not invent prices. Make it WhatsApp-ready.`
    };
    sessionStorage.setItem("pion.poster.prefill", JSON.stringify(payload));
    onDirectToImage?.();
  }

  return (
    <section className="glass-card rounded-2xl p-5">
      <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-950">PO Product Variations / Flavor Finder</h2>
          <p className="mt-1 max-w-3xl text-sm text-slate-600">
            Search PO rows only. Use this to list flavors, variants, sizes, or product types already present in the purchase order.
          </p>
        </div>
        {result && (
          <div className="rounded-2xl border border-slate-200 bg-white/62 px-4 py-3 text-left text-sm text-slate-600 md:text-right">
            <div className="font-semibold text-slate-900">{result.matched_count} PO rows</div>
            <div>Qty {numberValue(result.total_quantity)} · {money(result.total_line_total)}</div>
          </div>
        )}
      </div>

      <div className="mt-5 grid gap-3 lg:grid-cols-[1.4fr_0.8fr_auto_auto] lg:items-end">
        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">Search product group</span>
          <input
            value={request.query}
            onChange={(event) => setRequest((current) => ({ ...current, query: event.target.value }))}
            placeholder="Example: Geek Bar 25K, Lost THC 3 gram, Flying Horse"
            className="input"
          />
        </label>
        <label className="grid gap-1 text-sm">
          <span className="font-medium text-slate-700">Match mode</span>
          <select
            value={request.match_mode}
            onChange={(event) =>
              setRequest((current) => ({ ...current, match_mode: event.target.value as PoVariationRequest["match_mode"] }))
            }
            className="input"
          >
            <option value="strict">Strict: all words must match</option>
            <option value="smart">Smart: safe spacing differences</option>
            <option value="broad">Broad: may include variants</option>
          </select>
        </label>
        <label className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white/62 px-3 py-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={request.require_size_count_match}
            onChange={(event) => setRequest((current) => ({ ...current, require_size_count_match: event.target.checked }))}
          />
          Require size/count tokens
        </label>
        <button
          type="button"
          onClick={runSearch}
          disabled={loading}
          className="btn-primary"
        >
          {loading ? "Searching" : "Find PO Variations"}
        </button>
      </div>

      {message && <div className="mt-3 rounded-2xl bg-white/70 px-3 py-2 text-sm text-slate-700">{message}</div>}

      {result && (
        <div className="mt-5 space-y-4">
          {result.warnings.map((warning) => (
            <div key={warning} className="rounded-2xl border border-amber-200 bg-amber-50/85 px-3 py-2 text-sm text-amber-800">
              {warning}
            </div>
          ))}
          {result.rows.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white/60 px-4 py-5 text-sm text-slate-500">
              No PO rows matched this search. Try Broad mode or check spelling.
            </div>
          ) : (
            <>
              <div className="grid gap-3 md:grid-cols-3">
                <Metric label="Detected product group" value={result.detected_group || result.query} />
                <Metric label="Matched PO quantity" value={numberValue(result.total_quantity)} />
                <Metric label="Matched PO line value" value={money(result.total_line_total)} />
              </div>
              {whatsappPreview && (
                <div className="rounded-2xl border border-slate-200 bg-white/64 p-4">
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="text-sm font-semibold text-slate-950">WhatsApp customer message</div>
                        <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700">
                          Detected category: {whatsappPreview.classification.category_label}
                        </span>
                      </div>
                      <p className="mt-1 text-sm text-slate-600">
                        Customer-ready copy. Uses PO rows only and never adds prices, discounts, or stock counts.
                      </p>
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2 lg:min-w-[26rem]">
                      <label className="grid gap-1 text-sm">
                        <span className="font-medium text-slate-700">Message type</span>
                        <select
                          value={messageType}
                          onChange={(event) => setMessageType(event.target.value as WhatsAppMessageType)}
                          className="input"
                        >
                          {WHATSAPP_MESSAGE_TYPES.map((type) => (
                            <option key={type.value} value={type.value}>
                              {type.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white/72 px-3 py-2 text-sm text-slate-700">
                        <input
                          type="checkbox"
                          checked={ageFooterOverride ?? whatsappPreview.classification.age_restricted}
                          onChange={(event) => setAgeFooterOverride(event.target.checked)}
                        />
                        Include 21+ footer
                      </label>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <button type="button" onClick={() => copyWhatsApp("memphis")} className="btn-secondary">
                      Copy WhatsApp — Novelty King Memphis
                    </button>
                    <button type="button" onClick={() => copyWhatsApp("collierville")} className="btn-secondary">
                      Copy WhatsApp — Novelty King Collierville
                    </button>
                  </div>
                  <details className="mt-3 rounded-xl border border-slate-200 bg-slate-50/80">
                    <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-slate-600">Preview Memphis message</summary>
                    <pre className="whitespace-pre-wrap px-3 pb-3 text-sm leading-6 text-slate-700">{whatsappPreview.message}</pre>
                  </details>
                </div>
              )}
              <div>
                <div className="mb-2 text-sm font-semibold text-slate-900">Detected variations / flavors</div>
                <div className="flex flex-wrap gap-2">
                  {(whatsappPreview?.cleanVariations ?? result.variations.map((variation) => variation.label)).map((label, index) => (
                    <span key={`${label}-${index}`} className="rounded-full border border-slate-200 bg-white/76 px-3 py-1 text-xs font-medium text-slate-700">
                      {label}
                      {result.variations[index]?.quantity !== undefined ? ` · Qty ${numberValue(result.variations[index].quantity)}` : ""}
                    </span>
                  ))}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => copyText(detailedList, "Detailed rows copied.")} className="btn-secondary">
                  Copy detailed rows
                </button>
                <button type="button" onClick={downloadCsv} className="btn-secondary">
                  Export variation CSV
                </button>
                <button type="button" onClick={directToImage} className="btn-secondary">
                  Direct to Image
                </button>
              </div>
              <div className="table-scroll overflow-x-auto rounded-2xl border border-slate-200 bg-white">
                <table className="min-w-full border-collapse text-left text-sm">
                  <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <tr>
                      {["PO line", "Item / SKU", "Description", "Detected variation", "Qty", "Unit", "Total", "Confidence", "Warning / reason"].map(
                        (header) => (
                          <th key={header} className="whitespace-nowrap border-b border-slate-200 px-3 py-3">
                            {header}
                          </th>
                        )
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {result.rows.map((row) => (
                      <tr key={row.row_id} className="align-top transition hover:bg-slate-50/80">
                        <td className="px-3 py-3 text-slate-700">{row.line_number}</td>
                        <td className="px-3 py-3 text-slate-700">{itemKey(row.barcode, row.item_number, row.sku)}</td>
                        <td className="max-w-[28rem] px-3 py-3 text-slate-700">{row.description_raw}</td>
                        <td className="px-3 py-3 font-medium text-slate-900">
                          {cleanVariationLabel(row.detected_variation, result.detected_group || result.query) || "Assorted / review description"}
                        </td>
                        <td className="px-3 py-3 text-slate-700">{numberValue(row.quantity)}</td>
                        <td className="px-3 py-3 text-slate-700">{money(row.unit_price)}</td>
                        <td className="px-3 py-3 text-slate-700">{money(row.line_total)}</td>
                        <td className="px-3 py-3 text-slate-700">{percent(row.confidence)}</td>
                        <td className="max-w-[24rem] px-3 py-3 text-slate-600">{row.warnings.join("; ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white/64 px-3 py-2">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-sm font-semibold text-slate-900">{value || "Not found"}</div>
    </div>
  );
}

function csvCell(value: string): string {
  return `"${value.replace(/"/g, '""')}"`;
}

function safeFilename(value: string): string {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "search";
}
