from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Any

from app.extraction.base import ExtractionResult
from app.models.schemas import RawRow


class OptionalUnavailableExtractor:
    def __init__(self, name: str, import_name: str) -> None:
        self.name = name
        self.import_name = import_name

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            __import__(self.import_name)
        except Exception:
            return ExtractionResult(warnings=[f"Optional extractor not installed: {self.name}."])
        return ExtractionResult(warnings=[f"Optional extractor adapter not enabled yet: {self.name}."])


class CamelotPDFExtractor(OptionalUnavailableExtractor):
    def __init__(self) -> None:
        super().__init__("camelot", "camelot")

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            import camelot
        except Exception:
            return ExtractionResult(warnings=["Optional extractor not installed: camelot."])
        rows: list[RawRow] = []
        warnings: list[str] = []
        for flavor in ("lattice", "stream"):
            try:
                tables = camelot.read_pdf(str(file_path), pages="all", flavor=flavor)
            except Exception as exc:
                warnings.append(f"Camelot {flavor} extraction failed: {exc}")
                continue
            for table_index, table in enumerate(tables, start=1):
                rows.extend(_dataframe_to_rows(table.df, "camelot", f"camelot_{flavor}", table_index))
        if not rows:
            warnings.append("No usable rows found with optional Camelot extractor.")
        return ExtractionResult(rows=rows, warnings=warnings)


class TabulaPDFExtractor(OptionalUnavailableExtractor):
    def __init__(self) -> None:
        super().__init__("tabula", "tabula")

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            import tabula
        except Exception:
            return ExtractionResult(warnings=["Optional extractor not installed: tabula."])
        try:
            frames = tabula.read_pdf(str(file_path), pages="all", multiple_tables=True, lattice=True)
            frames += tabula.read_pdf(str(file_path), pages="all", multiple_tables=True, stream=True)
        except Exception as exc:
            return ExtractionResult(warnings=[f"Tabula extraction failed: {exc}"])
        rows: list[RawRow] = []
        for table_index, frame in enumerate(frames, start=1):
            rows.extend(_dataframe_to_rows(frame, "tabula", "tabula_table", table_index))
        return ExtractionResult(rows=rows, warnings=[] if rows else ["No usable rows found with optional Tabula extractor."])


def CamelotExtractor() -> CamelotPDFExtractor:
    return CamelotPDFExtractor()


def TabulaExtractor() -> TabulaPDFExtractor:
    return TabulaPDFExtractor()


def DoclingExtractor() -> OptionalUnavailableExtractor:
    return DoclingPDFExtractor()


def OCRmyPDFExtractor() -> OptionalUnavailableExtractor:
    return OCRmyPDFPDFExtractor()


class OCRmyPDFPDFExtractor(OptionalUnavailableExtractor):
    def __init__(self) -> None:
        super().__init__("ocrmypdf", "ocrmypdf")

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            import ocrmypdf
        except Exception:
            return ExtractionResult(warnings=["Optional extractor not installed: ocrmypdf."])
        with tempfile.TemporaryDirectory(prefix="poin_ocr_") as tmp_dir:
            output_path = Path(tmp_dir) / "ocr.pdf"
            try:
                ocrmypdf.ocr(
                    str(file_path),
                    str(output_path),
                    deskew=True,
                    rotate_pages=True,
                    skip_text=True,
                    optimize=0,
                    progress_bar=False,
                )
            except Exception as exc:
                return ExtractionResult(warnings=[f"OCRmyPDF extraction failed: {exc}"])
            from app.extraction.pymupdf_extractor import PyMuPDFExtractor

            result = PyMuPDFExtractor().extract(output_path)
            for row in result.rows:
                row.source = "ocrmypdf"
                row.source_extractor = "ocrmypdf"
                row.source_strategy = f"ocrmypdf_{row.source_strategy or 'pymupdf'}"
                row.warnings.append("OCRmyPDF text layer was used; verify OCR accuracy.")
            result.warnings.append("OCRmyPDF generated a local OCR text layer before deterministic extraction.")
            return result


class DoclingPDFExtractor(OptionalUnavailableExtractor):
    def __init__(self) -> None:
        super().__init__("docling", "docling")

    def extract(self, file_path: Path) -> ExtractionResult:
        try:
            from docling.document_converter import DocumentConverter
        except Exception:
            return ExtractionResult(warnings=["Optional extractor not installed: docling."])
        try:
            result = DocumentConverter().convert(str(file_path))
            document = result.document
        except Exception as exc:
            return ExtractionResult(warnings=[f"Docling conversion failed: {exc}"])

        rows: list[RawRow] = []
        warnings: list[str] = []
        for table_index, table in enumerate(getattr(document, "tables", []) or [], start=1):
            frame = None
            for method_name in ("export_to_dataframe", "to_dataframe"):
                method = getattr(table, method_name, None)
                if method:
                    try:
                        frame = method()
                        break
                    except Exception as exc:
                        warnings.append(f"Docling table {table_index} {method_name} failed: {exc}")
            if frame is not None:
                rows.extend(_dataframe_to_rows(frame, "docling", "docling_table", table_index))

        if not rows:
            warnings.append("Docling did not return usable structured table rows.")
        return ExtractionResult(rows=rows, warnings=warnings)


def _dataframe_to_rows(frame: Any, source: str, strategy: str, table_index: int) -> list[RawRow]:
    try:
        records = frame.fillna("").astype(str).values.tolist()
    except Exception:
        return []
    if not records:
        return []
    headers = [_normalize_header(value, index) for index, value in enumerate(records[0])]
    data_rows = records[1:] if _looks_like_header(records[0]) else records
    if not _looks_like_header(records[0]):
        headers = [f"column_{index + 1}" for index in range(max(len(row) for row in data_rows))]
    output: list[RawRow] = []
    for row_index, row in enumerate(data_rows, start=1):
        padded = row + [""] * max(0, len(headers) - len(row))
        columns = {headers[index]: str(padded[index]).strip() for index in range(len(headers))}
        raw_text = " ".join(value for value in columns.values() if value)
        if not raw_text:
            continue
        output.append(
            RawRow(
                source=source,
                source_extractor=source,
                source_strategy=strategy,
                quality_score=0.7,
                row_index=(table_index * 1000) + row_index,
                columns=columns,
                raw_cells=[str(value) for value in padded],
                candidate_columns=headers,
                extracted_fields=columns,
                raw_text=raw_text,
                confidence=0.7,
                warnings=["Optional extractor row; verify table columns."],
            )
        )
    return output


def _looks_like_header(row: list[Any]) -> bool:
    text = " ".join(str(value).lower() for value in row)
    hints = ("line", "item", "sku", "upc", "description", "qty", "quantity", "price", "total", "amount")
    return sum(1 for hint in hints if hint in text) >= 2


def _normalize_header(value: object, index: int) -> str:
    header = " ".join(str(value).strip().lower().split())
    return header if header and header != "nan" else f"column_{index + 1}"
