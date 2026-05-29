from decimal import Decimal

import fitz

from app.extraction.pymupdf_extractor import PyMuPDFExtractor
from app.extraction.service import ExtractionService
from app.normalization.normalize_rows import normalize_document


def _make_wrapped_wholesale_pdf(path):
    doc = fitz.open()
    for page_num in range(2):
        page = doc.new_page(width=612, height=792)
        page.insert_text((40, 40), "Line Qty UPC Description Unit Total", fontsize=10)
        y = 90
        rows = [
            ("1", "24", "042037111106", ["BC Green / Arthritis -", "12 Pack"], "$16.50", "$396.00"),
            ("2", "20", "042037111144", ["BC 36 Pack with 2", "Powders"], "$19.50", "$390.00"),
        ]
        if page_num == 1:
            rows = [
                ("3", "72", "04161158", ["Dr. Tichenor's Peppermint Antiseptic Mouth-", "wash (2 oz) 1ct"], "$1.10", "$79.20"),
                ("4", "36", "04161165", ["Dr. Tichenor's Peppermint Antiseptic Mouth-", "wash (4 oz) 1ct"], "$1.75", "$63.00"),
            ]
        for line, qty, upc, desc_lines, unit, total in rows:
            page.insert_text((40, y), line, fontsize=10)
            page.insert_text((65, y), qty, fontsize=10)
            page.insert_text((95, y), upc, fontsize=10)
            page.insert_text((175, y), desc_lines[0], fontsize=10)
            page.insert_text((430, y), unit, fontsize=10)
            page.insert_text((500, y), total, fontsize=10)
            for offset, text in enumerate(desc_lines[1:], start=1):
                page.insert_text((175, y + (offset * 13)), text, fontsize=10)
            y += 58
        page.insert_text((430, 720), "Grand Total", fontsize=10)
        page.insert_text((500, 720), "$928.20" if page_num == 1 else "$786.00", fontsize=10)
    doc.save(path)
    doc.close()


def _make_invoice_style_pdf(path):
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((40, 40), "Line Item Description Qty Unit Total", fontsize=10)
    page.insert_text((40, 90), "1", fontsize=10)
    page.insert_text((85, 90), "BONER", fontsize=10)
    page.insert_text((160, 90), "BEAR", fontsize=10)
    page.insert_text((160, 103), "CHOCOLATES", fontsize=10)
    page.insert_text((160, 116), "3 0 0 15CT", fontsize=10)
    page.insert_text((360, 90), "3", fontsize=10)
    page.insert_text((430, 90), "$37.50", fontsize=10)
    page.insert_text((500, 90), "$112.50", fontsize=10)
    page.insert_text((40, 150), "2", fontsize=10)
    page.insert_text((85, 150), "ABC-12", fontsize=10)
    page.insert_text((160, 150), "SAMPLE INVOICE ITEM", fontsize=10)
    page.insert_text((360, 150), "6", fontsize=10)
    page.insert_text((430, 150), "$5.50", fontsize=10)
    page.insert_text((500, 150), "$33.00", fontsize=10)
    doc.save(path)
    doc.close()


def test_pymupdf_words_layout_extracts_wrapped_visual_rows(tmp_path):
    pdf_path = tmp_path / "wrapped.pdf"
    _make_wrapped_wholesale_pdf(pdf_path)

    result = PyMuPDFExtractor().extract(pdf_path)
    normalized = normalize_document(result.rows, "invoice", "job")

    assert len(normalized.rows) == 4
    assert normalized.rows[0].line_number == "1"
    assert normalized.rows[0].quantity == Decimal("24")
    assert normalized.rows[0].barcode == "042037111106"
    assert normalized.rows[0].unit_price == Decimal("16.50")
    assert normalized.rows[0].line_total == Decimal("396.00")
    assert "12 Pack" in normalized.rows[0].description
    assert "$16.50" not in normalized.rows[0].description
    assert normalized.rows[2].description.endswith("wash (2 oz) 1ct")
    assert normalized.rows[2].unit_price == Decimal("1.10")
    assert normalized.rows[2].line_total == Decimal("79.20")
    assert normalized.rows[0].raw_row_json["source_strategy"] == "pymupdf_words_layout"


def test_layout_quality_beats_bad_text_rows(tmp_path):
    pdf_path = tmp_path / "wrapped.pdf"
    _make_wrapped_wholesale_pdf(pdf_path)

    result = ExtractionService().extract(pdf_path)
    normalized = normalize_document(result.rows, "po", "job")

    assert len(normalized.rows) == 4
    assert all(row.unit_price is not None and row.line_total is not None for row in normalized.rows)
    assert result.analysis.pages[0].selected_strategy == "pymupdf_words_layout"
    assert result.analysis.pages[0].usable_row_count >= 2
    assert result.analysis.pages[0].math_pass_count >= 2


def test_invoice_style_layout_uses_math_to_find_quantity_before_prices(tmp_path):
    pdf_path = tmp_path / "invoice-style.pdf"
    _make_invoice_style_pdf(pdf_path)

    result = PyMuPDFExtractor().extract(pdf_path)
    normalized = normalize_document(result.rows, "invoice", "job")

    assert len(normalized.rows) == 2
    assert normalized.rows[0].line_number == "1"
    assert normalized.rows[0].sku == "BONER"
    assert normalized.rows[0].quantity == Decimal("3")
    assert normalized.rows[0].unit_price == Decimal("37.50")
    assert normalized.rows[0].line_total == Decimal("112.50")
    assert "856683570" not in (normalized.rows[0].quantity_raw or "")
    assert "BEAR" in normalized.rows[0].description
    assert "CHOCOLATES" in normalized.rows[0].description
