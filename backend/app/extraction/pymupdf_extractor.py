from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.extraction.base import ExtractionResult
from app.models.schemas import DocumentAnalysis, PageAnalysis, RawRow
from app.normalization.money import parse_money, round_money
from app.normalization.normalize_rows import parse_quantity


LINE_PATTERN = re.compile(
    r"^(?:(?P<line>\d{1,4})\s+)?(?P<body>.+?)\s+"
    r"(?P<qty>\(?-?\d+(?:\.\d+)?\)?(?:\s*[A-Za-z]{1,8})?)\s+"
    r"\$?(?P<unit>\(?-?\d+(?:,\d{3})*(?:\.\d{2})?\)?)\s+"
    r"\$?(?P<total>\(?-?\d+(?:,\d{3})*(?:\.\d{2})?\)?)$"
)
MONEY_TOKEN_PATTERN = re.compile(r"\(?-?\$?\d[\d,]*(?:\.\d{2})?\)?")
DECIMAL_MONEY_PATTERN = re.compile(r"\(?-?\$?\d[\d,]*\.\d{2}\)?")
INTEGER_TOKEN_PATTERN = re.compile(r"\d{1,5}")
SKU_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]{2,}")
TOTAL_LABEL_PATTERN = re.compile(r"\b(subtotal|tax|freight|shipping|discount|credit|grand total|amount due|balance due)\b", re.IGNORECASE)


@dataclass
class Word:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block: int
    line: int
    word: int

    @property
    def y_mid(self) -> float:
        return (self.y0 + self.y1) / 2

    def to_json(self) -> dict[str, Any]:
        return {"x0": self.x0, "y0": self.y0, "x1": self.x1, "y1": self.y1, "text": self.text}


@dataclass
class VisualLine:
    words: list[Word]

    @property
    def x0(self) -> float:
        return min(word.x0 for word in self.words)

    @property
    def y0(self) -> float:
        return min(word.y0 for word in self.words)

    @property
    def x1(self) -> float:
        return max(word.x1 for word in self.words)

    @property
    def y1(self) -> float:
        return max(word.y1 for word in self.words)

    @property
    def text(self) -> str:
        return " ".join(word.text for word in sorted(self.words, key=lambda word: word.x0))

    def sorted_words(self) -> list[Word]:
        return sorted(self.words, key=lambda word: word.x0)


@dataclass
class StrategyRows:
    strategy: str
    rows: list[RawRow]
    rejected_line_count: int = 0
    sample_rejected_lines: list[str] | None = None
    rejected_reasons: list[str] | None = None
    warnings: list[str] | None = None

    @property
    def score(self) -> float:
        return _strategy_quality(self.rows, self.rejected_line_count)


class PyMuPDFExtractor:
    name = "pymupdf"

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            import fitz
        except Exception as exc:  # pragma: no cover - depends on local install
            return ExtractionResult(warnings=[f"PyMuPDF unavailable: {exc}"])

        rows: list[RawRow] = []
        warnings: list[str] = []
        rejected_line_count = 0
        sample_rejected_lines: list[str] = []
        rejected_reasons: list[str] = []
        page_analyses: list[PageAnalysis] = []
        try:
            with fitz.open(str(file_path)) as doc:
                for page_index, page in enumerate(doc, start=1):
                    strategies = [
                        _extract_find_tables(page, page_index, "lines"),
                        _extract_find_tables(page, page_index, "text"),
                        _extract_words_layout(page, page_index),
                        _extract_text_lines(page, page_index),
                    ]
                    best = max(strategies, key=lambda result: (result.score, len(result.rows)))
                    rows.extend(best.rows)
                    rejected_line_count += best.rejected_line_count
                    for line in best.sample_rejected_lines or []:
                        if len(sample_rejected_lines) < 5:
                            sample_rejected_lines.append(line)
                    rejected_reasons.extend(best.rejected_reasons or [])
                    warnings.extend(best.warnings or [])
                    page_analyses.append(
                        PageAnalysis(
                            page=page_index,
                            text_layer_detected=bool((page.get_text("text", flags=fitz.TEXTFLAGS_TEXT) or "").strip()),
                            text_length=len(page.get_text("text", flags=fitz.TEXTFLAGS_TEXT) or ""),
                            image_count=len(page.get_images(full=True)),
                            possible_scanned=len((page.get_text("text", flags=fitz.TEXTFLAGS_TEXT) or "").strip()) < 25
                            and bool(page.get_images(full=True)),
                            tables_found={
                                "pymupdf_find_tables_lines": len([row for row in strategies[0].rows if row.columns]),
                                "pymupdf_find_tables_text": len([row for row in strategies[1].rows if row.columns]),
                            },
                            selected_strategy=best.strategy,
                            strategy_scores=[
                                {"strategy": strategy.strategy, "rows_found": len(strategy.rows), "quality_score": round(strategy.score, 4)}
                                for strategy in strategies
                            ],
                            usable_row_count=len(best.rows),
                            math_pass_count=sum(1 for row in best.rows if _row_math_matches(row.columns)),
                            warnings=best.warnings or [],
                        )
                    )
        except Exception as exc:
            warnings.append(f"PyMuPDF extraction failed: {exc}")
        if not rows:
            warnings.append("No usable item rows found with PyMuPDF.")
        return ExtractionResult(
            rows=rows,
            warnings=warnings,
            rejected_line_count=rejected_line_count,
            sample_rejected_lines=sample_rejected_lines,
            rejected_reasons=_dedupe(rejected_reasons),
            analysis=DocumentAnalysis(page_count=len(page_analyses), pages=page_analyses),
        )


def _extract_text_lines(page: Any, page_index: int) -> StrategyRows:
    rows: list[RawRow] = []
    rejected_line_count = 0
    sample_rejected_lines: list[str] = []
    rejected_reasons: list[str] = []
    previous_row: RawRow | None = None
    for line_index, line in enumerate(page.get_text("text", flags=0).splitlines(), start=1):
        total = _parse_total_line(line)
        if total:
            rows.append(
                RawRow(
                    source="pymupdf",
                    source_extractor="pymupdf",
                    source_strategy="pymupdf_text_lines",
                    quality_score=0.7,
                    page=page_index,
                    row_index=line_index,
                    columns=total,
                    raw_cells=list(total.values()),
                    candidate_columns=list(total.keys()),
                    extracted_fields=total,
                    raw_text=line,
                    confidence=0.7,
                )
            )
            previous_row = None
            continue
        parsed = _parse_text_line(line)
        if parsed:
            row_confidence = _confidence_for_parsed_line(parsed)
            row_warnings: list[str] = []
            if row_confidence < 0.7:
                row_warnings.append("Fallback parser could not validate quantity x unit price against line total.")
            elif row_confidence < 0.85:
                row_warnings.append("Text-line fallback parsed this row; verify row columns.")
            row = RawRow(
                source="pymupdf",
                source_extractor="pymupdf",
                source_strategy="pymupdf_text_lines",
                quality_score=row_confidence,
                page=page_index,
                row_index=line_index,
                columns=parsed,
                raw_cells=[line],
                candidate_columns=list(parsed.keys()),
                extracted_fields=parsed,
                raw_text=line,
                confidence=row_confidence,
                warnings=row_warnings,
            )
            rows.append(row)
            previous_row = row
        elif previous_row and _looks_like_wrapped_description(line):
            previous_row.columns["description"] = f"{previous_row.columns.get('description', '')} {line.strip()}".strip()
            previous_row.raw_text = f"{previous_row.raw_text or ''} {line.strip()}".strip()
            previous_row.warnings.append("Possible wrapped description from following text line.")
        elif _looks_like_rejected_candidate(line):
            rejected_line_count += 1
            if len(sample_rejected_lines) < 5:
                sample_rejected_lines.append(_truncate(line))
            reason = _reject_reason(line)
            if reason not in rejected_reasons:
                rejected_reasons.append(reason)
    return StrategyRows(
        "pymupdf_text_lines",
        rows,
        rejected_line_count=rejected_line_count,
        sample_rejected_lines=sample_rejected_lines,
        rejected_reasons=rejected_reasons,
        warnings=[] if rows else ["No text-line item rows found with PyMuPDF."],
    )


def _extract_find_tables(page: Any, page_index: int, strategy: str) -> StrategyRows:
    rows: list[RawRow] = []
    warnings: list[str] = []
    try:
        finder = page.find_tables(vertical_strategy=strategy, horizontal_strategy=strategy)
    except Exception as exc:
        return StrategyRows(f"pymupdf_find_tables_{strategy}", [], warnings=[f"PyMuPDF find_tables({strategy}) failed: {exc}"])
    for table_index, table in enumerate(getattr(finder, "tables", []), start=1):
        try:
            extracted = table.extract()
        except Exception as exc:
            warnings.append(f"PyMuPDF table extraction failed on page {page_index}: {exc}")
            continue
        rows.extend(_table_rows_to_raw(extracted, page_index, table_index, f"pymupdf_find_tables_{strategy}"))
    if not rows:
        warnings.append(f"No rows found with PyMuPDF find_tables({strategy}).")
    return StrategyRows(f"pymupdf_find_tables_{strategy}", rows, warnings=warnings)


def _table_rows_to_raw(table: list[list[Any]], page_index: int, table_index: int, strategy: str) -> list[RawRow]:
    cleaned = [[_cell(cell) for cell in row] for row in table if row and any(_cell(cell) for cell in row)]
    if not cleaned:
        return []
    header_index = _find_table_header(cleaned)
    if header_index is None:
        headers = [f"column_{index + 1}" for index in range(max(len(row) for row in cleaned))]
        data_rows = cleaned
    else:
        headers = [_normalize_header(value, index) for index, value in enumerate(cleaned[header_index])]
        data_rows = cleaned[header_index + 1 :]

    output: list[RawRow] = []
    for row_index, row in enumerate(data_rows, start=1):
        padded = row + [""] * max(0, len(headers) - len(row))
        columns = {headers[index]: padded[index] for index in range(len(headers))}
        if _looks_like_repeated_header_or_blank(columns):
            continue
        confidence = 0.86 if _row_math_matches(columns) else 0.72
        output.append(
            RawRow(
                source="pymupdf",
                source_extractor="pymupdf",
                source_strategy=strategy,
                quality_score=confidence,
                page=page_index,
                row_index=(table_index * 1000) + row_index,
                columns=columns,
                raw_cells=padded,
                candidate_columns=headers,
                extracted_fields=columns,
                raw_text=" ".join(value for value in padded if value),
                confidence=confidence,
            )
        )
    return output


def _extract_words_layout(page: Any, page_index: int) -> StrategyRows:
    words = [
        Word(float(item[0]), float(item[1]), float(item[2]), float(item[3]), str(item[4]), int(item[5]), int(item[6]), int(item[7]))
        for item in page.get_text("words", sort=True)
        if str(item[4]).strip()
    ]
    visual_lines = _group_words_into_visual_lines(words)
    rows: list[RawRow] = []
    rejected_line_count = 0
    sample_rejected_lines: list[str] = []
    rejected_reasons: list[str] = []
    current: list[VisualLine] = []

    for line in visual_lines:
        if _is_non_item_visual_line(line.text):
            if current:
                parsed = _visual_row_to_raw(current, page_index, len(rows) + 1)
                if parsed:
                    rows.append(parsed)
                current = []
            continue
        if _is_visual_row_start(line):
            if current:
                parsed = _visual_row_to_raw(current, page_index, len(rows) + 1)
                if parsed:
                    rows.append(parsed)
                else:
                    rejected_line_count += 1
                    _record_rejected(current, sample_rejected_lines, rejected_reasons, "Candidate visual row rejected: missing price columns or identifier.")
            current = [line]
        elif current:
            if _looks_like_continuation_line(line):
                current.append(line)
            else:
                parsed = _visual_row_to_raw(current, page_index, len(rows) + 1)
                if parsed:
                    rows.append(parsed)
                current = []
                if _looks_like_rejected_candidate(line.text):
                    rejected_line_count += 1
                    _record_rejected([line], sample_rejected_lines, rejected_reasons, _reject_reason(line.text))
        elif _looks_like_rejected_candidate(line.text):
            rejected_line_count += 1
            _record_rejected([line], sample_rejected_lines, rejected_reasons, _reject_reason(line.text))

    if current:
        parsed = _visual_row_to_raw(current, page_index, len(rows) + 1)
        if parsed:
            rows.append(parsed)
        else:
            rejected_line_count += 1
            _record_rejected(current, sample_rejected_lines, rejected_reasons, "Candidate visual row rejected: missing price columns or identifier.")

    return StrategyRows(
        "pymupdf_words_layout",
        rows,
        rejected_line_count=rejected_line_count,
        sample_rejected_lines=sample_rejected_lines,
        rejected_reasons=rejected_reasons,
        warnings=[] if rows else ["No coordinate-layout item rows found with PyMuPDF words."],
    )


def _group_words_into_visual_lines(words: list[Word], y_tolerance: float = 4.0) -> list[VisualLine]:
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda item: (item.y_mid, item.x0)):
        if not lines:
            lines.append([word])
            continue
        current = lines[-1]
        current_mid = sum(item.y_mid for item in current) / len(current)
        if abs(word.y_mid - current_mid) <= y_tolerance:
            current.append(word)
        else:
            lines.append([word])
    return [VisualLine(sorted(line_words, key=lambda item: item.x0)) for line_words in lines]


def _is_visual_row_start(line: VisualLine) -> bool:
    words = line.sorted_words()
    if len(words) < 3:
        return False
    if not INTEGER_TOKEN_PATTERN.fullmatch(_clean_numeric_token(words[0].text)):
        return False
    if _is_strict_quantity_token(words[1].text) and words[1].x0 - words[0].x0 <= 90:
        identifier = _clean_identifier_token(words[2].text)
        return bool(re.fullmatch(r"\d{6,14}", identifier) or SKU_TOKEN_PATTERN.fullmatch(identifier))
    if SKU_TOKEN_PATTERN.fullmatch(_clean_identifier_token(words[1].text)) and len(_money_candidates(words)) >= 2:
        return _infer_money_and_quantity(words) is not None
    return False


def _visual_row_to_raw(lines: list[VisualLine], page_index: int, row_index: int) -> RawRow | None:
    first_words = lines[0].sorted_words()
    if len(first_words) < 3:
        return None
    line_number = _clean_numeric_token(first_words[0].text)
    if not line_number:
        return None

    raw_words = [word for line in lines for word in line.sorted_words()]
    money_candidates = _money_candidates(raw_words)
    inferred = _infer_layout_fields(lines, raw_words)
    if inferred is None:
        return None
    identifier, quantity, unit_price, line_total, layout_kind = inferred

    description = _visual_description(lines, identifier, quantity, layout_kind)
    if not description:
        return None

    columns: dict[str, str] = {
        "line": line_number,
        "description": description,
        "quantity": quantity,
        "unit price": unit_price,
        "line total": line_total,
    }
    if re.fullmatch(r"\d{8,14}", identifier):
        columns["barcode"] = identifier
    elif re.search(r"[A-Za-z]", identifier):
        columns["sku"] = identifier
    else:
        columns["item"] = identifier

    confidence = _confidence_for_visual_row(columns, layout_kind, identifier)
    warnings: list[str] = []
    if confidence < 0.7:
        warnings.append("Line total does not validate against quantity x unit price.")
    elif confidence < 0.85:
        warnings.append(f"Coordinate-layout extraction ({layout_kind}) has medium confidence; verify row columns.")
    bbox = [
        min(word.x0 for word in raw_words),
        min(word.y0 for word in raw_words),
        max(word.x1 for word in raw_words),
        max(word.y1 for word in raw_words),
    ]
    return RawRow(
        source="pymupdf",
        source_extractor="pymupdf",
        source_strategy="pymupdf_words_layout",
        quality_score=confidence,
        page=page_index,
        row_index=row_index,
        columns=columns,
        raw_cells=[line.text for line in lines],
        candidate_columns=list(columns.keys()),
        extracted_fields=columns,
        raw_text=" ".join(line.text for line in lines),
        raw_words=[word.to_json() for word in raw_words],
        visual_lines=[line.text for line in lines],
        column_boundaries={
            "line_x": first_words[0].x0,
            "layout_kind": layout_kind,
            "right_price_min_x": min((candidate["x0"] for candidate in money_candidates), default=None),
        },
        bbox=bbox,
        confidence=confidence,
        warnings=warnings,
    )


def _infer_layout_fields(lines: list[VisualLine], raw_words: list[Word]) -> tuple[str, str, str, str, str] | None:
    first_words = lines[0].sorted_words()
    if len(first_words) < 3:
        return None
    if _is_strict_quantity_token(first_words[1].text):
        quantity = _clean_numeric_token(first_words[1].text)
        identifier = _clean_identifier_token(first_words[2].text)
        unit_price, line_total = _choose_money_pair(_money_candidates(raw_words), quantity)
        if identifier and unit_price and line_total:
            return identifier, quantity, unit_price, line_total, "line_qty_identifier"

    inferred = _infer_money_and_quantity(raw_words)
    if inferred is None:
        return None
    quantity_word, unit_price, line_total = inferred
    identifier = _clean_identifier_token(first_words[1].text)
    if not identifier:
        return None
    return identifier, _clean_numeric_token(quantity_word.text), unit_price, line_total, "line_identifier_qty"


def _infer_money_and_quantity(words: list[Word]) -> tuple[Word, str, str] | None:
    money_candidates = _money_candidates(words)
    if len(money_candidates) < 2:
        return None
    quantity_words = [word for word in words[1:] if _is_strict_quantity_token(word.text)]
    best: tuple[Decimal, float, Word, str, str] | None = None
    for index, left in enumerate(money_candidates[:-1]):
        for right in money_candidates[index + 1 :]:
            unit_price = parse_money(left["value"])
            line_total = parse_money(right["value"])
            if unit_price is None or line_total is None:
                continue
            for quantity_word in quantity_words:
                if quantity_word.x0 >= left["x0"]:
                    continue
                quantity = parse_quantity(_clean_numeric_token(quantity_word.text))
                if quantity is None:
                    continue
                calculated = round_money(quantity * unit_price)
                delta = abs((calculated or Decimal("0.00")) - line_total)
                x_distance = abs(left["x0"] - quantity_word.x1)
                candidate = (delta, x_distance, quantity_word, left["value"], right["value"])
                if best is None or (candidate[0], candidate[1]) < (best[0], best[1]):
                    best = candidate
                if delta <= Decimal("0.02"):
                    return quantity_word, left["value"], right["value"]
    if best is None:
        return None
    return best[2], best[3], best[4]


def _confidence_for_visual_row(columns: dict[str, str], layout_kind: str, identifier: str) -> float:
    math_matches = _row_math_matches(columns)
    confidence = Decimal("0.58")
    if math_matches:
        confidence += Decimal("0.18")
    if re.fullmatch(r"\d{8,14}", identifier):
        confidence += Decimal("0.08")
    elif re.search(r"[A-Za-z]", identifier):
        confidence += Decimal("0.05")
    if layout_kind == "line_identifier_qty":
        confidence += Decimal("0.04")
    else:
        confidence += Decimal("0.07")
    if columns.get("description"):
        confidence += Decimal("0.04")
    return float(min(Decimal("0.95"), confidence))


def _visual_description(lines: list[VisualLine], identifier: str, quantity: str, layout_kind: str) -> str:
    parts: list[str] = []
    first = True
    quantity_removed = False
    for line in lines:
        words = line.sorted_words()
        tokens = []
        for word in words:
            token = word.text
            if _clean_identifier_token(token) == identifier:
                continue
            if not first and not quantity_removed and _clean_numeric_token(token) == quantity:
                quantity_removed = True
                continue
            tokens.append(token)
        if first:
            tokens = tokens[1:]
            if tokens and _clean_numeric_token(tokens[0]) == quantity:
                tokens = tokens[1:]
                quantity_removed = True
            elif layout_kind == "line_identifier_qty" and not quantity_removed:
                for index, token in enumerate(tokens):
                    if _clean_numeric_token(token) == quantity:
                        tokens.pop(index)
                        quantity_removed = True
                        break
            first = False
        text = " ".join(tokens)
        text = _remove_money_values(text)
        if text.strip():
            parts.append(text.strip())
    description = " ".join(parts)
    description = re.sub(r"\b" + re.escape(identifier) + r"\b", " ", description)
    description = re.sub(r"\s+", " ", description).strip(" -")
    return description


def _money_candidates(words: list[Word]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for word in words:
        for match in DECIMAL_MONEY_PATTERN.finditer(word.text):
            value = match.group(0)
            if parse_money(value) is not None:
                candidates.append({"value": value, "x0": word.x0, "x1": word.x1, "y0": word.y0, "text": word.text})
    return candidates


def _choose_money_pair(candidates: list[dict[str, Any]], quantity: str) -> tuple[str | None, str | None]:
    qty = parse_quantity(quantity)
    if qty is None or len(candidates) < 2:
        return None, None
    valid_pairs: list[tuple[Decimal, dict[str, Any], dict[str, Any]]] = []
    for index, left in enumerate(candidates[:-1]):
        for right in candidates[index + 1 :]:
            unit = parse_money(left["value"])
            total = parse_money(right["value"])
            if unit is None or total is None:
                continue
            calculated = round_money(qty * unit)
            delta = abs((calculated or Decimal("0.00")) - total)
            valid_pairs.append((delta, left, right))
            if delta <= Decimal("0.02"):
                return left["value"], right["value"]
    if not valid_pairs:
        return None, None
    _, left, right = sorted(valid_pairs, key=lambda item: (item[0], item[1]["x0"], item[2]["x0"]))[0]
    return left["value"], right["value"]


def _remove_money_values(text: str) -> str:
    cleaned = DECIMAL_MONEY_PATTERN.sub(" ", text)
    cleaned = cleaned.replace("$", " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_text_line(line: str) -> dict[str, str] | None:
    text = " ".join(line.split())
    if not text or len(text) < 8:
        return None
    wholesale = _parse_wholesale_line(text)
    if wholesale:
        return wholesale
    match = LINE_PATTERN.match(text)
    if not match:
        return None
    body = match.group("body")
    tokens = body.split()
    item = tokens[0] if tokens and re.search(r"\d", tokens[0]) and len(tokens[0]) >= 4 else ""
    description = " ".join(tokens[1:] if item else tokens)
    return {
        "line": match.group("line") or "",
        "item": item,
        "description": description,
        "quantity": match.group("qty"),
        "unit price": match.group("unit"),
        "line total": match.group("total"),
    }


def _parse_wholesale_line(text: str) -> dict[str, str] | None:
    money_matches = list(MONEY_TOKEN_PATTERN.finditer(text))
    if len(money_matches) < 2:
        return None

    unit_match, total_match = money_matches[-2], money_matches[-1]
    before_money = text[: unit_match.start()].strip()
    if not before_money:
        return None

    tokens = before_money.split()
    if len(tokens) < 4:
        return None
    line_token = tokens[0]
    quantity_token = tokens[1]
    if not INTEGER_TOKEN_PATTERN.fullmatch(line_token):
        return None
    if parse_quantity(quantity_token) is None:
        return None

    identifier_token = tokens[2]
    remaining_description = tokens[3:]
    if not remaining_description:
        return None

    columns: dict[str, str] = {
        "line": line_token,
        "description": " ".join(remaining_description).strip(),
        "quantity": quantity_token,
        "unit price": unit_match.group(0),
        "line total": total_match.group(0),
    }
    if re.fullmatch(r"\d{8,14}", identifier_token):
        columns["barcode"] = identifier_token
    elif SKU_TOKEN_PATTERN.fullmatch(identifier_token) and re.search(r"[A-Za-z]", identifier_token):
        columns["sku"] = identifier_token
    elif SKU_TOKEN_PATTERN.fullmatch(identifier_token):
        columns["item"] = identifier_token
    else:
        return None
    return columns


def _confidence_for_parsed_line(parsed: dict[str, str]) -> float:
    quantity = parse_quantity(parsed.get("quantity"))
    unit_price = parse_money(parsed.get("unit price"))
    line_total = parse_money(parsed.get("line total"))
    if quantity is None or unit_price is None or line_total is None:
        return 0.62
    try:
        calculated = round_money(Decimal(quantity) * Decimal(unit_price))
    except (InvalidOperation, TypeError):
        return 0.62
    if calculated is not None and abs(line_total - calculated) <= Decimal("0.02"):
        return 0.82
    return 0.68


def _looks_like_wrapped_description(line: str) -> bool:
    text = " ".join(line.split())
    if not text or len(text) < 4:
        return False
    if LINE_PATTERN.match(text):
        return False
    if re.search(r"\$?\d+(?:,\d{3})*(?:\.\d{2})?\s+\$?\d+(?:,\d{3})*(?:\.\d{2})?$", text):
        return False
    if re.search(r"\b(subtotal|tax|freight|shipping|discount|credit|grand total|amount due|balance due)\b", text, re.IGNORECASE):
        return False
    return bool(re.search(r"[A-Za-z]", text))


def _parse_total_line(line: str) -> dict[str, str] | None:
    text = " ".join(line.split())
    if not TOTAL_LABEL_PATTERN.search(text):
        return None
    amount_match = re.search(r"(\(?-?\$?\d[\d,]*(?:\.\d{2})?\)?)\s*$", text)
    if not amount_match:
        return None
    return {"description": text[: amount_match.start()].strip(), "amount": amount_match.group(1)}


def _looks_like_rejected_candidate(line: str) -> bool:
    text = " ".join(line.split())
    if len(text) < 8:
        return False
    if re.search(r"\b(subtotal|tax|freight|shipping|discount|credit|grand total|amount due|balance due)\b", text, re.IGNORECASE):
        return False
    return bool(re.search(r"\d", text) and (re.search(r"[A-Za-z]", text) or MONEY_TOKEN_PATTERN.search(text)))


def _is_non_item_visual_line(text: str) -> bool:
    lowered = text.lower().strip()
    if not lowered:
        return True
    if TOTAL_LABEL_PATTERN.search(lowered):
        return True
    if re.fullmatch(r"(page\s*)?\d+\s*(of\s*\d+)?", lowered):
        return True
    address_terms = ("ship to", "bill to", "vendor", "address", "phone", "fax")
    if any(term in lowered for term in address_terms) and not DECIMAL_MONEY_PATTERN.search(lowered):
        return True
    header_terms = ("line", "qty", "quantity", "upc", "sku", "description", "unit", "total", "price")
    return sum(1 for term in header_terms if term in lowered) >= 3 and not DECIMAL_MONEY_PATTERN.search(lowered)


def _looks_like_continuation_line(line: VisualLine) -> bool:
    text = line.text.strip()
    if not text:
        return False
    if _is_visual_row_start(line):
        return False
    if _is_non_item_visual_line(text):
        return False
    return bool(re.search(r"[A-Za-z0-9]", text))


def _record_rejected(lines: list[VisualLine], samples: list[str], reasons: list[str], reason: str) -> None:
    if len(samples) < 5:
        samples.append(_truncate(" ".join(line.text for line in lines)))
    if reason not in reasons:
        reasons.append(reason)


def _clean_numeric_token(value: str) -> str:
    return value.strip().replace(",", "")


def _is_strict_quantity_token(value: str) -> bool:
    text = _clean_numeric_token(value)
    if not re.fullmatch(r"\(?-?\d+(?:\.\d+)?\)?", text):
        return False
    parsed = parse_quantity(text)
    return parsed is not None and abs(parsed) < Decimal("100000")


def _clean_identifier_token(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._\-]", "", value.strip())


def _cell(value: object) -> str:
    return "" if value is None else " ".join(str(value).split())


def _find_table_header(rows: list[list[str]]) -> int | None:
    for index, row in enumerate(rows[:8]):
        text = " ".join(row).lower()
        header_terms = ("line", "qty", "quantity", "upc", "sku", "description", "unit", "total", "price", "amount")
        if sum(1 for term in header_terms if term in text) >= 2:
            return index
    return None


def _normalize_header(value: str, index: int) -> str:
    header = value.strip().lower().replace("\n", " ")
    return header or f"column_{index + 1}"


def _looks_like_repeated_header_or_blank(columns: dict[str, str]) -> bool:
    text = " ".join(columns.values()).lower()
    if not text:
        return True
    if _is_non_item_visual_line(text):
        return True
    header_terms = ("description", "quantity", "unit price", "line total", "item")
    return sum(1 for term in header_terms if term in text) >= 3 and not DECIMAL_MONEY_PATTERN.search(text)


def _row_math_matches(columns: dict[str, Any]) -> bool:
    quantity = parse_quantity(_first_value(columns, ("quantity", "qty", "ordered", "shipped", "column_2")))
    unit_price = parse_money(_first_value(columns, ("unit price", "price", "cost", "rate", "unit cost")))
    line_total = parse_money(_first_value(columns, ("line total", "total", "amount", "extended", "extension", "ext price")))
    if unit_price is None:
        values = [match.group(0) for match in DECIMAL_MONEY_PATTERN.finditer(" ".join(str(value) for value in columns.values()))]
        if len(values) >= 2:
            unit_price = parse_money(values[-2])
            line_total = parse_money(values[-1])
    if quantity is None or unit_price is None or line_total is None:
        return False
    calculated = round_money(quantity * unit_price)
    return calculated is not None and abs(calculated - line_total) <= Decimal("0.02")


def _first_value(columns: dict[str, Any], keys: tuple[str, ...]) -> Any:
    lower = {str(key).lower(): value for key, value in columns.items()}
    for key in keys:
        if key in lower and str(lower[key]).strip():
            return lower[key]
    for column_key, value in lower.items():
        if any(key in column_key for key in keys) and str(value).strip():
            return value
    return None


def _strategy_quality(rows: list[RawRow], rejected_line_count: int) -> float:
    if not rows:
        return 0.0
    product_rows = [row for row in rows if not _parse_total_line(row.raw_text or "")]
    if not product_rows:
        return 0.05
    valid_count = 0
    math_count = 0
    warning_count = 0
    for row in product_rows:
        if _has_required_product_fields(row.columns):
            valid_count += 1
        if _row_math_matches(row.columns):
            math_count += 1
        warning_count += len(row.warnings)
    valid_ratio = valid_count / len(product_rows)
    math_ratio = math_count / len(product_rows)
    rejection_penalty = min(0.25, rejected_line_count / max(1, rejected_line_count + len(product_rows)) * 0.25)
    warning_penalty = min(0.15, warning_count * 0.015)
    return max(0.0, (0.55 * valid_ratio) + (0.35 * math_ratio) + min(0.1, len(product_rows) / 100) - rejection_penalty - warning_penalty)


def _has_required_product_fields(columns: dict[str, Any]) -> bool:
    text = " ".join(str(value) for value in columns.values() if value is not None)
    has_identifier = bool(
        _first_value(columns, ("barcode", "upc", "item", "item no", "sku"))
        or re.search(r"\b(?:\d{6,14}|[A-Z0-9][A-Z0-9._\-]{2,})\b", text.upper())
    )
    has_quantity = parse_quantity(_first_value(columns, ("quantity", "qty", "ordered", "shipped", "column_2"))) is not None
    has_prices = len(DECIMAL_MONEY_PATTERN.findall(text)) >= 2 or (
        parse_money(_first_value(columns, ("unit price", "price", "cost", "rate", "unit cost"))) is not None
        and parse_money(_first_value(columns, ("line total", "total", "amount", "extended", "extension", "ext price"))) is not None
    )
    return has_identifier and has_quantity and has_prices


def _reject_reason(line: str) -> str:
    text = " ".join(line.split())
    money_count = len(MONEY_TOKEN_PATTERN.findall(text))
    if money_count < 2:
        return "Candidate line rejected: fewer than two money values found."
    tokens = text.split()
    if len(tokens) < 4:
        return "Candidate line rejected: not enough tokens for line, quantity, identifier, and description."
    if not INTEGER_TOKEN_PATTERN.fullmatch(tokens[0]):
        return "Candidate line rejected: first token was not a line number."
    if parse_quantity(tokens[1]) is None:
        return "Candidate line rejected: second token was not a quantity."
    return "Candidate line rejected: identifier or description could not be parsed confidently."


def _truncate(value: str, limit: int = 180) -> str:
    text = " ".join(value.split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3]}..."


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        if value and value not in seen:
            output.append(value)
            seen.add(value)
    return output
