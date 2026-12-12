"""Multi-format streaming/chunked document parser and page-preserving overlapping chunker."""

import csv
import io
import re
import uuid
from dataclasses import dataclass, field
from html.parser import HTMLParser as StdlibHTMLParser
from pathlib import Path
from typing import Any, Optional

from docx import Document as DocxDocument
from PIL import Image
from pypdf import PdfReader

from app.core.errors import ValidationError
from app.core.logging import get_logger
from app.services.ai.provider_router import AIProviderRouter, ai_router as default_ai_router
from app.services.ai.types import AIRequest, AITaskType

logger = get_logger(__name__)

_MULTISPACE_RE = re.compile(r"[ \t\f\v]+")
_MULTINEWLINE_RE = re.compile(r"\n{3,}")
_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_HTML_EXTENSIONS: frozenset[str] = frozenset({".html", ".htm"})
_TEXT_EXTENSIONS: frozenset[str] = frozenset({".txt", ".md", ".markdown"})


@dataclass
class ParsedPage:
    """Single logical or physical page extracted from a document."""

    page_number: int
    raw_text: str
    cleaned_text: str
    title: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    page_id: Optional[uuid.UUID] = None

    @property
    def char_count(self) -> int:
        return len(self.cleaned_text)


@dataclass
class ParsedDocument:
    """Complete parsed document with ordered pages and extracted metadata."""

    title: str
    source_type: str
    mime_type: str
    pages: list[ParsedPage] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TextChunk:
    """Overlapping text chunk preserving page_id, page_number, and exact character offsets."""

    chunk_index: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    page_number: int
    page_id: Optional[uuid.UUID] = None
    metadata: dict[str, Any] = field(default_factory=dict)


def clean_text(text: str) -> str:
    """Normalize line endings, strip control chars, and preserve clean paragraph breaks."""
    if not text:
        return ""
    normalized = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [_MULTISPACE_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    joined = "\n".join(lines)
    return _MULTINEWLINE_RE.sub("\n\n", joined).strip()


def _estimate_token_count(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text.split()))


def chunk_text(
    text: str,
    *,
    page_number: int = 1,
    page_id: Optional[uuid.UUID] = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
    start_chunk_index: int = 0,
    base_metadata: Optional[dict[str, Any]] = None,
) -> list[TextChunk]:
    """Split text into overlapping chunks with exact char_start/char_end offsets into text."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")
    if not text or not text.strip():
        return []

    chunks: list[TextChunk] = []
    text_len = len(text)
    pos = 0
    chunk_idx = start_chunk_index

    while pos < text_len:
        # Advance past leading whitespace so char_start points to actual content
        while pos < text_len and text[pos].isspace():
            pos += 1
        if pos >= text_len:
            break

        raw_end = min(text_len, pos + chunk_size)
        end = raw_end

        if raw_end < text_len:
            # Prefer snapping to paragraph, sentence, or whitespace boundary in last 30% of window
            min_snap = pos + max(1, int(chunk_size * 0.7))
            window = text[min_snap:raw_end]
            for sep in ("\n\n", "\n", ". ", " "):
                found = window.rfind(sep)
                if found != -1:
                    candidate = min_snap + found + (1 if sep == ". " else 0)
                    if candidate > pos:
                        end = candidate
                        break

        # Trim trailing whitespace so text[char_start:char_end] == content exactly
        trimmed_end = end
        while trimmed_end > pos and text[trimmed_end - 1].isspace():
            trimmed_end -= 1

        if trimmed_end > pos:
            content = text[pos:trimmed_end]
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    content=content,
                    token_count=_estimate_token_count(content),
                    char_start=pos,
                    char_end=trimmed_end,
                    page_number=page_number,
                    page_id=page_id,
                    metadata=dict(base_metadata or {}),
                )
            )
            chunk_idx += 1

        if raw_end >= text_len:
            break

        next_pos = max(pos + 1, end - chunk_overlap)
        pos = next_pos

    return chunks


def chunk_structured_markdown(
    markdown_text: str,
    *,
    page_number: int = 1,
    page_id: Optional[uuid.UUID] = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
    start_chunk_index: int = 0,
    base_metadata: Optional[dict[str, Any]] = None,
) -> list[TextChunk]:
    """Split structured Markdown along heading boundaries while preserving section_heading and char offsets."""
    if not markdown_text or not markdown_text.strip():
        return []

    heading_line_re = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
    lines = markdown_text.splitlines(keepends=True)

    # Identify (section_start_char, section_end_char, section_heading) spans
    sections: list[tuple[int, int, str]] = []
    current_heading = ""
    current_start = 0
    cursor = 0

    for line in lines:
        stripped = line.strip()
        match = heading_line_re.match(stripped)
        if match and cursor > current_start:
            sections.append((current_start, cursor, current_heading))
            current_start = cursor
            current_heading = match.group(2).strip()
        elif match and not current_heading:
            current_heading = match.group(2).strip()
        cursor += len(line)

    if current_start < len(markdown_text):
        sections.append((current_start, len(markdown_text), current_heading))

    chunks: list[TextChunk] = []
    next_idx = start_chunk_index
    for sec_start, sec_end, sec_heading in sections:
        sec_text = markdown_text[sec_start:sec_end]
        if not sec_text.strip():
            continue
        sec_meta = dict(base_metadata or {})
        if sec_heading:
            sec_meta["section_heading"] = sec_heading
        sec_chunks = chunk_text(
            sec_text,
            page_number=page_number,
            page_id=page_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            start_chunk_index=next_idx,
            base_metadata=sec_meta,
        )
        for ch in sec_chunks:
            ch.char_start += sec_start
            ch.char_end += sec_start
            chunks.append(ch)
        next_idx += len(sec_chunks)

    return chunks


def chunk_pages(
    pages: list[ParsedPage],
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[TextChunk]:
    """Chunk an ordered list of ParsedPage items while preserving page_id and page_number."""
    all_chunks: list[TextChunk] = []
    next_index = 0
    for page in pages:
        meta = {
            **dict(page.metadata or {}),
            "page_number": page.page_number,
            "page_title": page.title,
        }
        if page.metadata.get("structured_markdown"):
            page_chunks = chunk_structured_markdown(
                page.cleaned_text,
                page_number=page.page_number,
                page_id=page.page_id,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                start_chunk_index=next_index,
                base_metadata=meta,
            )
        else:
            page_chunks = chunk_text(
                page.cleaned_text,
                page_number=page.page_number,
                page_id=page.page_id,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                start_chunk_index=next_index,
                base_metadata=meta,
            )
        all_chunks.extend(page_chunks)
        next_index += len(page_chunks)
    return all_chunks


def _decode_bytes_streaming(data: bytes) -> str:
    """Decode bytes using UTF-8 with latin-1 fallback."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="replace")


def _parse_pdf_bytes(data: bytes, filename: str) -> list[ParsedPage]:
    """Parse PDF page-by-page using pdfplumber with pypdf fallback."""
    pages: list[ParsedPage] = []
    pypdf_reader: Optional[PdfReader] = None

    def _get_pypdf_text(page_idx_zero: int) -> str:
        nonlocal pypdf_reader
        if pypdf_reader is None:
            pypdf_reader = PdfReader(io.BytesIO(data))
        if page_idx_zero < len(pypdf_reader.pages):
            return pypdf_reader.pages[page_idx_zero].extract_text() or ""
        return ""

    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for idx, page in enumerate(pdf.pages):
                raw = page.extract_text() or ""
                if not raw.strip():
                    raw = _get_pypdf_text(idx)
                cleaned = clean_text(raw)
                pages.append(
                    ParsedPage(
                        page_number=idx + 1,
                        raw_text=raw,
                        cleaned_text=cleaned,
                        title=f"{filename} - Page {idx + 1}",
                        metadata={"parser": "pdfplumber"},
                    )
                )
    except Exception as exc:
        logger.warning("pdfplumber failed for %s, falling back to pypdf: %s", filename, exc)
        reader = PdfReader(io.BytesIO(data))
        for idx, page in enumerate(reader.pages):
            raw = page.extract_text() or ""
            cleaned = clean_text(raw)
            pages.append(
                ParsedPage(
                    page_number=idx + 1,
                    raw_text=raw,
                    cleaned_text=cleaned,
                    title=f"{filename} - Page {idx + 1}",
                    metadata={"parser": "pypdf"},
                )
            )

    return pages


def _parse_docx_bytes(data: bytes, filename: str, *, page_char_budget: int = 3500) -> list[ParsedPage]:
    """Parse DOCX paragraphs and tables, preserving explicit or logical page breaks."""
    doc = DocxDocument(io.BytesIO(data))
    blocks: list[str] = []
    explicit_pages: list[list[str]] = [[]]

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            explicit_pages[-1].append(text)
        # Check for explicit Word page breaks inside runs
        has_break = False
        for run in para.runs:
            xml = run._element.xml
            if 'w:type="page"' in xml or "<w:lastRenderedPageBreak" in xml:
                has_break = True
                break
        if has_break and explicit_pages[-1]:
            explicit_pages.append([])

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                explicit_pages[-1].append(" | ".join(cells))

    # Flatten non-empty pages, or split long single-page docs into logical pages
    non_empty_pages = [p for p in explicit_pages if p]
    if len(non_empty_pages) > 1:
        pages: list[ParsedPage] = []
        for idx, page_blocks in enumerate(non_empty_pages, start=1):
            raw = "\n\n".join(page_blocks)
            pages.append(
                ParsedPage(
                    page_number=idx,
                    raw_text=raw,
                    cleaned_text=clean_text(raw),
                    title=f"{filename} - Page {idx}",
                    metadata={"parser": "python-docx"},
                )
            )
        return pages

    all_blocks = non_empty_pages[0] if non_empty_pages else blocks
    if not all_blocks:
        return [
            ParsedPage(
                page_number=1,
                raw_text="",
                cleaned_text="",
                title=filename,
                metadata={"parser": "python-docx"},
            )
        ]

    pages = []
    current_lines: list[str] = []
    current_len = 0
    page_num = 1
    for block in all_blocks:
        if current_lines and current_len + len(block) > page_char_budget:
            raw = "\n\n".join(current_lines)
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    raw_text=raw,
                    cleaned_text=clean_text(raw),
                    title=f"{filename} - Page {page_num}",
                    metadata={"parser": "python-docx"},
                )
            )
            page_num += 1
            current_lines = []
            current_len = 0
        current_lines.append(block)
        current_len += len(block) + 2

    if current_lines:
        raw = "\n\n".join(current_lines)
        pages.append(
            ParsedPage(
                page_number=page_num,
                raw_text=raw,
                cleaned_text=clean_text(raw),
                title=f"{filename} - Page {page_num}",
                metadata={"parser": "python-docx"},
            )
        )

    return pages


def _parse_text_stream(
    data: bytes,
    filename: str,
    *,
    is_csv: bool = False,
    page_char_budget: int = 6000,
) -> list[ParsedPage]:
    """Stream-decode TXT/MD/CSV line by line into bounded ParsedPage sections."""
    text_stream = io.StringIO(_decode_bytes_streaming(data))
    formatted_lines: list[str] = []

    if is_csv:
        reader = csv.reader(text_stream)
        headers: Optional[list[str]] = None
        for row_idx, row in enumerate(reader):
            if not any(cell.strip() for cell in row):
                continue
            if row_idx == 0:
                headers = [h.strip() for h in row]
                formatted_lines.append("Columns: " + " | ".join(headers))
            elif headers and len(headers) == len(row):
                pairs = [f"{headers[i]}: {row[i].strip()}" for i in range(len(row)) if row[i].strip()]
                formatted_lines.append(" | ".join(pairs))
            else:
                formatted_lines.append(" | ".join(cell.strip() for cell in row))
    else:
        for line in text_stream:
            formatted_lines.append(line.rstrip("\r\n"))

    if not formatted_lines:
        return [
            ParsedPage(
                page_number=1,
                raw_text="",
                cleaned_text="",
                title=filename,
                metadata={"parser": "csv" if is_csv else "text"},
            )
        ]

    pages: list[ParsedPage] = []
    buf: list[str] = []
    buf_len = 0
    page_num = 1
    for line in formatted_lines:
        if buf and buf_len + len(line) > page_char_budget:
            raw = "\n".join(buf)
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    raw_text=raw,
                    cleaned_text=clean_text(raw),
                    title=f"{filename} - Section {page_num}",
                    metadata={"parser": "csv" if is_csv else "text"},
                )
            )
            page_num += 1
            buf = []
            buf_len = 0
        buf.append(line)
        buf_len += len(line) + 1

    if buf:
        raw = "\n".join(buf)
        pages.append(
            ParsedPage(
                page_number=page_num,
                raw_text=raw,
                cleaned_text=clean_text(raw),
                title=filename if page_num == 1 else f"{filename} - Section {page_num}",
                metadata={"parser": "csv" if is_csv else "text"},
            )
        )

    return pages


class _StdlibHTMLTextParser(StdlibHTMLParser):
    """Lightweight stdlib HTML text extractor fallback when selectolax/bs4 are unavailable."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        elif lower == "title":
            self.in_title = True

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in {"script", "style", "noscript", "svg"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif lower == "title":
            self.in_title = False
        elif lower in {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr"}:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self.in_title:
            self.title_parts.append(data)
        else:
            self.text_parts.append(data)


@dataclass
class ExtractedArticle:
    """Structured Markdown and metadata extracted from a support documentation article."""

    title: str
    canonical_url: str
    article_id: Optional[str]
    lastmod: Optional[str]
    markdown_text: str
    cleaned_text: str
    headings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


_NOISE_SELECTORS = (
    "script, style, noscript, svg, nav, footer, aside, form, "
    "[role='navigation'], .breadcrumb, .breadcrumbs, .cookie-banner, "
    ".cookie-notice, #cookie-notice, .related-articles, .article-votes, "
    ".feedback-form, .sidebar, .social-share, .advertisement, .ad-banner"
)


def _clean_article_title(raw_title: str) -> str:
    cleaned = clean_text(raw_title)
    for suffix in (
        "| Brilliant Directories Documentation | BD Support",
        "| Brilliant Directories Documentation",
        "| BD Support",
    ):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()
    return cleaned.strip(" -|")


def _node_to_markdown(node: Any) -> str:
    """Convert BeautifulSoup DOM subtree into clean Markdown preserving lists, steps, tables, and code."""
    from bs4 import NavigableString, Tag

    blocks: list[str] = []

    def _inline_text(el: Any) -> str:
        if isinstance(el, NavigableString):
            return str(el)
        if not isinstance(el, Tag):
            return ""
        name = el.name.lower()
        if name == "code" and (el.parent is None or el.parent.name.lower() != "pre"):
            txt = el.get_text(" ", strip=True)
            return f"`{txt}`" if txt else ""
        if name == "br":
            return "\n"
        if name == "a":
            txt = el.get_text(" ", strip=True)
            href = (el.get("href") or "").strip()
            if txt and href and href.startswith(("http://", "https://")):
                return f"[{txt}]({href})"
            return txt
        return "".join(_inline_text(c) for c in el.children)

    def _walk(el: Any) -> None:
        if not isinstance(el, Tag):
            return
        name = el.name.lower()
        if name in {"h1", "h2", "h3", "h4"}:
            level = int(name[1])
            txt = _MULTISPACE_RE.sub(" ", el.get_text(" ", strip=True)).strip()
            if txt:
                blocks.append(f"{'#' * level} {txt}")
            return
        if name == "pre":
            code_txt = el.get_text("\n").strip("\n")
            if code_txt.strip():
                blocks.append(f"```\n{code_txt}\n```")
            return
        if name in {"ul", "ol"}:
            lines: list[str] = []
            idx = 1
            for li in el.find_all("li", recursive=False):
                item_txt = _MULTISPACE_RE.sub(" ", _inline_text(li)).strip()
                if item_txt:
                    prefix = f"{idx}." if name == "ol" else "-"
                    lines.append(f"{prefix} {item_txt}")
                    idx += 1
            if lines:
                blocks.append("\n".join(lines))
            return
        if name == "table":
            rows_md: list[str] = []
            for r_idx, tr in enumerate(el.find_all("tr")):
                cells = [
                    _MULTISPACE_RE.sub(" ", c.get_text(" ", strip=True)).replace("|", "\\|").strip()
                    for c in tr.find_all(["th", "td"])
                ]
                if any(cells):
                    rows_md.append("| " + " | ".join(cells) + " |")
                    if r_idx == 0:
                        rows_md.append("| " + " | ".join("---" for _ in cells) + " |")
            if rows_md:
                blocks.append("\n".join(rows_md))
            return
        if name in {"p", "blockquote"}:
            txt = _MULTISPACE_RE.sub(" ", _inline_text(el)).strip()
            if txt:
                blocks.append(f"> {txt}" if name == "blockquote" else txt)
            return

        # Generic container: recurse into block children or emit direct text if leaf
        block_children = el.find_all(
            ["h1", "h2", "h3", "h4", "p", "ul", "ol", "table", "pre", "blockquote", "div", "section"],
            recursive=False,
        )
        if block_children:
            for child in el.children:
                if isinstance(child, Tag):
                    _walk(child)
                elif isinstance(child, NavigableString):
                    t = _MULTISPACE_RE.sub(" ", str(child)).strip()
                    if t:
                        blocks.append(t)
        else:
            txt = _MULTISPACE_RE.sub(" ", _inline_text(el)).strip()
            if txt:
                blocks.append(txt)

    _walk(node)
    joined = "\n\n".join(b for b in blocks if b.strip())
    return _MULTINEWLINE_RE.sub("\n\n", joined).strip()


def extract_article_markdown(
    html: str,
    source_url: str,
    *,
    lastmod: Optional[str] = None,
) -> ExtractedArticle:
    """Extract clean article Markdown, canonical URL, headings, and metadata from HTML."""
    from bs4 import BeautifulSoup
    from app.services.knowledge.crawler import extract_article_id_from_url

    soup = BeautifulSoup(html, "html.parser")

    canon_tag = soup.find("link", rel="canonical")
    canonical_url = (canon_tag.get("href") or "").strip() if canon_tag else ""
    if not canonical_url:
        canonical_url = source_url

    detected_lastmod = lastmod
    if not detected_lastmod:
        meta_mod = soup.find("meta", attrs={"property": "article:modified_time"}) or soup.find(
            "meta", attrs={"name": "last-modified"}
        )
        if meta_mod and meta_mod.get("content"):
            detected_lastmod = str(meta_mod["content"]).strip()

    # Extract clean article title before decomposing containers
    raw_title = ""
    h1_node = soup.select_one("h1.heading, .article-header h1, main h1, article h1, h1")
    if h1_node is not None and h1_node.get_text(" ", strip=True):
        raw_title = h1_node.get_text(" ", strip=True)
    elif soup.title and soup.title.string:
        raw_title = soup.title.string
    title = _clean_article_title(raw_title) or source_url

    # Strip navigation, footers, cookie notices, breadcrumbs, ads, scripts
    for noise in soup.select(_NOISE_SELECTORS):
        noise.decompose()

    article_root = (
        soup.select_one("#article-body")
        or soup.select_one(".article-body")
        or soup.select_one("article")
        or soup.select_one("main")
        or soup.body
        or soup
    )

    body_md = _node_to_markdown(article_root)
    if not body_md and article_root is not None:
        body_md = clean_text(article_root.get_text(separator="\n"))

    # Ensure top H1 title anchors the Markdown document without duplicating an existing identical H1
    first_line = body_md.splitlines()[0].strip() if body_md else ""
    if first_line.lower() != f"# {title}".lower():
        markdown_text = f"# {title}\n\n{body_md}".strip()
    else:
        markdown_text = body_md

    headings = [
        line.lstrip("# ").strip()
        for line in markdown_text.splitlines()
        if line.strip().startswith("#")
    ]
    article_id = extract_article_id_from_url(canonical_url) or extract_article_id_from_url(source_url)

    return ExtractedArticle(
        title=title,
        canonical_url=canonical_url,
        article_id=article_id,
        lastmod=detected_lastmod,
        markdown_text=markdown_text,
        cleaned_text=clean_text(markdown_text),
        headings=headings,
        metadata={
            "parser": "article_markdown",
            "article_url": source_url,
            "canonical_url": canonical_url,
            "article_id": article_id,
            "article_title": title,
            "lastmod": detected_lastmod,
            "structured_markdown": True,
        },
    )


def _parse_html_bytes(data: bytes, title_fallback: str) -> tuple[str, list[ParsedPage]]:
    """Extract clean readable text and title from HTML via selectolax, BS4, or stdlib fallback."""
    html = _decode_bytes_streaming(data)
    page_title = title_fallback
    extracted = ""

    try:
        from selectolax.parser import HTMLParser as SelectolaxParser

        tree = SelectolaxParser(html)
        for tag_name in ("script", "style", "noscript", "svg"):
            for node in tree.css(tag_name):
                node.decompose()
        title_node = tree.css_first("title")
        if title_node is not None and title_node.text(strip=True):
            page_title = title_node.text(strip=True)
        body_node = tree.css_first("main") or tree.css_first("article") or tree.body or tree.root
        if body_node is not None:
            extracted = body_node.text(separator="\n", strip=True)
    except Exception:
        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "noscript", "svg"]):
                tag.decompose()
            if soup.title and soup.title.string and soup.title.string.strip():
                page_title = soup.title.string.strip()
            extracted = soup.get_text(separator="\n")
        except Exception:
            fallback_parser = _StdlibHTMLTextParser()
            fallback_parser.feed(html)
            raw_title = "".join(fallback_parser.title_parts).strip()
            if raw_title:
                page_title = raw_title
            extracted = "".join(fallback_parser.text_parts)

    cleaned = clean_text(extracted)
    return page_title, [
        ParsedPage(
            page_number=1,
            raw_text=extracted,
            cleaned_text=cleaned,
            title=page_title,
            metadata={"parser": "html"},
        )
    ]


async def _parse_image_bytes(
    data: bytes,
    filename: str,
    mime_type: Optional[str],
    *,
    ai_router: Optional[AIProviderRouter] = None,
) -> list[ParsedPage]:
    """Validate/normalize image with Pillow and extract text via Gemini VISION_OCR."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            img_format = (img.format or "PNG").upper()
            normalized_buf = io.BytesIO()
            if img.mode not in ("RGB", "RGBA", "L"):
                converted = img.convert("RGB")
                converted.save(normalized_buf, format="PNG")
                ocr_bytes = normalized_buf.getvalue()
                ocr_mime = "image/png"
            else:
                ocr_bytes = data
                ocr_mime = mime_type or f"image/{img_format.lower()}"
    except Exception as exc:
        raise ValidationError(f"Invalid or corrupted image file '{filename}': {exc}") from exc

    router = ai_router or default_ai_router
    ai_resp = await router.execute(
        AIRequest(
            task_type=AITaskType.VISION_OCR,
            prompt=(
                "Extract all readable text, headings, tables, diagrams, and key technical details "
                "from this image accurately. Preserve logical structure without fabricating content."
            ),
            image_bytes=ocr_bytes,
            image_mime_type=ocr_mime,
            temperature=0.1,
            max_tokens=2048,
        )
    )

    raw_text = ai_resp.raw_text
    cleaned = clean_text(raw_text)
    return [
        ParsedPage(
            page_number=1,
            raw_text=raw_text,
            cleaned_text=cleaned,
            title=filename,
            metadata={
                "parser": "vision_ocr",
                "width": width,
                "height": height,
                "format": img_format,
                "model_used": ai_resp.model_used,
                "provider_used": ai_resp.provider_used.value,
            },
        )
    ]


async def parse_document(
    data: bytes,
    *,
    filename: str,
    mime_type: Optional[str] = None,
    title: Optional[str] = None,
    ai_router: Optional[AIProviderRouter] = None,
) -> ParsedDocument:
    """Parse PDF, DOCX, TXT, MD, CSV, HTML, or image bytes into ordered ParsedPages."""
    if not data:
        raise ValidationError("Document content is empty")

    ext = Path(filename).suffix.lower()
    inferred_title = (title or Path(filename).stem or filename).strip()
    lower_mime = (mime_type or "").lower()

    if ext == ".pdf" or "pdf" in lower_mime:
        pages = _parse_pdf_bytes(data, filename)
        return ParsedDocument(
            title=inferred_title,
            source_type="pdf",
            mime_type=mime_type or "application/pdf",
            pages=pages,
        )

    if ext == ".docx" or "wordprocessingml" in lower_mime:
        pages = _parse_docx_bytes(data, filename)
        return ParsedDocument(
            title=inferred_title,
            source_type="docx",
            mime_type=mime_type or "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            pages=pages,
        )

    if ext == ".csv" or "csv" in lower_mime:
        pages = _parse_text_stream(data, filename, is_csv=True)
        return ParsedDocument(
            title=inferred_title,
            source_type="csv",
            mime_type=mime_type or "text/csv",
            pages=pages,
        )

    if ext in _HTML_EXTENSIONS or "html" in lower_mime:
        html_title, pages = _parse_html_bytes(data, inferred_title)
        return ParsedDocument(
            title=title or html_title,
            source_type="web",
            mime_type=mime_type or "text/html",
            pages=pages,
        )

    if ext in _IMAGE_EXTENSIONS or lower_mime.startswith("image/"):
        pages = await _parse_image_bytes(data, filename, mime_type, ai_router=ai_router)
        return ParsedDocument(
            title=inferred_title,
            source_type="image",
            mime_type=mime_type or "image/png",
            pages=pages,
        )

    if ext in _TEXT_EXTENSIONS or lower_mime.startswith("text/") or not ext:
        pages = _parse_text_stream(data, filename, is_csv=False)
        source_type = "markdown" if ext in {".md", ".markdown"} else "text"
        return ParsedDocument(
            title=inferred_title,
            source_type=source_type,
            mime_type=mime_type or "text/plain",
            pages=pages,
        )

    raise ValidationError(f"Unsupported document format for '{filename}'")
