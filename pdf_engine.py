from __future__ import annotations

import io
import os
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf

try:
    from fontTools.ttLib import TTFont
except Exception:
    TTFont = None


@dataclass
class FontResource:
    pdf_name: str = ""
    family: str = ""
    style: str = "Regular"
    bold: bool = False
    italic: bool = False
    embedded_bytes: Optional[bytes] = None
    embedded_ext: str = ""
    system_font_path: Optional[str] = None
    source_label: str = "Fallback"


@dataclass
class TextSpan:
    page_index: int
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float]
    text: str
    font_name: str
    font_size: float
    color: int
    flags: int = 0
    ascender: float = 1.0
    descender: float = -0.2
    font: FontResource = field(default_factory=FontResource)


@dataclass
class FindOccurrence:
    page_index: int
    span: TextSpan
    edit_span: TextSpan
    match_start: int
    match_end: int
    context: str


@dataclass
class ParagraphRegion:
    page_index: int
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float]
    original_text: str
    flow_text: str
    font_name: str
    font_size: float
    color: int
    flags: int
    ascender: float
    descender: float
    font: FontResource
    line_spacing: float
    bottom_padding: float
    right_limit: float
    available_bottom: float
    original_line_count: int
    box_left: float = 0.0
    alignment_hint: str = "preserve"
    mixed_formatting: bool = False
    original_line_xs: list[float] = field(default_factory=list)
    original_line_rights: list[float] = field(default_factory=list)


@dataclass
class ParagraphLayout:
    lines: list[str]
    required_line_count: int
    original_line_count: int
    line_spacing: float
    required_bottom: float
    available_bottom: float
    remaining_space: float
    overlap: float
    status: str
    required_bbox: tuple[float, float, float, float]
    box_bottom: float = 0.0
    collision_bottom: float = 0.0
    box_shortage: float = 0.0
    collision_overlap: float = 0.0
    line_x_positions: list[float] = field(default_factory=list)


@dataclass
class SingleLineLayout:
    new_width: float
    original_width: float
    right_clearance: float
    collision_overlap: float
    page_overflow: float
    status: str


@dataclass
class EditOperation:
    mode: str
    page_index: int
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float]
    original_text: str
    new_text: str
    font_name: str
    font_size: float
    source_font_size: float
    color: int
    flags: int
    font: FontResource
    right_limit: float = 0.0
    available_bottom: float = 0.0
    line_spacing: float = 0.0
    bottom_padding: float = 0.0
    original_line_count: int = 1
    mixed_formatting: bool = False
    box_bottom: float = 0.0
    box_left: float = 0.0
    alignment: str = "preserve"
    preserve_alignment: str = "left"
    original_line_xs: list[float] = field(default_factory=list)
    original_line_rights: list[float] = field(default_factory=list)


@dataclass(frozen=True)
class ImageOperation:
    page_index: int
    bbox: tuple[float, float, float, float]  # visible page coordinates in points
    data: bytes = field(repr=False)


class PdfEngine:
    """Core PDF logic for Quick PDF Edit by HTCONG.

    V2.8 preserves the V2.7 accuracy-refinement, merge, extraction, and Page Organizer engines and adds isolated exact-text Find & Replace support. It preserves prior behavior while
    improving font fidelity, paragraph alignment preservation, click selection,
    redaction precision, and real-coordinate collision checks.
    """

    def __init__(self):
        self.original_bytes: Optional[bytes] = None
        self.path: Optional[Path] = None
        self.doc: Optional[pymupdf.Document] = None
        self.operations: list[EditOperation | ImageOperation] = []
        self.redo_stack: list[EditOperation | ImageOperation] = []
        self._font_cache: dict[tuple[int, str], FontResource] = {}

    @property
    def is_open(self) -> bool:
        return self.doc is not None

    @property
    def page_count(self) -> int:
        return self.doc.page_count if self.doc else 0

    def page_bounds(self, page_index: int) -> tuple[float, float, float, float]:
        if not self.doc:
            raise ValueError("No PDF is open.")
        r = self.doc[page_index].rect
        return (float(r.x0), float(r.y0), float(r.x1), float(r.y1))

    def close(self):
        if self.doc is not None:
            try:
                self.doc.close()
            except Exception:
                pass
        self.doc = None

    # ---------- Merge utility ----------
    @staticmethod
    def inspect_merge_source(filename: str) -> dict:
        """Validate a disk PDF before adding it to the merge list."""
        p = Path(filename)
        if not p.exists() or not p.is_file():
            raise ValueError("File does not exist.")
        doc = pymupdf.open(str(p))
        try:
            if doc.needs_pass:
                raise ValueError("Password-protected PDF is not supported for merging.")
            if doc.page_count < 1:
                raise ValueError("PDF has no pages.")
            return {"page_count": int(doc.page_count), "path": str(p.resolve())}
        finally:
            doc.close()

    @staticmethod
    def merge_files(input_files: list[str], output_file: str) -> tuple[Path, int]:
        """Merge saved PDF files without rasterizing their pages.

        Page content is copied as native PDF content via Document.insert_pdf().
        Basic metadata from the first source and bookmarks from all sources are
        preserved where possible. The output is always written as a new file.
        """
        if len(input_files) < 2:
            raise ValueError("Please select at least two PDF files to merge.")

        sources = [Path(p).resolve() for p in input_files]
        for p in sources:
            if not p.exists() or not p.is_file():
                raise ValueError(f"PDF file not found: {p}")

        out = Path(output_file)
        if out.suffix.lower() != ".pdf":
            out = out.with_suffix(".pdf")
        out = out.resolve()

        if any(out == src for src in sources):
            raise ValueError("The output file must be different from every source PDF.")

        merged = pymupdf.open()
        combined_toc: list[list] = []
        page_offset = 0
        first_metadata: Optional[dict] = None

        try:
            for index, src_path in enumerate(sources):
                src = pymupdf.open(str(src_path))
                try:
                    if src.needs_pass:
                        raise ValueError(f"Password-protected PDF is not supported: {src_path.name}")
                    if src.page_count < 1:
                        raise ValueError(f"PDF has no pages: {src_path.name}")

                    if index == 0:
                        first_metadata = dict(src.metadata or {})

                    try:
                        toc = src.get_toc(simple=True) or []
                        for entry in toc:
                            if len(entry) >= 3 and isinstance(entry[2], int) and entry[2] > 0:
                                combined_toc.append([entry[0], entry[1], entry[2] + page_offset])
                    except Exception:
                        # Bookmarks are helpful, but never block a valid merge.
                        pass

                    merged.insert_pdf(
                        src,
                        links=1,
                        annots=1,
                        widgets=1,
                        join_duplicates=0,
                    )
                    page_offset += src.page_count
                finally:
                    src.close()

            if merged.page_count < 1:
                raise ValueError("No pages were merged.")

            if first_metadata:
                allowed = {
                    "title", "author", "subject", "keywords", "creator", "producer",
                    "creationDate", "modDate", "trapped"
                }
                metadata = {k: str(v) for k, v in first_metadata.items() if k in allowed and v is not None}
                try:
                    merged.set_metadata(metadata)
                except Exception:
                    pass

            if combined_toc:
                try:
                    merged.set_toc(combined_toc)
                except Exception:
                    pass

            out.parent.mkdir(parents=True, exist_ok=True)
            merged.save(
                str(out),
                garbage=4,
                deflate=True,
                use_objstms=1,
            )
            return out, int(merged.page_count)
        finally:
            merged.close()


    # ---------- Extract / split pages utility ----------
    @staticmethod
    def inspect_extract_source(filename: str) -> dict:
        """Validate one saved PDF before page extraction."""
        p = Path(filename)
        if not p.exists() or not p.is_file():
            raise ValueError("File does not exist.")
        doc = pymupdf.open(str(p))
        try:
            if doc.needs_pass:
                raise ValueError("Password-protected PDF is not supported for page extraction.")
            if doc.page_count < 1:
                raise ValueError("PDF has no pages.")
            return {"page_count": int(doc.page_count), "path": str(p.resolve())}
        finally:
            doc.close()

    @staticmethod
    def parse_page_selection(selection: str, page_count: int) -> list[int]:
        """Parse a 1-based page selection expression.

        Supported examples:
            1-3
            1,3,7
            1-3,5,7-9
            7,3,1
            5-3      (descending range is allowed)

        The returned page numbers are 1-based and preserve the exact requested
        order. Repeated pages are intentionally preserved so the user can
        duplicate a page in the output if desired.
        """
        if page_count < 1:
            raise ValueError("The source PDF has no pages.")
        text = (selection or "").strip()
        if not text:
            raise ValueError("Enter at least one page number.")

        text = text.replace("–", "-").replace("—", "-").replace(";", ",")
        tokens = [t.strip() for t in text.split(",")]
        if any(not t for t in tokens):
            raise ValueError("Remove empty items between commas.")

        pages: list[int] = []
        for token in tokens:
            m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
            if m:
                start = int(m.group(1))
                end = int(m.group(2))
                if start < 1 or start > page_count or end < 1 or end > page_count:
                    raise ValueError(
                        f"Range {start}-{end} is outside the valid page range 1-{page_count}."
                    )
                step = 1 if end >= start else -1
                pages.extend(range(start, end + step, step))
                continue

            if re.fullmatch(r"\d+", token):
                page = int(token)
                if page < 1 or page > page_count:
                    raise ValueError(
                        f"Page {page} is outside the valid page range 1-{page_count}."
                    )
                pages.append(page)
                continue

            raise ValueError(
                f'Cannot understand "{token}". Use formats such as 1,3,7 or 1-3,5,7-9.'
            )

        if not pages:
            raise ValueError("No pages selected.")
        return pages

    @staticmethod
    def extract_pages(source_file: str, pages: list[int], output_file: str) -> tuple[Path, int]:
        """Copy selected source pages into one new PDF without rasterizing them.

        `pages` contains 1-based source page numbers. Order and duplicates are
        preserved exactly, allowing selections such as [1, 3, 7] or [7, 3, 1].
        """
        src_path = Path(source_file).resolve()
        if not src_path.exists() or not src_path.is_file():
            raise ValueError(f"PDF file not found: {src_path}")
        if not pages:
            raise ValueError("Please select at least one page.")

        out = Path(output_file)
        if out.suffix.lower() != ".pdf":
            out = out.with_suffix(".pdf")
        out = out.resolve()
        if out == src_path:
            raise ValueError("The output file must be different from the source PDF.")

        src = pymupdf.open(str(src_path))
        result = pymupdf.open()
        try:
            if src.needs_pass:
                raise ValueError("Password-protected PDF is not supported for page extraction.")
            if src.page_count < 1:
                raise ValueError("PDF has no pages.")

            for page_no in pages:
                if not isinstance(page_no, int) or page_no < 1 or page_no > src.page_count:
                    raise ValueError(
                        f"Page {page_no} is outside the valid page range 1-{src.page_count}."
                    )
                idx = page_no - 1
                result.insert_pdf(
                    src,
                    from_page=idx,
                    to_page=idx,
                    links=1,
                    annots=1,
                    widgets=1,
                    join_duplicates=0,
                )

            if result.page_count < 1:
                raise ValueError("No pages were extracted.")

            # Keep basic document metadata from the source where possible.
            metadata = dict(src.metadata or {})
            if metadata:
                allowed = {
                    "title", "author", "subject", "keywords", "creator", "producer",
                    "creationDate", "modDate", "trapped"
                }
                cleaned = {k: str(v) for k, v in metadata.items() if k in allowed and v is not None}
                try:
                    result.set_metadata(cleaned)
                except Exception:
                    pass

            out.parent.mkdir(parents=True, exist_ok=True)
            result.save(
                str(out),
                garbage=4,
                deflate=True,
                use_objstms=1,
            )
            return out, int(result.page_count)
        finally:
            result.close()
            src.close()


    # ---------- Page Organizer utility ----------
    @staticmethod
    def inspect_organizer_source(filename: str) -> dict:
        """Validate a saved PDF before loading its pages into Page Organizer."""
        p = Path(filename)
        if not p.exists() or not p.is_file():
            raise ValueError("File does not exist.")
        doc = pymupdf.open(str(p))
        try:
            if doc.needs_pass:
                raise ValueError("Password-protected PDF is not supported in Page Organizer.")
            if doc.page_count < 1:
                raise ValueError("PDF has no pages.")
            return {
                "page_count": int(doc.page_count),
                "path": str(p.resolve()),
                "name": p.name,
            }
        finally:
            doc.close()

    @staticmethod
    def render_organizer_thumbnails(
        filename: str,
        max_width: int = 145,
        max_height: int = 185,
    ) -> list[dict]:
        """Render small PNG thumbnails for all pages of a saved PDF.

        Thumbnails are only UI previews. Page Organizer output itself always uses
        native PDF page copying and never rasterizes the actual output pages.
        """
        p = Path(filename).resolve()
        if not p.exists() or not p.is_file():
            raise ValueError(f"PDF file not found: {p}")

        doc = pymupdf.open(str(p))
        results: list[dict] = []
        try:
            if doc.needs_pass:
                raise ValueError("Password-protected PDF is not supported in Page Organizer.")
            if doc.page_count < 1:
                raise ValueError("PDF has no pages.")

            for i in range(doc.page_count):
                page = doc[i]
                rect = page.rect
                w = max(1.0, float(rect.width))
                h = max(1.0, float(rect.height))
                scale = min(float(max_width) / w, float(max_height) / h)
                scale = max(0.06, min(scale, 0.45))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                results.append(
                    {
                        "page_index": int(i),
                        "page_number": int(i + 1),
                        "width": int(pix.width),
                        "height": int(pix.height),
                        "png": pix.tobytes("png"),
                    }
                )
            return results
        finally:
            doc.close()

    @staticmethod
    def organize_pages(page_refs: list[dict], output_file: str) -> tuple[Path, int]:
        """Create one new PDF from Page Organizer page references.

        Each page reference is a dict with:
            source_path: source PDF path
            page_index: 0-based page index in that source
            rotation_delta: optional clockwise rotation delta in degrees

        The order of `page_refs` is the exact output order. Repeated references
        intentionally duplicate pages. Output pages are copied natively with
        insert_pdf(); thumbnails are never used for output.
        """
        if not page_refs:
            raise ValueError("Page Organizer has no pages to save.")

        normalized: list[dict] = []
        source_paths: list[Path] = []
        for pos, ref in enumerate(page_refs, start=1):
            if not isinstance(ref, dict):
                raise ValueError(f"Invalid page reference at output position {pos}.")
            src = Path(str(ref.get("source_path", ""))).resolve()
            if not src.exists() or not src.is_file():
                raise ValueError(f"Source PDF not found: {src}")
            try:
                page_index = int(ref.get("page_index"))
            except Exception as exc:
                raise ValueError(f"Invalid source page at output position {pos}.") from exc
            try:
                rotation_delta = int(ref.get("rotation_delta", 0)) % 360
            except Exception:
                rotation_delta = 0
            if rotation_delta not in (0, 90, 180, 270):
                raise ValueError("Page rotation must be 0, 90, 180, or 270 degrees.")
            normalized.append(
                {
                    "source_path": src,
                    "page_index": page_index,
                    "rotation_delta": rotation_delta,
                }
            )
            source_paths.append(src)

        out = Path(output_file)
        if out.suffix.lower() != ".pdf":
            out = out.with_suffix(".pdf")
        out = out.resolve()
        if any(out == src for src in source_paths):
            raise ValueError("The output file must be different from every source PDF.")

        result = pymupdf.open()
        docs: dict[Path, pymupdf.Document] = {}
        first_metadata: Optional[dict] = None
        try:
            # Open each source once. This is substantially faster than reopening it
            # for every page and also keeps page copying deterministic.
            for src_path in dict.fromkeys(source_paths):
                doc = pymupdf.open(str(src_path))
                if doc.needs_pass:
                    doc.close()
                    raise ValueError(f"Password-protected PDF is not supported: {src_path.name}")
                if doc.page_count < 1:
                    doc.close()
                    raise ValueError(f"PDF has no pages: {src_path.name}")
                docs[src_path] = doc

            first_doc = docs[normalized[0]["source_path"]]
            first_metadata = dict(first_doc.metadata or {})

            for pos, ref in enumerate(normalized, start=1):
                src = docs[ref["source_path"]]
                idx = ref["page_index"]
                if idx < 0 or idx >= src.page_count:
                    raise ValueError(
                        f"Source page {idx + 1} is outside {ref['source_path'].name} "
                        f"(1-{src.page_count}) at output position {pos}."
                    )

                result.insert_pdf(
                    src,
                    from_page=idx,
                    to_page=idx,
                    links=1,
                    annots=1,
                    widgets=1,
                    join_duplicates=0,
                )

                delta = ref["rotation_delta"]
                if delta:
                    new_page = result[result.page_count - 1]
                    new_page.set_rotation((int(new_page.rotation) + delta) % 360)

            if result.page_count < 1:
                raise ValueError("No pages were added to the organized PDF.")

            if first_metadata:
                allowed = {
                    "title", "author", "subject", "keywords", "creator", "producer",
                    "creationDate", "modDate", "trapped"
                }
                cleaned = {
                    k: str(v)
                    for k, v in first_metadata.items()
                    if k in allowed and v is not None
                }
                try:
                    result.set_metadata(cleaned)
                except Exception:
                    pass

            out.parent.mkdir(parents=True, exist_ok=True)
            result.save(
                str(out),
                garbage=4,
                deflate=True,
                use_objstms=1,
            )
            return out, int(result.page_count)
        finally:
            result.close()
            for doc in docs.values():
                try:
                    doc.close()
                except Exception:
                    pass

    def open(self, filename: str):
        p = Path(filename)
        data = p.read_bytes()
        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.page_count < 1:
            doc.close()
            raise ValueError("The PDF has no pages.")
        if doc.needs_pass:
            doc.close()
            raise ValueError("Password-protected PDFs are not supported.")
        # Scanned pages can accept images even when text selection is unavailable.
        self.close()
        self.original_bytes = data
        self.path = p
        self.doc = doc
        self.operations.clear()
        self.redo_stack.clear()
        self._font_cache.clear()

    # ---------- Selection ----------
    def find_span_at_point(self, page_index: int, x: float, y: float) -> Optional[TextSpan]:
        if not self.doc:
            return None
        page = self.doc[page_index]
        data = page.get_text("dict")
        click = pymupdf.Point(x, y)
        candidates: list[tuple[int, float, float, TextSpan]] = []

        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for sp in line.get("spans", []):
                    text = sp.get("text", "")
                    if not text.strip():
                        continue
                    bbox = sp.get("bbox")
                    origin = sp.get("origin")
                    if not bbox or not origin:
                        continue
                    rect = pymupdf.Rect(bbox)
                    hit = rect + (-2.5, -2.5, 2.5, 2.5)
                    if click in hit:
                        cx = (rect.x0 + rect.x1) / 2
                        cy = (rect.y0 + rect.y1) / 2
                        dist2 = (x - cx) ** 2 + (y - cy) ** 2
                        font_name = sp.get("font", "")
                        font_res = self.resolve_font_resource(page_index, font_name)
                        # Accuracy refinement: exact-hit spans win over expanded-hit
                        # spans; then prefer the smaller glyph box before center distance.
                        # This is more reliable where adjacent PDF spans nearly touch.
                        exact_hit = click in rect
                        area = max(0.01, rect.width * rect.height)
                        candidates.append((
                            0 if exact_hit else 1,
                            area,
                            dist2,
                            TextSpan(
                                page_index=page_index,
                                bbox=(rect.x0, rect.y0, rect.x1, rect.y1),
                                origin=(float(origin[0]), float(origin[1])),
                                text=text,
                                font_name=font_name,
                                font_size=float(sp.get("size", 11.0)),
                                color=int(sp.get("color", 0)),
                                flags=int(sp.get("flags", 0)),
                                ascender=float(sp.get("ascender", 1.0)),
                                descender=float(sp.get("descender", -0.2)),
                                font=font_res,
                            )
                        ))

        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        return candidates[0][3]

    def find_exact_text(self, query: str) -> list[FindOccurrence]:
        """Find exact, case-sensitive text occurrences on a single visual line.

        Each result contains both the exact match geometry (for highlighting) and
        a maximal same-style source run (for replacement). Replacing the whole run
        keeps surrounding text spacing natural when the new text is shorter or
        longer, while still using the stable single-line EditOperation engine.
        """
        if not self.doc:
            raise ValueError("No PDF is open.")
        query = query or ""
        if not query:
            raise ValueError("Enter text to find.")
        if "\n" in query or "\r" in query:
            raise ValueError("Find & Replace currently supports single-line exact text only.")

        results: list[FindOccurrence] = []
        qlen = len(query)

        for page_index in range(self.doc.page_count):
            page = self.doc[page_index]
            raw = page.get_text("rawdict", sort=True)

            for block in raw.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    char_records: list[dict] = []
                    line_chars: list[str] = []

                    for sp in line.get("spans", []):
                        font_name = str(sp.get("font", ""))
                        font_size = float(sp.get("size", 11.0))
                        color = int(sp.get("color", 0))
                        flags = int(sp.get("flags", 0))
                        ascender = float(sp.get("ascender", 1.0))
                        descender = float(sp.get("descender", -0.2))
                        span_origin = sp.get("origin")

                        for ch in sp.get("chars", []):
                            c = ch.get("c", "")
                            if not c:
                                continue
                            bbox = ch.get("bbox")
                            origin = ch.get("origin") or span_origin
                            if not bbox or not origin:
                                continue
                            signature = (font_name, round(font_size, 3), color, flags)
                            line_chars.append(c)
                            char_records.append({
                                "c": c,
                                "bbox": pymupdf.Rect(bbox),
                                "origin": (float(origin[0]), float(origin[1])),
                                "font_name": font_name,
                                "font_size": font_size,
                                "color": color,
                                "flags": flags,
                                "ascender": ascender,
                                "descender": descender,
                                "signature": signature,
                            })

                    if not char_records:
                        continue

                    line_text = "".join(line_chars)
                    start_pos = 0
                    while True:
                        idx = line_text.find(query, start_pos)
                        if idx < 0:
                            break
                        match = char_records[idx: idx + qlen]
                        if len(match) != qlen:
                            break

                        signatures = {rec["signature"] for rec in match}
                        baselines = [rec["origin"][1] for rec in match if rec["c"].strip()]
                        single_baseline = (max(baselines) - min(baselines) <= 0.75) if baselines else True

                        if len(signatures) == 1 and single_baseline:
                            sig = match[0]["signature"]

                            # Expand to the maximal contiguous same-style run. This
                            # usually corresponds to one PDF span but also handles PDF
                            # generators that arbitrarily split identical formatting.
                            run_start = idx
                            while run_start > 0:
                                prev = char_records[run_start - 1]
                                if prev["signature"] != sig or abs(prev["origin"][1] - match[0]["origin"][1]) > 0.75:
                                    break
                                run_start -= 1
                            run_end = idx + qlen
                            while run_end < len(char_records):
                                nxt = char_records[run_end]
                                if nxt["signature"] != sig or abs(nxt["origin"][1] - match[0]["origin"][1]) > 0.75:
                                    break
                                run_end += 1

                            run = char_records[run_start:run_end]
                            match_rects = [rec["bbox"] for rec in match]
                            mx0 = min(r.x0 for r in match_rects)
                            my0 = min(r.y0 for r in match_rects)
                            mx1 = max(r.x1 for r in match_rects)
                            my1 = max(r.y1 for r in match_rects)
                            first_match_visible = next((rec for rec in match if rec["c"].strip()), match[0])
                            font_res = self.resolve_font_resource(page_index, first_match_visible["font_name"])
                            match_span = TextSpan(
                                page_index=page_index,
                                bbox=(float(mx0), float(my0), float(mx1), float(my1)),
                                origin=(float(match[0]["origin"][0]), float(first_match_visible["origin"][1])),
                                text=query,
                                font_name=first_match_visible["font_name"],
                                font_size=float(first_match_visible["font_size"]),
                                color=int(first_match_visible["color"]),
                                flags=int(first_match_visible["flags"]),
                                ascender=float(first_match_visible["ascender"]),
                                descender=float(first_match_visible["descender"]),
                                font=font_res,
                            )

                            run_rects = [rec["bbox"] for rec in run]
                            rx0 = min(r.x0 for r in run_rects)
                            ry0 = min(r.y0 for r in run_rects)
                            rx1 = max(r.x1 for r in run_rects)
                            ry1 = max(r.y1 for r in run_rects)
                            first_run_visible = next((rec for rec in run if rec["c"].strip()), run[0])
                            run_text = "".join(rec["c"] for rec in run)
                            edit_span = TextSpan(
                                page_index=page_index,
                                bbox=(float(rx0), float(ry0), float(rx1), float(ry1)),
                                origin=(float(run[0]["origin"][0]), float(first_run_visible["origin"][1])),
                                text=run_text,
                                font_name=first_run_visible["font_name"],
                                font_size=float(first_run_visible["font_size"]),
                                color=int(first_run_visible["color"]),
                                flags=int(first_run_visible["flags"]),
                                ascender=float(first_run_visible["ascender"]),
                                descender=float(first_run_visible["descender"]),
                                font=font_res,
                            )

                            left = max(0, idx - 28)
                            right = min(len(line_text), idx + qlen + 28)
                            context = line_text[left:right].strip()
                            if left > 0:
                                context = "…" + context
                            if right < len(line_text):
                                context = context + "…"
                            results.append(FindOccurrence(
                                page_index=page_index,
                                span=match_span,
                                edit_span=edit_span,
                                match_start=idx - run_start,
                                match_end=idx - run_start + qlen,
                                context=context,
                            ))

                        start_pos = idx + max(1, qlen)

        return results

    def analyze_find_replace_operation(self, op: EditOperation) -> SingleLineLayout:
        """Character-level collision check for exact substring replacements.

        Unlike the normal single-line analyzer, this also sees characters that
        belong to the same original PDF span but sit immediately to the right of
        the matched substring. The stable manual Edit Text analyzer is unchanged.
        """
        if op.mode != "single":
            raise ValueError("Find & Replace analysis requires a single-line operation.")
        if not self.doc:
            raise ValueError("No PDF is open.")

        page = self.doc[op.page_index]
        new_width = self._text_width(op.font, op.new_text, op.font_size) if op.new_text else 0.0
        original_width = max(0.01, float(op.bbox[2]) - float(op.bbox[0]))
        new_left = float(op.origin[0])
        new_right = new_left + new_width
        page_right = float(page.rect.x1) - 1.0
        page_overflow = max(0.0, new_right - page_right)

        selected_rect = pymupdf.Rect(op.bbox)
        nearest_right = page_right
        raw = page.get_text("rawdict", sort=True)
        for block in raw.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for sp in line.get("spans", []):
                    for ch in sp.get("chars", []):
                        bbox = ch.get("bbox")
                        c = ch.get("c", "")
                        if not bbox or not c:
                            continue
                        r = pymupdf.Rect(bbox)
                        vertical_overlap = min(selected_rect.y1, r.y1) - max(selected_rect.y0, r.y0)
                        if vertical_overlap <= 0.5:
                            continue

                        # Skip characters physically inside the matched source area.
                        cx = (r.x0 + r.x1) / 2.0
                        cy = (r.y0 + r.y1) / 2.0
                        if pymupdf.Point(cx, cy) in (selected_rect + (-0.15, -0.15, 0.15, 0.15)):
                            continue
                        if r.x0 >= selected_rect.x1 - 0.15:
                            nearest_right = min(nearest_right, float(r.x0) - 0.25)

        right_clearance = nearest_right - new_right
        tolerance = max(0.75, float(op.font_size) * 0.06)
        collision_overlap = max(0.0, -right_clearance - tolerance)
        if page_overflow > tolerance or collision_overlap > 0.01:
            status = "overlap"
        elif right_clearance < max(1.5, float(op.font_size) * 0.18):
            status = "tight"
        else:
            status = "safe"

        return SingleLineLayout(
            new_width=float(new_width),
            original_width=float(original_width),
            right_clearance=float(right_clearance),
            collision_overlap=float(collision_overlap),
            page_overflow=float(max(0.0, page_overflow - tolerance)),
            status=status,
        )

    def commit_many(self, operations: list[EditOperation]):
        """Commit multiple already-built operations atomically using the stable engine."""
        if not operations:
            return
        if not self.doc:
            raise ValueError("No PDF is open.")

        for op in operations:
            if op.mode == "paragraph":
                layout = self.analyze_paragraph_operation(op)
                if layout.overlap > 0.01:
                    raise ValueError(
                        f"Paragraph on page {op.page_index + 1} does not fit safely "
                        f"({layout.overlap:.1f} pt conflict)."
                    )
            else:
                layout = self.analyze_find_replace_operation(op)
                if layout.status == "overlap":
                    if layout.page_overflow > 0.01:
                        raise ValueError(
                            f"Replacement on page {op.page_index + 1} exceeds the page boundary "
                            f"by {layout.page_overflow:.1f} pt."
                        )
                    raise ValueError(
                        f"Replacement on page {op.page_index + 1} would overlap nearby text "
                        f"by {layout.collision_overlap:.1f} pt."
                    )

        old_count = len(self.operations)
        old_redo = list(self.redo_stack)
        try:
            self.operations.extend(operations)
            self.redo_stack.clear()
            self._rebuild_current_document()
        except Exception:
            self.operations = self.operations[:old_count]
            self.redo_stack = old_redo
            self._rebuild_current_document()
            raise

    def find_paragraph_region(self, span: TextSpan) -> ParagraphRegion:
        """Detect a visual paragraph around the selected span.

        V2.4 no longer assumes that one visual paragraph equals one PDF text block.
        Many PDF generators split every rendered line into a separate block. We
        therefore group neighboring visual lines using baseline distance, font
        similarity, and one of three stable alignment cues: left edge, right edge,
        or center. This is still deliberately conservative to avoid merging distinct
        paragraphs.
        """
        if not self.doc:
            raise ValueError("No PDF is open.")

        page = self.doc[span.page_index]
        data = page.get_text("dict", sort=True)
        target_rect = pymupdf.Rect(span.bbox)
        target_center = pymupdf.Point(
            (target_rect.x0 + target_rect.x1) / 2,
            (target_rect.y0 + target_rect.y1) / 2,
        )

        def build_line_info(line, block_index: int, line_index: int):
            spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
            if not spans:
                return None
            rects = [pymupdf.Rect(s["bbox"]) for s in spans if s.get("bbox")]
            if not rects:
                return None
            x0 = min(r.x0 for r in rects)
            y0 = min(r.y0 for r in rects)
            x1 = max(r.x1 for r in rects)
            y1 = max(r.y1 for r in rects)
            bbox = pymupdf.Rect(x0, y0, x1, y1)
            origins = [s.get("origin") for s in spans if s.get("origin")]
            baseline = float(origins[0][1]) if origins else float(bbox.y1)
            sizes = [float(s.get("size", span.font_size)) for s in spans]
            median_size = float(statistics.median(sizes)) if sizes else span.font_size
            first_font = str(spans[0].get("font", ""))
            text = "".join(s.get("text", "") for s in spans)
            return {
                "line": line,
                "spans": spans,
                "bbox": bbox,
                "baseline": baseline,
                "x0": float(x0),
                "x1": float(x1),
                "center_x": float((x0 + x1) / 2.0),
                "font_size": median_size,
                "font_name": first_font,
                "text": text,
                "key": (block_index, line_index),
            }

        infos = []
        target_info = None
        for bi, block in enumerate(data.get("blocks", [])):
            if block.get("type") != 0:
                continue
            for li, line in enumerate(block.get("lines", [])):
                info = build_line_info(line, bi, li)
                if info is None:
                    continue
                infos.append(info)
                for sp in info["spans"]:
                    bbox = sp.get("bbox")
                    if bbox and target_center in (pymupdf.Rect(bbox) + (-1.5, -1.5, 1.5, 1.5)):
                        target_info = info

        if target_info is None:
            return self._single_span_as_paragraph(span)

        infos.sort(key=lambda i: (i["baseline"], i["x0"]))
        target_font_clean = self._clean_pdf_font_name(target_info["font_name"]).lower()
        x_tolerance = max(8.0, span.font_size * 0.9)
        max_step = max(22.0, span.font_size * 2.1)
        min_step = max(2.0, span.font_size * 0.35)

        def compatible(cur, candidate) -> bool:
            dy = abs(float(candidate["baseline"]) - float(cur["baseline"]))
            if not (min_step <= dy <= max_step):
                return False

            # Paragraph lines almost always keep comparable font size. This avoids
            # merging headings/captions with body text simply because they are close.
            if abs(float(candidate["font_size"]) - float(cur["font_size"])) > max(0.75, span.font_size * 0.10):
                return False

            cur_font = self._clean_pdf_font_name(cur["font_name"]).lower()
            cand_font = self._clean_pdf_font_name(candidate["font_name"]).lower()
            if target_font_clean and cur_font and cand_font and cur_font != cand_font:
                return False

            left_close = abs(float(candidate["x0"]) - float(cur["x0"])) <= x_tolerance
            right_close = abs(float(candidate["x1"]) - float(cur["x1"])) <= x_tolerance
            center_close = abs(float(candidate["center_x"]) - float(cur["center_x"])) <= x_tolerance
            return left_close or right_close or center_close

        selected = [target_info]
        selected_keys = {target_info["key"]}

        # Grow upward one visual line at a time. Same-baseline text in another column
        # is ignored because dy must be positive.
        cur = target_info
        while True:
            candidates = [
                i for i in infos
                if i["key"] not in selected_keys
                and i["baseline"] < cur["baseline"]
                and compatible(cur, i)
            ]
            if not candidates:
                break
            prev = min(candidates, key=lambda i: cur["baseline"] - i["baseline"])
            selected.insert(0, prev)
            selected_keys.add(prev["key"])
            cur = prev

        # Grow downward.
        cur = target_info
        while True:
            candidates = [
                i for i in infos
                if i["key"] not in selected_keys
                and i["baseline"] > cur["baseline"]
                and compatible(cur, i)
            ]
            if not candidates:
                break
            nxt = min(candidates, key=lambda i: i["baseline"] - cur["baseline"])
            selected.append(nxt)
            selected_keys.add(nxt["key"])
            cur = nxt

        selected_infos = sorted(selected, key=lambda i: (i["baseline"], i["x0"]))
        if len(selected_infos) == 1 and len(selected_infos[0]["spans"]) == 1:
            return self._single_span_as_paragraph(span)

        x0 = min(i["bbox"].x0 for i in selected_infos)
        y0 = min(i["bbox"].y0 for i in selected_infos)
        x1 = max(i["bbox"].x1 for i in selected_infos)
        y1 = max(i["bbox"].y1 for i in selected_infos)

        first_line = selected_infos[0]
        last_line = selected_infos[-1]
        first_origin_x = float(first_line["spans"][0].get("origin", (x0, first_line["baseline"]))[0])
        first_baseline = float(first_line["baseline"])
        last_baseline = float(last_line["baseline"])

        baselines = [float(i["baseline"]) for i in selected_infos]
        deltas = [b - a for a, b in zip(baselines, baselines[1:]) if b - a > 0.1]
        if deltas:
            line_spacing = float(statistics.median(deltas))
        else:
            line_spacing = max(span.font_size * 1.36, y1 - y0 + 1.0)
        bottom_padding = max(0.75, y1 - last_baseline)

        # Conservative visual width. Use the widest source line; the user can extend
        # it with the existing drag handle when additional wrapping width is desired.
        right_limit = min(float(x1), float(page.rect.x1) - 8.0)

        # Collision boundary: nearest unselected visual line below that horizontally
        # intersects this paragraph column.
        available_bottom = float(page.rect.y1) - 16.0
        column_x0 = min(float(i["x0"]) for i in selected_infos)
        column_x1 = max(float(i["x1"]) for i in selected_infos)
        for info in infos:
            if info["key"] in selected_keys:
                continue
            lr = info["bbox"]
            if lr.y0 <= y1 + 0.5:
                continue
            overlap_w = min(column_x1, lr.x1) - max(column_x0, lr.x0)
            if overlap_w <= 1.0:
                continue
            available_bottom = min(available_bottom, float(lr.y0) - 1.0)

        line_texts = [i["text"].rstrip() for i in selected_infos]
        original_text = "\n".join(line_texts)
        flow_text = " ".join(t.strip() for t in line_texts if t.strip())

        original_line_xs = [
            float(i["spans"][0].get("origin", (i["bbox"].x0, i["baseline"]))[0])
            for i in selected_infos
        ]
        original_line_rights = [float(i["bbox"].x1) for i in selected_infos]

        # Infer visual alignment from line geometry.
        alignment_hint = "left"
        if len(selected_infos) >= 2:
            lefts = [float(i["bbox"].x0) for i in selected_infos]
            rights = [float(i["bbox"].x1) for i in selected_infos]
            centers = [float((i["bbox"].x0 + i["bbox"].x1) / 2.0) for i in selected_infos]
            tol = max(2.0, span.font_size * 0.32)
            left_spread = max(lefts) - min(lefts)
            right_spread = max(rights) - min(rights)
            center_spread = max(centers) - min(centers)
            if right_spread <= tol and left_spread > tol * 1.25:
                alignment_hint = "right"
            elif center_spread <= tol and left_spread > tol and right_spread > tol:
                alignment_hint = "center"

        format_keys = set()
        for i in selected_infos:
            for sp in i["spans"]:
                if not sp.get("text", "").strip():
                    continue
                format_keys.add((
                    sp.get("font", ""),
                    round(float(sp.get("size", span.font_size)), 2),
                    int(sp.get("color", span.color)),
                    int(sp.get("flags", 0)),
                ))
        mixed = len(format_keys) > 1

        return ParagraphRegion(
            page_index=span.page_index,
            bbox=(float(x0), float(y0), float(x1), float(y1)),
            origin=(first_origin_x, first_baseline),
            original_text=original_text,
            flow_text=flow_text,
            font_name=span.font_name,
            font_size=span.font_size,
            color=span.color,
            flags=span.flags,
            ascender=span.ascender,
            descender=span.descender,
            font=span.font,
            line_spacing=line_spacing,
            bottom_padding=bottom_padding,
            right_limit=right_limit,
            available_bottom=max(float(y1), available_bottom),
            original_line_count=len(selected_infos),
            box_left=float(min(original_line_xs) if original_line_xs else first_origin_x),
            alignment_hint=alignment_hint,
            mixed_formatting=mixed,
            original_line_xs=original_line_xs,
            original_line_rights=original_line_rights,
        )

    def _single_span_as_paragraph(self, span: TextSpan) -> ParagraphRegion:
        """Create a paragraph region that preserves a standalone span exactly.

        This is intentionally span-based rather than block-based. PDF generators often
        use invisible spacing or broad text blocks for right-side dates / reference
        fields. Using the selected span's own bbox and origin prevents paragraph mode
        from snapping such text to the left side of the page.
        """
        if not self.doc:
            raise ValueError("No PDF is open.")
        page = self.doc[span.page_index]
        x0, y0, x1, y1 = span.bbox
        line_spacing = max(span.font_size * 1.36, y1 - y0 + 1.0)

        # Find the nearest lower text line that actually overlaps the selected span's
        # horizontal area. This keeps collision protection useful even for a one-line
        # paragraph region.
        available_bottom = float(page.rect.y1) - 16.0
        data = page.get_text("dict", sort=True)
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                lb = line.get("bbox")
                if not lb:
                    continue
                lr = pymupdf.Rect(lb)
                if lr.y0 <= y1 + 0.5:
                    continue
                overlap_w = min(x1, lr.x1) - max(x0, lr.x0)
                if overlap_w <= 1.0:
                    continue
                available_bottom = min(available_bottom, float(lr.y0) - 1.0)

        return ParagraphRegion(
            page_index=span.page_index,
            bbox=span.bbox,
            origin=span.origin,
            original_text=span.text,
            flow_text=span.text,
            font_name=span.font_name,
            font_size=span.font_size,
            color=span.color,
            flags=span.flags,
            ascender=span.ascender,
            descender=span.descender,
            font=span.font,
            line_spacing=line_spacing,
            bottom_padding=max(0.75, y1 - span.origin[1]),
            # Initial paragraph width equals the original text width. The user can
            # expand it with the right-side drag handle when multiline wrapping is
            # actually needed.
            right_limit=float(x1),
            available_bottom=max(float(y1), available_bottom),
            original_line_count=1,
            box_left=float(span.origin[0]),
            alignment_hint="left",
            mixed_formatting=False,
            original_line_xs=[float(span.origin[0])],
            original_line_rights=[float(span.bbox[2])],
        )

    # ---------- Font matching ----------
    def resolve_font_resource(self, page_index: int, span_font_name: str) -> FontResource:
        key = (page_index, span_font_name)
        if key in self._font_cache:
            return self._font_cache[key]

        result = FontResource(pdf_name=span_font_name)
        if not self.doc:
            return result

        page = self.doc[page_index]
        entries = page.get_fonts(full=True)
        chosen = None
        for entry in entries:
            if len(entry) >= 4 and entry[3] == span_font_name:
                chosen = entry
                break
        if chosen is None:
            for entry in entries:
                if len(entry) >= 4 and span_font_name and span_font_name in str(entry[3]):
                    chosen = entry
                    break

        if chosen is not None:
            xref = int(chosen[0])
            try:
                name, ext, _type, font_bytes = self.doc.extract_font(xref)
                result.pdf_name = name or span_font_name
                result.embedded_ext = ext or ""
                result.embedded_bytes = font_bytes or None
                family, style, bold, italic = self._read_font_metadata(font_bytes)
                result.family = family or self._clean_pdf_font_name(span_font_name)
                result.style = style
                result.bold = bold
                result.italic = italic
            except Exception:
                result.family = self._clean_pdf_font_name(span_font_name)
        else:
            result.family = self._clean_pdf_font_name(span_font_name)

        system_path = self._find_matching_windows_font(result.family, result.bold, result.italic)
        if system_path:
            result.system_font_path = str(system_path)
            result.source_label = f"Matched system font: {result.family or system_path.stem}"
        elif result.embedded_bytes:
            result.source_label = f"Embedded PDF font: {result.family or result.pdf_name}"
        else:
            result.source_label = "Fallback PDF font"

        self._font_cache[key] = result
        return result

    @staticmethod
    def _clean_pdf_font_name(name: str) -> str:
        if not name:
            return ""
        cleaned = re.sub(r"^[A-Z]{6}\+", "", name)
        cleaned = cleaned.replace("MT", "").replace("PS", "")
        return cleaned.strip()

    @staticmethod
    def _read_font_metadata(font_bytes: Optional[bytes]) -> tuple[str, str, bool, bool]:
        if not font_bytes or TTFont is None:
            return "", "Regular", False, False
        try:
            tt = TTFont(io.BytesIO(font_bytes), lazy=True)

            def preferred_name(name_id: int) -> str:
                records = [r for r in tt["name"].names if r.nameID == name_id]
                records.sort(key=lambda r: (r.langID != 0x409, r.platformID != 3))
                for rec in records:
                    try:
                        value = rec.toUnicode().strip()
                        if value:
                            return value
                    except Exception:
                        continue
                return ""

            family = preferred_name(1) or preferred_name(16)
            subfamily = preferred_name(2) or preferred_name(17) or "Regular"

            bold = False
            italic = False
            try:
                if "OS/2" in tt:
                    selection = int(tt["OS/2"].fsSelection)
                    italic = bool(selection & 0x01)
                    bold = bool(selection & 0x20)
            except Exception:
                pass
            try:
                if "head" in tt:
                    mac_style = int(tt["head"].macStyle)
                    bold = bold or bool(mac_style & 0x01)
                    italic = italic or bool(mac_style & 0x02)
            except Exception:
                pass

            style_lower = subfamily.lower()
            bold = bold or any(x in style_lower for x in ("bold", "black", "semibold", "demibold"))
            italic = italic or any(x in style_lower for x in ("italic", "oblique"))

            canonical_style = (
                "Bold Italic" if (bold and italic)
                else "Bold" if bold
                else "Italic" if italic
                else (subfamily or "Regular")
            )
            return family, canonical_style, bold, italic
        except Exception:
            return "", "Regular", False, False

    @staticmethod
    def _find_matching_windows_font(family: str, bold: bool, italic: bool) -> Optional[Path]:
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        fonts = windir / "Fonts"
        if not fonts.exists():
            return None

        key = (family or "").lower().strip().replace("-", " ")
        key = re.sub(r"\s+", " ", key)

        common: dict[str, dict[tuple[bool, bool], list[str]]] = {
            # Put specific family names before generic ones so e.g.
            # "Arial Unicode MS" does not silently fall back to plain Arial.
            "arial unicode ms": {
                (False, False): ["arialuni.ttf"],
            },
            "arial narrow": {
                (False, False): ["arialn.ttf"],
                (True, False): ["arialnb.ttf"],
                (False, True): ["arialni.ttf"],
                (True, True): ["arialnbi.ttf"],
            },
            "tahoma": {
                (False, False): ["tahoma.ttf"],
                (True, False): ["tahomabd.ttf"],
            },
            "arial": {
                (False, False): ["arial.ttf"],
                (True, False): ["arialbd.ttf"],
                (False, True): ["ariali.ttf"],
                (True, True): ["arialbi.ttf"],
            },
            "calibri": {
                (False, False): ["calibri.ttf"],
                (True, False): ["calibrib.ttf"],
                (False, True): ["calibrii.ttf"],
                (True, True): ["calibriz.ttf"],
            },
            "times new roman": {
                (False, False): ["times.ttf"],
                (True, False): ["timesbd.ttf"],
                (False, True): ["timesi.ttf"],
                (True, True): ["timesbi.ttf"],
            },
            "segoe ui": {
                (False, False): ["segoeui.ttf"],
                (True, False): ["segoeuib.ttf"],
                (False, True): ["segoeuii.ttf"],
                (True, True): ["segoeuiz.ttf"],
            },
            "verdana": {
                (False, False): ["verdana.ttf"],
                (True, False): ["verdanab.ttf"],
                (False, True): ["verdanai.ttf"],
                (True, True): ["verdanaz.ttf"],
            },
            "trebuchet ms": {
                (False, False): ["trebuc.ttf"],
                (True, False): ["trebucbd.ttf"],
                (False, True): ["trebucit.ttf"],
                (True, True): ["trebucbi.ttf"],
            },
            "georgia": {
                (False, False): ["georgia.ttf"],
                (True, False): ["georgiab.ttf"],
                (False, True): ["georgiai.ttf"],
                (True, True): ["georgiaz.ttf"],
            },
            "courier new": {
                (False, False): ["cour.ttf"],
                (True, False): ["courbd.ttf"],
                (False, True): ["couri.ttf"],
                (True, True): ["courbi.ttf"],
            },
        }

        matched_family = None
        for family_key in common:
            if family_key in key or key in family_key:
                matched_family = family_key
                break
        if matched_family:
            style_map = common[matched_family]
            names = style_map.get((bold, italic)) or style_map.get((bold, False)) or style_map.get((False, False), [])
            for filename in names:
                p = fonts / filename
                if p.exists():
                    return p
        return None

    # ---------- Operation builders ----------
    def make_operation(self, span: TextSpan, new_text: str, font_size: Optional[float] = None) -> EditOperation:
        return EditOperation(
            mode="single",
            page_index=span.page_index,
            bbox=span.bbox,
            origin=span.origin,
            original_text=span.text,
            new_text=new_text,
            font_name=span.font_name,
            font_size=float(font_size if font_size is not None else span.font_size),
            source_font_size=span.font_size,
            color=span.color,
            flags=span.flags,
            font=span.font,
        )

    def make_paragraph_operation(
        self,
        region: ParagraphRegion,
        new_text: str,
        font_size: Optional[float] = None,
        right_limit: Optional[float] = None,
        box_bottom: Optional[float] = None,
        line_spacing: Optional[float] = None,
        box_left: Optional[float] = None,
        alignment: Optional[str] = None,
    ) -> EditOperation:
        return EditOperation(
            mode="paragraph",
            page_index=region.page_index,
            bbox=region.bbox,
            origin=region.origin,
            original_text=region.original_text,
            new_text=new_text,
            font_name=region.font_name,
            font_size=float(font_size if font_size is not None else region.font_size),
            source_font_size=region.font_size,
            color=region.color,
            flags=region.flags,
            font=region.font,
            right_limit=float(right_limit if right_limit is not None else region.right_limit),
            available_bottom=region.available_bottom,
            line_spacing=float(line_spacing if line_spacing is not None else region.line_spacing),
            bottom_padding=region.bottom_padding,
            original_line_count=region.original_line_count,
            mixed_formatting=region.mixed_formatting,
            box_bottom=float(box_bottom if box_bottom is not None else region.available_bottom),
            box_left=float(box_left if box_left is not None else region.box_left or region.origin[0]),
            alignment=(alignment or "preserve"),
            preserve_alignment=(region.alignment_hint or "left"),
            original_line_xs=list(region.original_line_xs),
            original_line_rights=list(region.original_line_rights),
        )

    # ---------- Text measurement / wrapping ----------
    def _measurement_font(self, resource: FontResource, text: str = "") -> pymupdf.Font:
        # Use the same preference order as rendering. A matched full Windows font
        # preserves normal Unicode text extraction better than many embedded subset
        # fonts, while still matching the source family/style closely.
        if resource.system_font_path and Path(resource.system_font_path).exists():
            return pymupdf.Font(fontfile=resource.system_font_path)
        if resource.embedded_bytes and self._embedded_font_supports(resource.embedded_bytes, text or "Aa 123"):
            return pymupdf.Font(fontbuffer=resource.embedded_bytes)
        return pymupdf.Font(fontname=self._base14_font(resource.bold, resource.italic, resource.family))

    def _text_width(self, resource: FontResource, text: str, font_size: float) -> float:
        if not text:
            return 0.0
        try:
            f = self._measurement_font(resource, text)
            return float(f.text_length(text, fontsize=float(font_size)))
        except Exception:
            return float(len(text)) * float(font_size) * 0.55

    def _split_long_token(self, token: str, resource: FontResource, font_size: float, max_width: float) -> list[str]:
        if not token:
            return [""]
        parts: list[str] = []
        buf = ""
        for ch in token:
            candidate = buf + ch
            if buf and self._text_width(resource, candidate, font_size) > max_width:
                parts.append(buf)
                buf = ch
            else:
                buf = candidate
        if buf:
            parts.append(buf)
        return parts or [token]

    def wrap_text(self, text: str, resource: FontResource, font_size: float, max_width: float) -> list[str]:
        max_width = max(8.0, float(max_width))
        normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        logical_lines = normalized.split("\n")
        output: list[str] = []

        for logical in logical_lines:
            if logical == "":
                output.append("")
                continue

            words = logical.split()
            if not words:
                output.append("")
                continue

            current = ""
            for word in words:
                candidate = word if not current else current + " " + word
                if self._text_width(resource, candidate, font_size) <= max_width + 0.25:
                    current = candidate
                    continue

                if current:
                    output.append(current)
                    current = ""

                if self._text_width(resource, word, font_size) <= max_width + 0.25:
                    current = word
                else:
                    pieces = self._split_long_token(word, resource, font_size, max_width)
                    if pieces:
                        output.extend(pieces[:-1])
                        current = pieces[-1]

            if current or not output:
                output.append(current)

        return output

    def analyze_paragraph_operation(self, op: EditOperation) -> ParagraphLayout:
        if op.mode != "paragraph":
            raise ValueError("Paragraph analysis requires a paragraph operation.")

        box_left = float(op.box_left if op.box_left else op.origin[0])
        width = max(8.0, float(op.right_limit) - box_left)
        lines = self.wrap_text(op.new_text, op.font, op.font_size, width)
        if not op.new_text:
            lines = []

        line_spacing = max(1.0, float(op.line_spacing or op.font_size * 1.36))
        scale = float(op.font_size) / max(0.01, float(op.source_font_size))
        bottom_padding = max(0.5, float(op.bottom_padding) * scale)

        if lines:
            required_bottom = float(op.origin[1]) + (len(lines) - 1) * line_spacing + bottom_padding
        else:
            required_bottom = float(op.bbox[1])

        collision_bottom = float(op.available_bottom)
        box_bottom = float(op.box_bottom if op.box_bottom > 0 else collision_bottom)
        effective_bottom = min(box_bottom, collision_bottom)

        box_shortage = max(0.0, required_bottom - box_bottom)
        collision_overlap = max(0.0, required_bottom - collision_bottom)
        overlap = max(box_shortage, collision_overlap)
        remaining = effective_bottom - required_bottom

        if overlap > 0.01:
            status = "overlap"
        elif remaining < max(2.0, line_spacing * 0.30):
            status = "tight"
        else:
            status = "safe"

        alignment = (op.alignment or "preserve").lower()
        effective_alignment = (op.preserve_alignment or "left").lower() if alignment == "preserve" else alignment
        line_x_positions: list[float] = []
        visual_right = box_left
        visual_left = box_left
        for i, line in enumerate(lines):
            text_w = self._text_width(op.font, line, op.font_size) if line else 0.0

            # Lossless no-op preview: unchanged source text keeps every original
            # line start exactly. For edited right/center paragraphs, however,
            # preserve the detected alignment instead of freezing the old left edge.
            if (
                alignment == "preserve"
                and op.new_text == op.original_text
                and len(lines) == len(op.original_line_xs)
                and i < len(op.original_line_xs)
            ):
                x = float(op.original_line_xs[i])
            elif (
                alignment == "preserve"
                and effective_alignment == "left"
                and len(lines) == len(op.original_line_xs)
                and i < len(op.original_line_xs)
            ):
                # Preserve source indentation for left-aligned paragraphs.
                x = float(op.original_line_xs[i])
            elif effective_alignment == "right":
                # Preserve the paragraph's original right edge when possible.
                original_right = max(op.original_line_rights) if op.original_line_rights else float(op.right_limit)
                x = original_right - text_w
            elif effective_alignment == "center":
                if op.original_line_xs and op.original_line_rights:
                    centers = [
                        (lx + rx) / 2.0
                        for lx, rx in zip(op.original_line_xs, op.original_line_rights)
                    ]
                    original_center = float(statistics.median(centers)) if centers else (box_left + float(op.right_limit)) / 2.0
                    x = original_center - text_w / 2.0
                else:
                    x = box_left + max(0.0, (width - text_w) / 2.0)
            else:
                x = box_left if alignment != "preserve" else float(op.origin[0])

            x = max(box_left, x)
            line_x_positions.append(x)
            visual_left = min(visual_left, x)
            visual_right = max(visual_right, x + text_w)

        required_bbox = (
            float(visual_left),
            float(op.bbox[1]),
            max(float(op.right_limit), float(visual_right)),
            max(float(op.bbox[3]), required_bottom),
        )

        return ParagraphLayout(
            lines=lines,
            required_line_count=len(lines),
            original_line_count=op.original_line_count,
            line_spacing=line_spacing,
            required_bottom=required_bottom,
            available_bottom=effective_bottom,
            remaining_space=remaining,
            overlap=overlap,
            status=status,
            required_bbox=required_bbox,
            box_bottom=box_bottom,
            collision_bottom=collision_bottom,
            box_shortage=box_shortage,
            collision_overlap=collision_overlap,
            line_x_positions=line_x_positions,
        )

    def analyze_single_line_operation(self, op: EditOperation) -> SingleLineLayout:
        if op.mode != "single":
            raise ValueError("Single-line analysis requires a single-line operation.")
        if not self.doc:
            raise ValueError("No PDF is open.")

        page = self.doc[op.page_index]
        new_width = self._text_width(op.font, op.new_text, op.font_size) if op.new_text else 0.0
        original_width = max(0.01, float(op.bbox[2]) - float(op.bbox[0]))
        new_left = float(op.origin[0])
        new_right = new_left + new_width
        page_right = float(page.rect.x1) - 1.0
        page_overflow = max(0.0, new_right - page_right)

        # Find the nearest non-selected text to the right that vertically overlaps
        # the original line. This is a geometry-based collision test, not a mere
        # percentage comparison of text lengths.
        y0, y1 = float(op.bbox[1]), float(op.bbox[3])
        nearest_right = page_right
        data = page.get_text("dict", sort=True)
        selected_rect = pymupdf.Rect(op.bbox)
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for sp in line.get("spans", []):
                    bbox = sp.get("bbox")
                    if not bbox or not sp.get("text", "").strip():
                        continue
                    r = pymupdf.Rect(bbox)
                    # Skip the selected source span itself.
                    if abs(r.x0-selected_rect.x0) < 0.2 and abs(r.y0-selected_rect.y0) < 0.2 and abs(r.x1-selected_rect.x1) < 0.2 and abs(r.y1-selected_rect.y1) < 0.2:
                        continue
                    vertical_overlap = min(y1, r.y1) - max(y0, r.y0)
                    if vertical_overlap <= 0.5:
                        continue
                    if r.x0 >= selected_rect.x1 - 0.2:
                        nearest_right = min(nearest_right, float(r.x0) - 0.6)

        right_clearance = nearest_right - new_right
        collision_overlap = max(0.0, -right_clearance)
        if page_overflow > 0.01 or collision_overlap > 0.01:
            status = "overlap"
        elif right_clearance < max(2.0, op.font_size * 0.25):
            status = "tight"
        else:
            status = "safe"

        return SingleLineLayout(
            new_width=float(new_width),
            original_width=float(original_width),
            right_clearance=float(right_clearance),
            collision_overlap=float(collision_overlap),
            page_overflow=float(page_overflow),
            status=status,
        )

    # ---------- Operations / history ----------
    def commit_image(self, op: ImageOperation):
        if not self.is_open or not 0 <= op.page_index < self.page_count:
            raise ValueError("Select a PDF page first.")
        # Replay on a separate document. A failed insert must preserve the
        # current document, undo stack and redo stack.
        updated = self.build_preview_document(None)
        try:
            self._apply_operation(updated, op, len(self.operations))
        except Exception:
            updated.close()
            raise
        self.close()
        self.doc = updated
        self.operations.append(op)
        self.redo_stack.clear()
        self._font_cache.clear()

    def commit(self, op: EditOperation):
        if op.mode == "paragraph":
            layout = self.analyze_paragraph_operation(op)
            if layout.overlap > 0.01:
                raise ValueError(
                    f"Paragraph does not fit safely ({layout.overlap:.1f} pt conflict). "
                    "Resize the paragraph box, reduce line spacing, shorten the text, or reduce the font size."
                )
        self.operations.append(op)
        self.redo_stack.clear()
        self._rebuild_current_document()

    def undo(self) -> bool:
        if not self.operations:
            return False
        self.redo_stack.append(self.operations.pop())
        self._rebuild_current_document()
        return True

    def redo(self) -> bool:
        if not self.redo_stack:
            return False
        self.operations.append(self.redo_stack.pop())
        self._rebuild_current_document()
        return True

    def _rebuild_current_document(self):
        if self.original_bytes is None:
            return
        self.close()
        self.doc = pymupdf.open(stream=self.original_bytes, filetype="pdf")
        for idx, op in enumerate(self.operations):
            self._apply_operation(self.doc, op, idx)
        self._font_cache.clear()

    def build_preview_document(self, preview_op: Optional[EditOperation]) -> pymupdf.Document:
        if self.original_bytes is None:
            raise ValueError("No PDF is open.")
        temp = pymupdf.open(stream=self.original_bytes, filetype="pdf")
        for idx, op in enumerate(self.operations):
            self._apply_operation(temp, op, idx)
        if preview_op is not None:
            self._apply_operation(temp, preview_op, len(self.operations) + 10000)
        return temp

    def _prepare_font(self, page: pymupdf.Page, op: EditOperation, op_index: int) -> str:
        alias = f"QPE{op_index}"
        fontname = "helv"

        # Prefer a matched full system font when available. This keeps normal
        # Unicode copy/search behavior while matching the original family/style.
        # Embedded subset fonts remain the fallback when no system match exists.
        if op.font.system_font_path and Path(op.font.system_font_path).exists():
            try:
                page.insert_font(fontname=alias, fontfile=op.font.system_font_path)
                return alias
            except Exception:
                pass

        if op.font.embedded_bytes and self._embedded_font_supports(op.font.embedded_bytes, op.new_text):
            try:
                page.insert_font(fontname=alias, fontbuffer=op.font.embedded_bytes)
                return alias
            except Exception:
                pass

        return self._base14_font(op.font.bold, op.font.italic, op.font.family)

    def _apply_operation(self, doc: pymupdf.Document, op: EditOperation | ImageOperation, op_index: int):
        page = doc[op.page_index]
        if isinstance(op, ImageOperation):
            frame = pymupdf.Rect(op.bbox)
            if frame.is_empty or not (frame in page.rect):
                raise ValueError("Keep the entire image within the page.")
            rotation = page.rotation
            target = frame * page.derotation_matrix
            # Insert with a neutral page transform, including offset CropBoxes.
            if rotation:
                page.set_rotation(0)
            try:
                page.insert_image(target, stream=op.data, keep_proportion=False,
                                  rotate=rotation, overlay=True)
            finally:
                if rotation:
                    page.set_rotation(rotation)
            return
        rect = pymupdf.Rect(op.bbox)
        # Text-only redaction with no forced white fill preserves colored / shaded
        # document backgrounds and table cells. Minimal padding reduces the chance
        # of touching adjacent glyphs in tightly typeset PDFs.
        redact = pymupdf.Rect(rect.x0 - 0.03, rect.y0 - 0.03, rect.x1 + 0.03, rect.y1 + 0.03)
        page.add_redact_annot(redact, fill=None, cross_out=False)
        page.apply_redactions(images=0, graphics=0, text=0)

        if not op.new_text:
            return

        color = self.pdf_color_to_rgb(op.color)
        fontname = self._prepare_font(page, op, op_index)

        if op.mode == "paragraph":
            layout = self.analyze_paragraph_operation(op)
            for i, line in enumerate(layout.lines):
                if not line:
                    continue
                x = layout.line_x_positions[i] if i < len(layout.line_x_positions) else float(op.origin[0])
                point = pymupdf.Point(
                    float(x),
                    float(op.origin[1]) + i * layout.line_spacing,
                )
                page.insert_text(
                    point,
                    line,
                    fontsize=float(op.font_size),
                    fontname=fontname,
                    color=color,
                    overlay=True,
                )
        else:
            page.insert_text(
                pymupdf.Point(*op.origin),
                op.new_text,
                fontsize=float(op.font_size),
                fontname=fontname,
                color=color,
                overlay=True,
            )

    @staticmethod
    def _embedded_font_supports(font_bytes: bytes, text: str) -> bool:
        try:
            f = pymupdf.Font(fontbuffer=font_bytes)
            return all(ch in "\r\n\t" or ch == " " or f.has_glyph(ord(ch)) != 0 for ch in text)
        except Exception:
            return False

    @staticmethod
    def _base14_font(bold: bool, italic: bool, family: str) -> str:
        fam = (family or "").lower()
        if "times" in fam or "serif" in fam:
            if bold and italic:
                return "tibi"
            if bold:
                return "tibo"
            if italic:
                return "tiit"
            return "tiro"
        if "courier" in fam or "mono" in fam:
            if bold and italic:
                return "cobi"
            if bold:
                return "cobo"
            if italic:
                return "coit"
            return "cour"
        if bold and italic:
            return "hebi"
        if bold:
            return "hebo"
        if italic:
            return "heit"
        return "helv"

    # ---------- Render / metrics / save ----------
    @staticmethod
    def pdf_color_to_rgb(color_value: int) -> tuple[float, float, float]:
        r = (color_value >> 16) & 255
        g = (color_value >> 8) & 255
        b = color_value & 255
        return (r / 255.0, g / 255.0, b / 255.0)

    def render_page(self, page_index: int, zoom: float, preview_op: Optional[EditOperation] = None):
        if preview_op is None:
            if not self.doc:
                raise ValueError("No PDF is open.")
            source = self.doc
            close_after = False
        else:
            source = self.build_preview_document(preview_op)
            close_after = True

        try:
            page = source[page_index]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            return pix
        finally:
            if close_after:
                source.close()

    def estimate_text_width(self, span: TextSpan, text: str, font_size: float) -> tuple[float, float]:
        original_width = max(0.01, span.bbox[2] - span.bbox[0])
        try:
            new_width = self._text_width(span.font, text, font_size)
            return float(new_width), float(original_width)
        except Exception:
            return original_width, original_width

    def save(self, filename: str):
        if not self.doc:
            raise ValueError("No PDF is open.")
        out = Path(filename)
        if out.suffix.lower() != ".pdf":
            out = out.with_suffix(".pdf")
        if self.path and (out.resolve() == self.path.resolve() or
                          (out.exists() and self.path.exists() and out.samefile(self.path))):
            raise ValueError("Choose a different filename to preserve the original PDF.")
        self.doc.save(str(out), garbage=4, deflate=True, clean=True)
        return out
