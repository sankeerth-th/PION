from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from app.models.schemas import DocumentType, NormalizedRow, RawRow, TotalRow
from app.normalization.money import parse_money, round_money
from app.normalization.text import clean_barcode, clean_identifier, display_text, normalize_description


LINE_KEYS = ("line", "line no", "line number", "#")
ITEM_KEYS = ("item", "item no", "item number", "product", "product id", "vendor item")
BARCODE_KEYS = ("barcode", "bar code", "upc", "ean", "gtin")
SKU_KEYS = ("sku", "stock", "stock no", "part", "part no")
DESC_KEYS = ("description", "desc", "item description", "product description", "name")
QTY_KEYS = ("qty", "quantity", "ordered", "shipped", "units")
UNIT_PRICE_KEYS = ("unit price", "price", "cost", "rate", "unit cost")
LINE_TOTAL_KEYS = ("line total", "total", "amount", "extended", "extension", "ext price")

TOTAL_LABELS: tuple[tuple[str, str], ...] = (
    ("grand_total", "grand total"),
    ("grand_total", "invoice total"),
    ("amount_due", "amount due"),
    ("balance_due", "balance due"),
    ("previous_balance", "previous balance"),
    ("subtotal", "sub total"),
    ("subtotal", "subtotal"),
    ("discount", "discount"),
    ("discount", "promo"),
    ("discount", "allowance"),
    ("discount", "rebate"),
    ("tax", "tax"),
    ("tax", "sales tax"),
    ("freight", "freight"),
    ("shipping", "shipping"),
    ("freight", "delivery"),
    ("freight", "fuel surcharge"),
    ("tariff", "tariff"),
    ("duty", "customs duty"),
    ("duty", "duty"),
    ("duty", "customs"),
    ("tariff", "import fee"),
    ("deposit", "deposit"),
    ("credit", "credit"),
    ("credit", "credit memo"),
    ("adjustment", "adjustment"),
    ("payment_type", "payment type"),
    ("payment", "payment"),
    ("payment", "paid"),
    ("on_account", "on account sale"),
    ("on_account", "on account"),
)


@dataclass
class QuantityParse:
    value: Decimal | None
    unit_of_measure: str | None = None
    case_pack: Decimal | None = None


@dataclass
class NormalizationResult:
    rows: list[NormalizedRow]
    totals: list[TotalRow]
    warnings: list[str]


def parse_quantity(value: object) -> Decimal | None:
    return parse_quantity_details(value).value


def parse_quantity_details(value: object) -> QuantityParse:
    if value is None:
        return QuantityParse(None)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "--"}:
        return QuantityParse(None)

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    text = text.replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return QuantityParse(None)
    try:
        quantity = Decimal(match.group(0))
    except InvalidOperation:
        return QuantityParse(None)
    if negative and quantity > 0:
        quantity = -quantity

    unit_text = text[match.end() :].strip()
    unit = None
    if unit_text:
        unit_match = re.match(r"([A-Za-z]{1,12})", unit_text)
        if unit_match:
            unit = unit_match.group(1).upper()
    case_pack = None
    pack_match = re.search(r"(?:case|cs|pack|pk)\s*(?:of\s*)?(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    if pack_match:
        try:
            case_pack = Decimal(pack_match.group(1))
        except InvalidOperation:
            case_pack = None
    return QuantityParse(quantity, unit, case_pack)


def normalize_document(raw_rows: list[RawRow], document_type: DocumentType, job_id: str | None = None) -> NormalizationResult:
    rows: list[NormalizedRow] = []
    totals: list[TotalRow] = []
    warnings: list[str] = []

    for index, raw in enumerate(raw_rows):
        columns = {str(key).strip().lower(): value for key, value in raw.columns.items() if key is not None}
        total_row = _total_row(raw, columns, document_type, job_id)
        if total_row:
            totals.append(total_row)
            continue
        if _is_non_product_row(raw, columns):
            continue

        normalized = _normalize_product_row(raw, columns, document_type, job_id, index)
        if normalized.description or normalized.item_number or normalized.barcode or normalized.sku:
            rows.append(normalized)
            warnings.extend(normalized.warnings)

    _add_duplicate_identifier_warnings(rows)
    return NormalizationResult(rows=rows, totals=totals, warnings=_dedupe(warnings))


def normalize_rows(raw_rows: list[RawRow], document_type: DocumentType) -> list[NormalizedRow]:
    return normalize_document(raw_rows, document_type).rows


def _normalize_product_row(
    raw: RawRow, columns: dict[str, Any], document_type: DocumentType, job_id: str | None, index: int
) -> NormalizedRow:
    description_raw = _first(columns, DESC_KEYS)
    if not description_raw and raw.raw_text:
        description_raw = _guess_description(raw.raw_text)

    quantity_raw = _first(columns, QTY_KEYS)
    unit_price_raw = _first(columns, UNIT_PRICE_KEYS)
    line_total_raw = _first(columns, LINE_TOTAL_KEYS)
    quantity_info = parse_quantity_details(quantity_raw)
    unit_price = parse_money(unit_price_raw)
    line_total = parse_money(line_total_raw)
    calculated = None
    warnings = list(raw.warnings)

    if quantity_info.value is not None and unit_price is not None:
        calculated = round_money(quantity_info.value * unit_price)
        if line_total is None:
            line_total = calculated
        elif calculated is not None and abs(line_total - calculated) > Decimal("0.02"):
            warnings.append("Line total does not equal quantity x unit price.")

    if quantity_info.value is None:
        warnings.append("Missing quantity.")
    if unit_price is None:
        warnings.append("Missing unit price.")
    if line_total is None:
        warnings.append("Missing line total.")
    if raw.confidence < 0.7:
        warnings.append("Low extraction confidence.")
    if any("wrapped description" in warning.lower() for warning in warnings):
        warnings.append("Possible wrapped description.")

    item_number_raw = _first(columns, ITEM_KEYS)
    barcode_raw = _first(columns, BARCODE_KEYS)
    sku_raw = _first(columns, SKU_KEYS)
    item_number = clean_identifier(item_number_raw)
    barcode = clean_barcode(barcode_raw)
    sku = clean_identifier(sku_raw)

    if not any([item_number, barcode, sku]):
        item_number = _guess_identifier(raw.raw_text or display_text(description_raw))

    description = display_text(description_raw)
    description_norm = normalize_description(description)
    needs_review = bool(warnings) or raw.confidence < 0.7
    return NormalizedRow(
        job_id=job_id,
        document_type=document_type,
        source=raw.source,
        source_extractor=raw.source_extractor or raw.source,
        source_strategy=raw.source_strategy,
        extraction_quality_score=raw.quality_score,
        line_number=display_text(_first(columns, LINE_KEYS)) or str(index + 1),
        item_number_raw=display_text(item_number_raw) or None,
        item_number=item_number,
        barcode_raw=display_text(barcode_raw) or None,
        barcode=barcode,
        sku_raw=display_text(sku_raw) or None,
        sku=sku,
        description_raw=description,
        description_norm=description_norm,
        description=description,
        normalized_description=description_norm,
        quantity_raw=display_text(quantity_raw) or None,
        quantity=quantity_info.value,
        unit_price_raw=display_text(unit_price_raw) or None,
        unit_price=unit_price,
        line_total_raw=display_text(line_total_raw) or None,
        line_total=line_total,
        calculated_line_total=calculated,
        unit_of_measure=quantity_info.unit_of_measure,
        case_pack=quantity_info.case_pack,
        page=raw.page,
        row_index=raw.row_index,
        raw=raw.columns,
        raw_row_json=raw.model_dump(mode="json"),
        bbox=raw.bbox,
        extraction_confidence=raw.confidence,
        needs_review=needs_review,
        warnings=_dedupe(warnings),
    )


def _total_row(raw: RawRow, columns: dict[str, Any], document_type: DocumentType, job_id: str | None) -> TotalRow | None:
    text = " ".join(str(value) for value in columns.values() if value is not None).strip()
    lowered = text.lower()
    compact_values = {str(value).strip().lower() for value in columns.values() if value is not None}
    kind = None
    label = ""
    for candidate_kind, candidate_label in TOTAL_LABELS:
        if candidate_label in lowered:
            kind = candidate_kind
            label = candidate_label
            break
    if not kind and ("total" in compact_values or str(columns.get("item", "")).strip().upper() == "TOTAL"):
        kind = "grand_total"
        label = "total"
    if not kind:
        return None
    if _has_reliable_product_values(columns) and kind not in {"grand_total", "subtotal", "amount_due", "balance_due"}:
        return None
    amounts = re.findall(r"\(?-?\$?\d[\d,]*(?:\.\d{2})?\)?", text)
    amount = parse_money(amounts[-1]) if amounts else None
    return TotalRow(
        job_id=job_id,
        document_type=document_type,
        kind=kind,  # type: ignore[arg-type]
        label=label.title(),
        raw_value=amounts[-1] if amounts else None,
        amount=amount,
        page=raw.page,
        row_index=raw.row_index,
        source_extractor=raw.source_extractor or raw.source,
        confidence=raw.confidence,
        warnings=[] if amount is not None else ["Totals row found but amount was unreadable."],
        raw_row_json=raw.model_dump(mode="json"),
    )


def _is_non_product_row(raw: RawRow, columns: dict[str, Any]) -> bool:
    text = " ".join(str(value) for value in columns.values() if value is not None).strip().lower()
    if not text:
        return True
    if re.fullmatch(r"(page\s*)?\d+\s*(of\s*\d+)?", text):
        return True
    address_terms = ("ship to", "bill to", "vendor", "address", "phone", "fax")
    if any(term in text for term in address_terms) and not re.search(r"\d+\.\d{2}", text):
        return True
    header_terms = ("description", "quantity", "unit price", "line total", "item")
    return sum(1 for term in header_terms if term in text) >= 3 and not re.search(r"\d+\.\d{2}", text)


def _has_reliable_product_values(columns: dict[str, Any]) -> bool:
    return bool(_first(columns, QTY_KEYS) and _first(columns, UNIT_PRICE_KEYS) and _first(columns, LINE_TOTAL_KEYS))


def _first(columns: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in columns and str(columns[key]).strip():
            return columns[key]
    for column_key, value in columns.items():
        for key in keys:
            if key in column_key and str(value).strip():
                return value
    return None


def _guess_identifier(text: str) -> str | None:
    candidates = re.findall(r"\b[A-Z0-9][A-Z0-9._\-]{3,}\b", text.upper())
    for candidate in candidates:
        if not re.fullmatch(r"\d+(?:\.\d+)?", candidate):
            return clean_identifier(candidate)
    return None


def _guess_description(text: str) -> str:
    cleaned = re.sub(r"\$?\d+(?:,\d{3})*(?:\.\d{2})?", " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _add_duplicate_identifier_warnings(rows: list[NormalizedRow]) -> None:
    seen: dict[str, list[NormalizedRow]] = {}
    for row in rows:
        key = row.barcode or row.item_number or row.sku
        if key:
            seen.setdefault(key, []).append(row)
    for key_rows in seen.values():
        if len(key_rows) > 1:
            for row in key_rows:
                row.warnings.append("Duplicate identifier in same document.")
                row.needs_review = True


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
