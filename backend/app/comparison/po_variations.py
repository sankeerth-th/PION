from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.models.schemas import NormalizedRow
from app.normalization.money import round_money


MatchMode = Literal["strict", "smart", "broad"]


class PoVariationRequest(BaseModel):
    query: str = Field(default="", max_length=200)
    match_mode: MatchMode = "strict"
    require_size_count_match: bool = True
    use_local_model_advisory: bool = False


class PoVariation(BaseModel):
    label: str
    quantity: Decimal
    row_count: int
    confidence: float
    source: str = "rule"


class PoVariationRow(BaseModel):
    row_id: str
    line_number: str | None = None
    item_number: str | None = None
    barcode: str | None = None
    sku: str | None = None
    description_raw: str
    description_norm: str
    detected_variation: str
    quantity: Decimal | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None
    confidence: float
    warnings: list[str] = Field(default_factory=list)


class PoVariationResponse(BaseModel):
    query: str
    source_document: Literal["po"] = "po"
    match_mode: MatchMode
    matched_count: int
    total_quantity: Decimal
    total_line_total: Decimal
    detected_group: str
    variations: list[PoVariation] = Field(default_factory=list)
    rows: list[PoVariationRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    model_advisory: dict[str, object] | None = None


_STOP_WORDS = {"and", "or", "the", "a", "an", "of", "for", "with"}
_NON_PRODUCT_TERMS = (
    "sub total",
    "subtotal",
    "grand total",
    "invoice total",
    "amount due",
    "balance due",
    "payment",
    "payment type",
    "on account",
    "account sale",
    "shipping",
    "freight",
    "tax",
    "tariff",
    "duty",
    "discount",
    "credit",
    "deposit",
    "adjustment",
)


def find_po_variations(rows: list[NormalizedRow], request: PoVariationRequest) -> PoVariationResponse:
    query = request.query.strip()
    warnings: list[str] = []
    if request.use_local_model_advisory:
        warnings.append("Local model advisory is not required for this finder yet; returning rule-based PO-only results.")
    if not query:
        return _empty_response(request, "Enter a product group search to find PO variations.", warnings)

    po_rows = [row for row in rows if row.document_type == "po" and not _looks_non_product(row)]
    if not po_rows:
        return _empty_response(request, "No PO rows are available for variation search.", warnings)

    query_norm = _normalize_search_text(query)
    query_tokens = _meaningful_tokens(query_norm)
    query_identity = _identity_tokens(query_norm)
    if not query_tokens:
        return _empty_response(request, "Search did not include enough product words.", warnings)

    matched: list[PoVariationRow] = []
    for row in po_rows:
        row_text = _row_search_text(row)
        row_norm = _normalize_search_text(row_text)
        include, reason = _matches(query_tokens, query_identity, row_norm, request.match_mode)
        if not include:
            continue
        variation, variation_confidence, variation_warnings = _extract_variation(row.description_raw or row.description, query_norm, query_identity)
        confidence = min(_match_confidence(request.match_mode), variation_confidence)
        row_warnings = list(row.warnings)
        if reason:
            row_warnings.append(reason)
        row_warnings.extend(variation_warnings)
        matched.append(
            PoVariationRow(
                row_id=row.id,
                line_number=row.line_number,
                item_number=row.item_number,
                barcode=row.barcode,
                sku=row.sku,
                description_raw=row.description_raw or row.description,
                description_norm=row.description_norm or row.normalized_description,
                detected_variation=variation,
                quantity=row.quantity,
                unit_price=row.unit_price,
                line_total=row.line_total,
                confidence=confidence,
                warnings=_dedupe(row_warnings),
            )
        )

    if not matched:
        warnings.append("No PO rows matched this search. Try Broad mode or check spelling.")

    if request.match_mode == "broad":
        identity_groups = {_identity_signature(_normalize_search_text(row.description_raw)) for row in matched}
        identity_groups.discard("")
        if len(identity_groups) > 1:
            warnings.append(
                "This search may include multiple product families. Use Strict mode or include size/count/model like 25K, 3g, or 12CT."
            )

    total_quantity = sum((row.quantity or Decimal("0")) for row in matched)
    total_line_total = round_money(sum((row.line_total or Decimal("0")) for row in matched)) or Decimal("0.00")
    return PoVariationResponse(
        query=query,
        match_mode=request.match_mode,
        matched_count=len(matched),
        total_quantity=total_quantity,
        total_line_total=total_line_total,
        detected_group=_display_group(query_norm),
        variations=_aggregate_variations(matched),
        rows=matched,
        warnings=_dedupe(warnings),
        model_advisory=None,
    )


def _empty_response(request: PoVariationRequest, warning: str, existing_warnings: list[str] | None = None) -> PoVariationResponse:
    warnings = list(existing_warnings or [])
    warnings.append(warning)
    return PoVariationResponse(
        query=request.query.strip(),
        match_mode=request.match_mode,
        matched_count=0,
        total_quantity=Decimal("0"),
        total_line_total=Decimal("0.00"),
        detected_group=_display_group(_normalize_search_text(request.query)),
        warnings=_dedupe(warnings),
        model_advisory=None,
    )


def _matches(query_tokens: list[str], query_identity: dict[str, set[str]], row_norm: str, match_mode: MatchMode) -> tuple[bool, str | None]:
    row_tokens = set(_meaningful_tokens(row_norm))
    row_identity = _identity_tokens(row_norm)
    for category, query_values in query_identity.items():
        row_values = row_identity.get(category, set())
        if query_values and row_values and row_values.isdisjoint(query_values):
            return False, None
        if query_values and not query_values.issubset(row_values):
            return False, None

    if match_mode in {"strict", "smart"}:
        return set(query_tokens).issubset(row_tokens), None
    if len(query_tokens) == 1:
        return query_tokens[0] in row_tokens, "Broad mode matched a single product token; verify the product family."
    required_count = max(1, min(2, len(query_tokens)))
    matched_count = sum(1 for token in query_tokens if token in row_tokens)
    return matched_count >= required_count, "Broad mode may include related product families; review size/count/model tokens."


def _row_search_text(row: NormalizedRow) -> str:
    return " ".join(
        value
        for value in [
            row.description_raw,
            row.description,
            row.normalized_description,
            row.item_number,
            row.sku,
            row.barcode,
        ]
        if value
    )


def _normalize_search_text(value: str) -> str:
    text = value.lower()
    text = re.sub(r"\b(\d+)\s*(?:grams?|g)\b", r"\1g", text)
    text = re.sub(r"\b(\d+)\s*k\b", r"\1k", text)
    text = re.sub(r"\b(\d+)\s*(?:ct|count|counts)\b", r"\1ct", text)
    text = re.sub(r"\b(\d+)\s*(?:pk|pack|packs)\b", r"\1pk", text)
    text = re.sub(r"\b(\d+)\s*(?:oz|ounce|ounces)\b", r"\1oz", text)
    text = re.sub(r"\b(\d+)\s*ml\b", r"\1ml", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _meaningful_tokens(normalized_text: str) -> list[str]:
    return [token for token in normalized_text.split() if token not in _STOP_WORDS]


def _identity_tokens(normalized_text: str) -> dict[str, set[str]]:
    patterns = {
        "model": r"\b\d+k\b",
        "gram": r"\b\d+g\b",
        "count": r"\b\d+ct\b",
        "pack": r"\b\d+pk\b",
        "size": r"\b(?:\d+oz|\d+ml)\b",
    }
    return {category: set(re.findall(pattern, normalized_text)) for category, pattern in patterns.items()}


def _identity_signature(normalized_text: str) -> str:
    values: list[str] = []
    for category, tokens in _identity_tokens(normalized_text).items():
        values.extend(f"{category}:{token}" for token in sorted(tokens))
    return "|".join(values)


def _extract_variation(description: str, query_norm: str, query_identity: dict[str, set[str]]) -> tuple[str, float, list[str]]:
    variation = description
    for token in sorted(_meaningful_tokens(query_norm), key=len, reverse=True):
        if token in {value for values in query_identity.values() for value in values}:
            variation = _remove_identity_token(variation, token)
        else:
            variation = re.sub(rf"\b{re.escape(token)}\b", " ", variation, flags=re.IGNORECASE)
    variation = re.sub(r"\b\d+\s*(?:k|g|grams?|ct|count|counts|pk|pack|packs|oz|ounce|ounces|ml)\b", " ", variation, flags=re.IGNORECASE)
    variation = re.sub(r"[-_/]+", " ", variation)
    variation = re.sub(r"\s+", " ", variation).strip(" ,;-")
    if not variation:
        return "Unknown / review description", 0.55, ["Variation could not be confidently extracted from visible PO description."]
    return variation, 0.9, []


def _remove_identity_token(text: str, token: str) -> str:
    number = re.escape(re.match(r"\d+", token).group(0) if re.match(r"\d+", token) else token)
    if token.endswith("g"):
        return re.sub(rf"\b{number}\s*(?:g|grams?)\b", " ", text, flags=re.IGNORECASE)
    if token.endswith("k"):
        return re.sub(rf"\b{number}\s*k\b", " ", text, flags=re.IGNORECASE)
    if token.endswith("ct"):
        return re.sub(rf"\b{number}\s*(?:ct|count|counts)\b", " ", text, flags=re.IGNORECASE)
    if token.endswith("pk"):
        return re.sub(rf"\b{number}\s*(?:pk|pack|packs)\b", " ", text, flags=re.IGNORECASE)
    if token.endswith("oz"):
        return re.sub(rf"\b{number}\s*(?:oz|ounce|ounces)\b", " ", text, flags=re.IGNORECASE)
    if token.endswith("ml"):
        return re.sub(rf"\b{number}\s*ml\b", " ", text, flags=re.IGNORECASE)
    return text


def _aggregate_variations(rows: list[PoVariationRow]) -> list[PoVariation]:
    grouped: dict[str, list[PoVariationRow]] = defaultdict(list)
    for row in rows:
        grouped[row.detected_variation].append(row)
    output: list[PoVariation] = []
    for label, label_rows in grouped.items():
        quantity = sum((row.quantity or Decimal("0")) for row in label_rows)
        confidence = min(row.confidence for row in label_rows) if label_rows else 0.0
        output.append(PoVariation(label=label, quantity=quantity, row_count=len(label_rows), confidence=confidence))
    return output


def _match_confidence(match_mode: MatchMode) -> float:
    return {"strict": 0.95, "smart": 0.88, "broad": 0.72}[match_mode]


def _display_group(query_norm: str) -> str:
    if not query_norm:
        return ""
    parts = [part.upper() if re.fullmatch(r"\d+(?:k|g|ct|pk|oz|ml)", part) else part.title() for part in query_norm.split()]
    return " ".join(parts)


def _looks_non_product(row: NormalizedRow) -> bool:
    text = _normalize_search_text(row.description_raw or row.description)
    return any(term in text for term in _NON_PRODUCT_TERMS)


def _dedupe(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
