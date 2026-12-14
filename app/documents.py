"""Turns an uploaded PDF or DOCX into clauses.

Text is read page by page, running headers and footers are dropped, and the text is split wherever
a line starts like a German clause heading (§ 3, Art. 5, Ziffer 4, (1), 3.2). A contract without
such headings is split into blank-line paragraphs instead.
"""

import re
import zipfile
from bisect import bisect_right
from collections import Counter
from pathlib import Path

import docx
import pdfplumber

from app.schemas import Clause

MAX_PDF_PAGES = 500
MIN_CHARS_PER_PAGE = 40  # less text than this per page on average: probably a scan
MAX_DOCX_BYTES = 200 * 1024 * 1024  # uncompressed size, against zip bombs
MAX_DOCX_RATIO = 100

HEADINGS = [
    re.compile(r"^(§\s*\d+[a-zA-Z]?)\b"),
    re.compile(r"^(Art(?:ikel)?\.?\s*\d+[a-zA-Z]?)\b"),
    re.compile(r"^(Ziffer\s+\d+[a-zA-Z]?)\b"),
    re.compile(r"^(\(\d+[a-zA-Z]?\))\s"),
    # "1.", "3.2", but not a wrapped line that starts with a quantity ("50 Prozent", "14 Tage")
    re.compile(
        r"^(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+"
        r"(?!(?:Prozent|%|EUR|Euro|Tage|Tagen|Werktage|Werktagen|Wochen|Monate|Monaten|Jahre|"
        r"Jahren|Stunden)\b)\S"
    ),
]


class DocumentError(ValueError):
    """The file cannot be read as a contract. The message is safe to show to the user."""


def read_pages(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix not in (".pdf", ".docx"):
        raise DocumentError(f"Unsupported file type '{suffix}'. Use PDF or DOCX.")
    try:
        if suffix == ".pdf":
            with pdfplumber.open(path) as pdf:
                if len(pdf.pages) > MAX_PDF_PAGES:
                    raise DocumentError(f"The PDF has more than {MAX_PDF_PAGES} pages.")
                pages = [page.extract_text() or "" for page in pdf.pages]
            if sum(len(p) for p in pages) / max(len(pages), 1) < MIN_CHARS_PER_PAGE:
                raise DocumentError("The PDF looks scanned (almost no text). OCR is not supported.")
            return pages
        with zipfile.ZipFile(path) as archive:
            size = sum(info.file_size for info in archive.infolist())
            packed = sum(info.compress_size for info in archive.infolist())
        if size > MAX_DOCX_BYTES or (packed and size / packed > MAX_DOCX_RATIO):
            raise DocumentError("The DOCX expands to a suspicious size and was rejected.")
        paragraphs = docx.Document(str(path)).paragraphs
        return ["\n".join(p.text for p in paragraphs if p.text.strip())]
    except DocumentError:
        raise
    except Exception as exc:  # broken files raise library-specific errors
        raise DocumentError(f"Could not read the file as {suffix[1:].upper()}.") from exc


def join_pages(pages: list[str]) -> tuple[str, list[int]]:
    """Returns the whole text and the offset where each page starts."""
    lines = [[re.sub(r"[ \t]+", " ", line).strip() for line in page.splitlines()] for page in pages]
    repeated: set[str] = set()
    if len(pages) >= 3:  # a short line on at least half the pages is a header or footer
        counts = Counter(line for page in lines for line in set(page) if 0 < len(line) <= 120)
        repeated = {line for line, n in counts.items() if n >= max(2, len(pages) // 2)}
    text, starts = "", []
    for page in lines:
        starts.append(len(text))
        kept = "\n".join(line for line in page if line not in repeated)
        text += re.sub(r"\n{3,}", "\n\n", kept).strip() + "\n"
    return text, starts


def split_clauses(text: str, page_starts: list[int] | None) -> list[Clause]:
    def page(offset: int) -> int | None:
        return bisect_right(page_starts, offset) if page_starts else None

    bounds, offset = [], 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip("\n")
        for pattern in HEADINGS:
            if match := pattern.match(stripped):
                bounds.append((offset, match.group(1), stripped[match.end() :].strip()))
                break
        offset += len(line)

    clauses: list[Clause] = []
    if not bounds:
        cursor = 0
        for block in text.split("\n\n"):
            if block.strip():
                clauses.append(
                    Clause(
                        clause_id=f"c{len(clauses) + 1:03d}",
                        section=None,
                        heading=None,
                        text=block.strip(),
                        page=page(cursor),
                    )
                )
            cursor += len(block) + 2
        return clauses
    for i, (start, label, heading) in enumerate(bounds):
        end = bounds[i + 1][0] if i + 1 < len(bounds) else len(text)
        if body := text[start:end].strip():
            clauses.append(
                Clause(
                    clause_id=f"c{i + 1:03d}",
                    section=label,
                    heading=heading or None,
                    text=body,
                    page=page(start),
                )
            )
    return clauses


def read_clauses(path: Path) -> list[Clause]:
    text, starts = join_pages(read_pages(path))
    return split_clauses(text, starts if path.suffix.lower() == ".pdf" else None)
