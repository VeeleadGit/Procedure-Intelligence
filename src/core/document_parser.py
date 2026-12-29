import io
import re
from typing import Dict, Any, List

# Template leftovers such as "[SCREENSHOT PLACEHOLDER – DASHBOARD]" carry no procedure content.
PLACEHOLDER = re.compile(r"^\[[^\]]*placeholder[^\]]*\]", re.IGNORECASE)

class DocumentParser:
    @staticmethod
    def extract_text(file_name: str, file_bytes: bytes) -> str:
        """Extract raw text from PDF, DOCX, or text files."""
        ext = file_name.lower().split(".")[-1]

        if ext == "docx":
            return DocumentParser._extract_docx(file_bytes)
        elif ext == "pdf":
            return DocumentParser._extract_pdf(file_bytes)
        elif ext in ["txt", "md", "csv"]:
            return file_bytes.decode("utf-8", errors="ignore")
        else:
            raise ValueError(f"Unsupported file extension: {ext}")

    @staticmethod
    def _extract_docx(file_bytes: bytes) -> str:
        """Paragraphs and tables in document order, with headings marked and list numbers kept."""
        try:
            import docx
            from docx.table import Table
            from docx.text.paragraph import Paragraph
            doc = docx.Document(io.BytesIO(file_bytes))
            parts = []
            counters = {}  # (numId, level) -> current number; Word's auto-numbering is not in p.text

            for block in doc.iter_inner_content():
                if isinstance(block, Table):
                    for row in block.rows:
                        cells = []
                        for cell in row.cells:  # merged cells repeat; keep each value once per row
                            text = " ".join(cell.text.split())
                            if text and text not in cells:
                                cells.append(text)
                        if cells:
                            parts.append(" | ".join(cells))
                    continue

                text = block.text.strip()
                style = (block.style.name or "").lower() if block.style is not None else ""
                if not text or style.startswith("toc") or PLACEHOLDER.match(text):
                    continue
                if style.startswith("heading") or style == "title":
                    counters.clear()  # numbered lists restart under a new heading
                    parts.append(f"## {text}")
                    continue
                num = DocumentParser._list_number(block, counters)
                parts.append(f"{num} {text}" if num else text)

            return "\n\n".join(parts)
        except Exception as e:
            return f"[Error parsing DOCX: {e}]"

    @staticmethod
    def _list_number(paragraph, counters: Dict) -> str:
        """'1.', '2.'… for numbered list items, '-' for bullets, '' for normal paragraphs."""
        num_pr = paragraph._p.pPr.numPr if paragraph._p.pPr is not None else None
        if num_pr is None or num_pr.numId is None:
            # Lists can also be numbered by style alone ("List Number", "List Bullet 2"…).
            style = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
            if style.startswith("list bullet"):
                return "-"
            if style.startswith("list number"):
                counters[("style", style)] = counters.get(("style", style), 0) + 1
                return f"{counters[('style', style)]}."
            for key in [k for k in counters if k[0] == "style"]:
                del counters[key]  # a normal paragraph ends a style-numbered list
            return ""
        num_id = num_pr.numId.val
        level = num_pr.ilvl.val if num_pr.ilvl is not None else 0
        if DocumentParser._is_bullet(paragraph, num_id, level):
            return "-"
        for key in [k for k in counters if k[0] == num_id and k[1] > level]:
            del counters[key]  # a deeper sub-list restarts after its parent item
        counters[(num_id, level)] = counters.get((num_id, level), 0) + 1
        return f"{counters[(num_id, level)]}."

    @staticmethod
    def _is_bullet(paragraph, num_id: int, level: int) -> bool:
        try:
            numbering = paragraph.part.numbering_part.element
            num = numbering.num_having_numId(num_id)
            abstract_id = num.abstractNumId.val
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            for abstract in numbering.findall(f"{ns}abstractNum"):
                if abstract.get(f"{ns}abstractNumId") == str(abstract_id):
                    for lvl in abstract.findall(f"{ns}lvl"):
                        if lvl.get(f"{ns}ilvl") == str(level):
                            fmt = lvl.find(f"{ns}numFmt")
                            return fmt is not None and fmt.get(f"{ns}val") == "bullet"
        except Exception:
            pass
        return False

    @staticmethod
    def _extract_pdf(file_bytes: bytes) -> str:
        text_parts = []
        # Attempt pdfplumber first
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for idx, page in enumerate(pdf.pages):
                    page_text = page.extract_text()
                    if page_text and page_text.strip():
                        text_parts.append(page_text.strip())
            if text_parts:
                return "\n\n".join(text_parts)
        except Exception:
            pass

        # Fallback to pypdf
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(file_bytes))
            for page in reader.pages:
                txt = page.extract_text()
                if txt and txt.strip():
                    text_parts.append(txt.strip())
            if text_parts:
                return "\n\n".join(text_parts)
        except Exception:
            pass

        return "\n\n".join(text_parts) if text_parts else "[Image-heavy or empty PDF]"
