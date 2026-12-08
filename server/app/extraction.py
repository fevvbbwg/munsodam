import io
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


MAX_PDF_PAGES = 300
MAX_OCR_PAGES = 30
MAX_OCR_TOTAL_SECONDS = 180
OCR_RENDER_TIMEOUT_SECONDS = 20
OCR_RECOGNITION_TIMEOUT_SECONDS = 30
MAX_DOCX_ZIP_ENTRIES = 1000
MAX_DOCX_UNCOMPRESSED_BYTES = 128 * 1024 * 1024
MAX_DOCX_XML_BYTES = 16 * 1024 * 1024
MAX_EXTRACTED_CHARS = 1_000_000
MAX_TEXT_LINES = 20_000
MAX_SECTIONS = 5_000
MAX_CHUNKS = 2000


class ExtractionLimitError(ValueError):
    """The file would exceed the service's bounded extraction workload."""


def _check_docx_archive(data: bytes) -> None:
    """Bound ZIP expansion before python-docx loads package parts into memory."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > MAX_DOCX_ZIP_ENTRIES:
                raise ExtractionLimitError("DOCX 내부 파일 수가 너무 많습니다.")
            if sum(member.file_size for member in members) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ExtractionLimitError("DOCX 압축 해제 크기가 너무 큽니다.")
            xml_bytes = sum(
                member.file_size for member in members
                if member.filename.lower().endswith((".xml", ".rels"))
            )
            if xml_bytes > MAX_DOCX_XML_BYTES:
                raise ExtractionLimitError("DOCX 문서 XML 크기가 너무 큽니다.")
    except zipfile.BadZipFile as exc:
        raise ValueError("DOCX 파일이 손상되었습니다.") from exc


def _check_extracted_chars(total: int) -> None:
    if total > MAX_EXTRACTED_CHARS:
        raise ExtractionLimitError("추출된 텍스트가 너무 깁니다. 문서를 나누어 등록해 주세요.")


def _check_section_count(total: int) -> None:
    if total > MAX_SECTIONS:
        raise ExtractionLimitError("문서 구획이 너무 많습니다. 문서를 나누어 등록해 주세요.")


@dataclass
class ExtractedSection:
    text: str
    page_number: int | None = None
    section_path: str | None = None


def _ocr_tool(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    if name == "tesseract":
        windows_install = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
        if windows_install.is_file():
            return str(windows_install)
    return None


def _ocr_pdf_page(pdf_path: Path, page_number: int, work_dir: Path, deadline: float) -> str:
    renderer = _ocr_tool("pdftoppm")
    recognizer = _ocr_tool("tesseract")
    if not renderer or not recognizer:
        raise ValueError("스캔 이미지 PDF를 읽으려면 서버에 Poppler와 한국어·영어 Tesseract OCR을 설치해야 합니다.")
    image_prefix = work_dir / f"page-{page_number}"
    environment = os.environ.copy()
    local_languages = Path(__file__).resolve().parents[2] / "data" / "ocr" / "tessdata"
    if not environment.get("TESSDATA_PREFIX") and local_languages.joinpath("kor.traineddata").is_file():
        environment["TESSDATA_PREFIX"] = str(local_languages)
    def remaining(limit: int) -> float:
        seconds = min(limit, deadline - time.monotonic())
        if seconds <= 0:
            raise ExtractionLimitError("PDF OCR 전체 제한 시간을 초과했습니다. 문서를 나누어 등록해 주세요.")
        return seconds
    try:
        render = subprocess.run(
            [renderer, "-f", str(page_number), "-l", str(page_number),
             "-singlefile", "-scale-to", "2000", "-png", str(pdf_path), str(image_prefix)],
            capture_output=True, timeout=remaining(OCR_RENDER_TIMEOUT_SECONDS), check=False,
        )
        if render.returncode != 0 or not image_prefix.with_suffix(".png").is_file():
            raise ValueError(f"PDF {page_number}쪽 이미지를 OCR용으로 열지 못했습니다.")
        recognized = subprocess.run(
            [recognizer, str(image_prefix.with_suffix(".png")), "stdout", "-l", "kor+eng", "--psm", "6"],
            capture_output=True, timeout=remaining(OCR_RECOGNITION_TIMEOUT_SECONDS), check=False, env=environment,
        )
        if recognized.returncode != 0:
            raise ValueError(f"PDF {page_number}쪽 OCR에 실패했습니다. 한국어·영어 언어 데이터를 확인해 주세요.")
        return recognized.stdout.decode("utf-8", errors="replace").strip()
    except subprocess.TimeoutExpired as exc:
        raise ExtractionLimitError(f"PDF {page_number}쪽 OCR 제한 시간을 초과했습니다. 문서를 나누어 등록해 주세요.") from exc
    finally:
        image_prefix.with_suffix(".png").unlink(missing_ok=True)


def extract_text(filename: str, data: bytes) -> list[ExtractedSection]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data), strict=True)
        if len(reader.pages) > MAX_PDF_PAGES:
            raise ExtractionLimitError("PDF 페이지가 너무 많습니다. 문서를 나누어 등록해 주세요.")
        sections = []
        total_chars = 0
        ocr_pages = 0
        ocr_deadline = time.monotonic() + MAX_OCR_TOTAL_SECONDS
        with tempfile.TemporaryDirectory(prefix="document-ocr-") as temporary:
            work_dir = Path(temporary)
            pdf_path = work_dir / "source.pdf"
            for index, page in enumerate(reader.pages, start=1):
                content = (page.extract_text() or "").strip()
                page_stream = page.get_contents()
                if not content and page_stream is not None and page_stream.get_data().strip():
                    ocr_pages += 1
                    if ocr_pages > MAX_OCR_PAGES:
                        raise ExtractionLimitError("OCR이 필요한 PDF 페이지가 너무 많습니다. 문서를 나누어 등록해 주세요.")
                    if not pdf_path.exists():
                        pdf_path.write_bytes(data)
                    content = _ocr_pdf_page(pdf_path, index, work_dir, ocr_deadline)
                    if not content:
                        raise ValueError(f"PDF {index}쪽에서 OCR로 텍스트를 읽지 못했습니다. 누락 없이 게시하려면 원본을 확인해 주세요.")
                total_chars += len(content)
                _check_extracted_chars(total_chars)
                sections.append(ExtractedSection(text=content, page_number=index))
        if not any(section.text for section in sections):
            raise ValueError("PDF에서 읽을 수 있는 텍스트를 찾지 못했습니다. 스캔 상태와 OCR 인식 품질을 확인해 주세요.")
        return [section for section in sections if section.text]
    if suffix == ".docx":
        _check_docx_archive(data)
        document = DocxDocument(io.BytesIO(data))
        sections: list[ExtractedSection] = []
        total_chars = 0
        current_heading = ""
        heading_levels: dict[int, str] = {}
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                content = block.text.strip()
                if not content:
                    continue
                total_chars += len(content)
                _check_extracted_chars(total_chars)
                if block.style and block.style.name.lower().startswith("heading"):
                    level_match = re.search(r"\d+", block.style.name)
                    level = int(level_match.group()) if level_match else 1
                    heading_levels = {key: value for key, value in heading_levels.items() if key < level}
                    heading_levels[level] = content
                    current_heading = " / ".join(heading_levels[key] for key in sorted(heading_levels))
                sections.append(ExtractedSection(content, section_path=current_heading or None))
                _check_section_count(len(sections))
            elif isinstance(block, Table):
                for row in block.rows:
                    cells = [re.sub(r"\s+", " ", cell.text).strip() for cell in row.cells]
                    content = " | ".join(cell for cell in cells if cell)
                    if content:
                        total_chars += len(content)
                        _check_extracted_chars(total_chars)
                        sections.append(ExtractedSection(content, section_path=current_heading or "표"))
                        _check_section_count(len(sections))
        if not sections:
            raise ValueError("DOCX 문서에서 텍스트를 찾지 못했습니다.")
        return sections
    if suffix == ".txt":
        content = data.decode("utf-8-sig").strip()
        if not content:
            raise ValueError("TXT 문서에 추출할 텍스트가 없습니다.")
        _check_extracted_chars(len(content))
        if content.count("\n") + 1 > MAX_TEXT_LINES:
            raise ExtractionLimitError("TXT 줄 수가 너무 많습니다. 문서를 나누어 등록해 주세요.")
        sections: list[ExtractedSection] = []
        current_heading = None
        body: list[str] = []

        def flush() -> None:
            if body:
                sections.append(ExtractedSection("\n".join(body), section_path=current_heading))
                _check_section_count(len(sections))
                body.clear()

        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                flush()
                current_heading = line.lstrip("# ").strip() or current_heading
            else:
                body.append(line)
        flush()
        if not sections:
            sections.append(ExtractedSection(content))
        return sections
    raise ValueError("지원하지 않는 파일 형식입니다. PDF, DOCX, TXT만 등록할 수 있습니다.")


def chunk_sections(sections: list[ExtractedSection], size: int, overlap: int):
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("검색 구간 크기와 겹침 설정이 올바르지 않습니다.")
    chunks = []
    for section in sections:
        text = re.sub(r"\s+", " ", section.text).strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            limit = min(start + size, len(text))
            end = limit
            if limit < len(text):
                boundary_start = start + max(1, size // 2)
                sentence_boundaries = list(re.finditer(r"[.!?。！？;；]\s+", text[boundary_start:limit]))
                if sentence_boundaries:
                    end = boundary_start + sentence_boundaries[-1].end()
                else:
                    word_boundary = text.rfind(" ", boundary_start, limit)
                    if word_boundary >= boundary_start:
                        end = word_boundary + 1
            piece = text[start:end].strip()
            if piece:
                if len(chunks) >= MAX_CHUNKS:
                    raise ExtractionLimitError("검색 구간이 너무 많습니다. 문서를 나누어 등록해 주세요.")
                chunks.append((piece, section.page_number, section.section_path))
            if end >= len(text):
                break
            next_start = max(start + 1, end - overlap)
            if next_start < len(text) and not text[next_start - 1].isspace():
                word_start = text.rfind(" ", start, next_start)
                if word_start >= start:
                    next_start = max(start + 1, word_start + 1)
            start = next_start
    return chunks
