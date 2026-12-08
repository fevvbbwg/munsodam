import io
import unittest
import zipfile
from unittest.mock import patch

from docx import Document as DocxDocument

from server.app.extraction import ExtractedSection, chunk_sections, extract_text


def make_text_pdf(text: str, *, content_override: bytes | None = None) -> bytes:
    """Build a small one-page PDF in memory without adding a test-only dependency."""
    stream = b""
    if text:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET\n".encode("ascii")
    if content_override is not None:
        stream = content_override

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream + b"endstream",
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)


class TextExtractionTests(unittest.TestCase):
    def test_txt_rejects_excessive_line_count(self):
        with patch("server.app.extraction.MAX_TEXT_LINES", 2):
            with self.assertRaisesRegex(ValueError, "줄 수가 너무 많습니다"):
                extract_text("many-lines.txt", b"one\ntwo\nthree")

    def test_txt_rejects_excessive_section_count(self):
        with patch("server.app.extraction.MAX_SECTIONS", 1):
            with self.assertRaisesRegex(ValueError, "구획이 너무 많습니다"):
                extract_text("many-sections.txt", b"# one\nA\n# two\nB")

    def test_chunking_rejects_invalid_geometry(self):
        for size, overlap in ((0, 0), (100, -1), (100, 100)):
            with self.subTest(size=size, overlap=overlap), self.assertRaises(ValueError):
                chunk_sections([ExtractedSection("content")], size, overlap)

    def test_txt_rejects_excessive_extracted_text(self):
        with patch("server.app.extraction.MAX_EXTRACTED_CHARS", 10):
            with self.assertRaisesRegex(ValueError, "텍스트가 너무 깁니다"):
                extract_text("oversized.txt", ("가" * 11).encode("utf-8"))

    def test_docx_rejects_excessive_zip_expansion_before_parsing(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "x" * 101)
        with patch("server.app.extraction.MAX_DOCX_XML_BYTES", 100):
            with self.assertRaisesRegex(ValueError, "XML 크기가 너무 큽니다"):
                extract_text("oversized.docx", stream.getvalue())

    def test_pdf_rejects_excessive_page_count_before_text_extraction(self):
        with patch("server.app.extraction.MAX_PDF_PAGES", 0):
            with self.assertRaisesRegex(ValueError, "PDF 페이지가 너무 많습니다"):
                extract_text("oversized.pdf", make_text_pdf("text"))

    def test_chunking_rejects_excessive_index_work(self):
        with patch("server.app.extraction.MAX_CHUNKS", 1):
            with self.assertRaisesRegex(ValueError, "검색 구간이 너무 많습니다"):
                chunk_sections([ExtractedSection("abcdefghijk")], size=8, overlap=2)

    def test_txt_heading_creates_sections_and_preserves_utf8_bom_support(self):
        data = "\ufeff# 출장 규정\n정산은 복귀 후 7일 이내에 합니다.\n\n영수증을 첨부합니다.\n## 택시비\n이용 사유를 제출합니다.".encode("utf-8")

        sections = extract_text("policy.txt", data)

        self.assertEqual(
            [(section.text, section.section_path) for section in sections],
            [
                ("정산은 복귀 후 7일 이내에 합니다.\n영수증을 첨부합니다.", "출장 규정"),
                ("이용 사유를 제출합니다.", "택시비"),
            ],
        )

    def test_docx_preserves_paragraph_table_order_and_heading_location(self):
        document = DocxDocument()
        document.add_heading("출장 정책", level=1)
        document.add_paragraph("교통비를 정산합니다.")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "항목"
        table.cell(0, 1).text = "증빙"
        document.add_paragraph("영수증을 첨부합니다.")
        stream = io.BytesIO()
        document.save(stream)

        sections = extract_text("policy.docx", stream.getvalue())

        self.assertEqual(
            [(section.text, section.section_path) for section in sections],
            [
                ("출장 정책", "출장 정책"),
                ("교통비를 정산합니다.", "출장 정책"),
                ("항목 | 증빙", "출장 정책"),
                ("영수증을 첨부합니다.", "출장 정책"),
            ],
        )

    def test_docx_nested_headings_keep_parent_context(self):
        document = DocxDocument()
        document.add_heading("출장 정책", level=1)
        document.add_heading("교통비", level=2)
        document.add_paragraph("택시비는 영수증을 제출한다.")
        document.add_heading("식비", level=2)
        document.add_paragraph("식비는 하루 한도를 따른다.")
        document.add_heading("휴가 정책", level=1)
        document.add_paragraph("연차는 사전에 신청한다.")
        stream = io.BytesIO()
        document.save(stream)

        sections = extract_text("nested.docx", stream.getvalue())

        self.assertEqual(
            [(section.text, section.section_path) for section in sections],
            [
                ("출장 정책", "출장 정책"),
                ("교통비", "출장 정책 / 교통비"),
                ("택시비는 영수증을 제출한다.", "출장 정책 / 교통비"),
                ("식비", "출장 정책 / 식비"),
                ("식비는 하루 한도를 따른다.", "출장 정책 / 식비"),
                ("휴가 정책", "휴가 정책"),
                ("연차는 사전에 신청한다.", "휴가 정책"),
            ],
        )

    def test_pdf_extracts_text_and_keeps_page_number(self):
        sections = extract_text("policy.pdf", make_text_pdf("PDF policy text"))

        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0].text, "PDF policy text")
        self.assertEqual(sections[0].page_number, 1)

    def test_image_pdf_without_readable_text_is_rejected(self):
        with patch("server.app.extraction._ocr_pdf_page", return_value=""):
            with self.assertRaisesRegex(ValueError, "OCR로 텍스트를 읽지 못했습니다"):
                extract_text("scan.pdf", make_text_pdf("", content_override=b"q 1 0 0 1 0 0 cm Q"))

    def test_scanned_pdf_uses_local_ocr_and_preserves_page(self):
        with patch("server.app.extraction._ocr_pdf_page", return_value="출장비는 영수증으로 정산합니다.") as ocr:
            sections = extract_text("scan.pdf", make_text_pdf("", content_override=b"q 1 0 0 1 0 0 cm Q"))
        self.assertEqual([(section.text, section.page_number) for section in sections], [("출장비는 영수증으로 정산합니다.", 1)])
        self.assertEqual(ocr.call_args.args[1], 1)

    def test_scanned_pdf_without_local_ocr_fails_explicitly(self):
        with patch("server.app.extraction._ocr_tool", return_value=None):
            with self.assertRaisesRegex(ValueError, "Tesseract OCR"):
                extract_text("scan.pdf", make_text_pdf("", content_override=b"q 1 0 0 1 0 0 cm Q"))

    def test_scan_page_limit_is_checked_before_running_ocr(self):
        with patch("server.app.extraction.MAX_OCR_PAGES", 0), patch("server.app.extraction._ocr_pdf_page") as ocr:
            with self.assertRaisesRegex(ValueError, "OCR이 필요한 PDF 페이지가 너무 많습니다"):
                extract_text("scan.pdf", make_text_pdf("", content_override=b"q 1 0 0 1 0 0 cm Q"))
        ocr.assert_not_called()

    def test_blank_pdf_does_not_invoke_ocr(self):
        with patch("server.app.extraction._ocr_pdf_page") as ocr:
            with self.assertRaisesRegex(ValueError, "읽을 수 있는 텍스트"):
                extract_text("blank.pdf", make_text_pdf(""))
        ocr.assert_not_called()

    def test_chunking_carries_page_and_heading_location(self):
        chunks = chunk_sections(
            [ExtractedSection("abcdefghijk", page_number=3, section_path="출장 정책")],
            size=8,
            overlap=2,
        )

        self.assertEqual(
            chunks,
            [
                ("abcdefgh", 3, "출장 정책"),
                ("ghijk", 3, "출장 정책"),
            ],
        )

    def test_long_policy_prefers_sentence_boundaries_and_preserves_rule(self):
        rule = "작업실에서 시제품 촬영은 관리자 승인 후 가능하다."
        text = "일반 안내를 먼저 확인한다. " * 2 + rule + " 보관함은 매일 점검한다."
        chunks = chunk_sections([ExtractedSection(text, section_path="촬영 규칙")], size=62, overlap=12)

        self.assertTrue(any(rule in content for content, _page, _heading in chunks))
        self.assertTrue(all(len(content) <= 62 for content, _page, _heading in chunks))
        self.assertTrue(all(heading == "촬영 규칙" for _content, _page, heading in chunks))


if __name__ == "__main__":
    unittest.main()
