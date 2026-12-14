"""Admin PDF report (REQ-56): top 5 authors, the most visited massif and the total number of traversals.

``build_report_pdf(data, font_dir) -> bytes`` is pure: plain data in, PDF bytes out (no database, no Flask, no Redis).
The RQ job (T-1.2) loads the data, calls this function and stores the bytes in ``reports.content``.
Text uses DejaVu Sans because the built-in PDF fonts (Helvetica) have no ``đ``. Labels are Serbian (user-facing text);
identifiers stay English (decision D-02).
"""

import io
import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# DejaVu Sans 2.37 shipped with the module (LICENSE next to it).
# The production path comes from config PDF_FONT_PATH (C4).
BUNDLED_FONT_DIR: Final = Path(__file__).resolve().parent / "fonts"
FONT_REGULAR: Final = "DejaVuSans"
FONT_BOLD: Final = "DejaVuSans-Bold"
FONT_FILES: Final = {FONT_REGULAR: "DejaVuSans.ttf", FONT_BOLD: "DejaVuSans-Bold.ttf"}
TOP_AUTHORS_LIMIT: Final = 5

DOCUMENT_AUTHOR: Final = "DRS-Tim12"
TITLE: Final = "Izveštaj platforme planinarskih staza"
GENERATED_LABEL: Final = "Generisano"
SECTION_TOP_AUTHORS: Final = f"Top {TOP_AUTHORS_LIMIT} autora po prosečnoj oceni"
SECTION_MASSIF: Final = "Najposećeniji planinski masiv"
SECTION_TOTAL: Final = "Ukupan broj zabeleženih prelazaka"
EMPTY_TOP_AUTHORS: Final = "Još nema ocenjenih autora."
EMPTY_MASSIF: Final = "Još nema zabeleženih prelazaka."
TIE_NOTE: Final = "Izjednačeno: više masiva ima isti broj prelazaka."
AUTHOR_HEADERS: Final = ("#", "Autor", "Prosečna ocena", "Broj ocena")
MASSIF_HEADERS: Final = ("Masiv", "Broj prelazaka")
# Column widths in mm; the page has 170 mm between the margins. Name columns wrap long names.
AUTHOR_COL_WIDTHS_MM: Final = (10, 90, 35, 35)
MASSIF_COL_WIDTHS_MM: Final = (120, 50)
MIN_RATING: Final = 1.0
MAX_RATING: Final = 5.0

# Serbian Latin alphabet order for the letters that code-point order gets wrong (č ć after c, đ after d, ...).
_SERBIAN_ORDER: Final = "abcčćdđefghijklmnoprsštuvzž"
_SERBIAN_RANK: Final = {letter: rank for rank, letter in enumerate(_SERBIAN_ORDER)}


@dataclass(frozen=True, slots=True)
class ReportAuthor:
    """One row of the top authors list, as returned by C2's ``get_top_authors`` (already ordered, decision O2)."""

    first_name: str
    last_name: str
    avg_rating: float
    rating_count: int


@dataclass(frozen=True, slots=True)
class MassifVisits:
    name: str
    traversal_count: int


@dataclass(frozen=True, slots=True)
class ReportData:
    top_authors: Sequence[ReportAuthor] = ()
    # Every massif tied for the most traversals (empty when there are no logs); all have the same traversal_count.
    most_visited_massifs: Sequence[MassifVisits] = ()
    total_traversals: int = 0
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _is_count(value: Any, *, minimum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _validate(data: ReportData) -> None:
    if not _is_count(data.total_traversals, minimum=0):
        raise ValueError("total_traversals must be a non-negative integer")
    if data.generated_at.tzinfo is None or data.generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    for author in data.top_authors:
        # Authors without ratings are not in the top list (decision O2).
        if not _is_count(author.rating_count, minimum=1):
            raise ValueError("rating_count must be a positive integer")
        rating = author.avg_rating
        if isinstance(rating, bool) or not isinstance(rating, int | float) or not math.isfinite(rating):
            raise ValueError("avg_rating must be a finite number")
        if not MIN_RATING <= rating <= MAX_RATING:
            raise ValueError(f"avg_rating must be between {MIN_RATING} and {MAX_RATING}")
    counts = {massif.traversal_count for massif in data.most_visited_massifs}
    if len(counts) > 1:
        raise ValueError("most_visited_massifs must all have the same traversal_count")
    if not all(_is_count(count, minimum=1) for count in counts):
        raise ValueError("traversal_count must be a positive integer (a massif without logs is not listed)")
    if counts and next(iter(counts)) > data.total_traversals:
        raise ValueError("traversal_count of a massif must not exceed total_traversals")


def _register_fonts(font_dir: Path) -> None:
    """Register DejaVu Sans regular and bold from ``font_dir``.

    The files are checked on every call so a wrong path always fails loudly. ReportLab keeps fonts in a process-wide
    registry by name, so the first registration in a process wins (every caller passes the same configured path).
    """
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in FONT_FILES.items():
        path = font_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Font file not found: {path}")
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(path)))


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName=FONT_BOLD, fontSize=18, leading=22, spaceAfter=4 * mm),
        "meta": ParagraphStyle("meta", fontName=FONT_REGULAR, fontSize=9, textColor=colors.grey, spaceAfter=6 * mm),
        "h2": ParagraphStyle("h2", fontName=FONT_BOLD, fontSize=13, leading=16, spaceBefore=4 * mm, spaceAfter=2 * mm),
        "body": ParagraphStyle("body", fontName=FONT_REGULAR, fontSize=11, leading=14),
        "cell": ParagraphStyle("cell", fontName=FONT_REGULAR, fontSize=10, leading=12),
    }


def _cell(text: str, styles: dict[str, ParagraphStyle]) -> Paragraph:
    """A table cell that wraps. The text is escaped, so names with "<" or "&" are printed as they are."""
    return Paragraph(escape(text), styles["cell"])


def _table(rows: Sequence[Sequence[str | Paragraph]], col_widths_mm: Sequence[float]) -> Table:
    table = Table([list(row) for row in rows], colWidths=[width * mm for width in col_widths_mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), FONT_REGULAR),
                ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef3")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa7b1")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def serbian_sort_key(text: str) -> tuple[tuple[int, str], ...]:
    """Sort key for Serbian Latin text: case-insensitive, with č ć đ š ž in their alphabet positions.

    Letters outside the Serbian alphabet keep code-point order after the alphabet. Digraphs (dž, lj, nj) are treated as
    two letters, which only differs from the dictionary order in rare cases.
    """
    normalized = unicodedata.normalize("NFC", text).casefold()
    return tuple(
        (_SERBIAN_RANK[char], char) if char in _SERBIAN_RANK else (len(_SERBIAN_RANK), char) for char in normalized
    )


def _top_authors_section(data: ReportData, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    flow: list[Flowable] = [Paragraph(SECTION_TOP_AUTHORS, styles["h2"])]
    authors = list(data.top_authors)[:TOP_AUTHORS_LIMIT]
    if not authors:
        return [*flow, Paragraph(EMPTY_TOP_AUTHORS, styles["body"])]
    rows: list[Sequence[str | Paragraph]] = [AUTHOR_HEADERS]
    rows += [
        (
            str(rank),
            _cell(f"{author.first_name} {author.last_name}", styles),
            f"{author.avg_rating:.2f}",
            str(author.rating_count),
        )
        for rank, author in enumerate(authors, start=1)
    ]
    return [*flow, _table(rows, AUTHOR_COL_WIDTHS_MM)]


def _massif_section(data: ReportData, styles: dict[str, ParagraphStyle]) -> list[Flowable]:
    flow: list[Flowable] = [Paragraph(SECTION_MASSIF, styles["h2"])]
    massifs = sorted(data.most_visited_massifs, key=lambda massif: (serbian_sort_key(massif.name), massif.name))
    if not massifs:
        return [*flow, Paragraph(EMPTY_MASSIF, styles["body"])]
    rows: list[Sequence[str | Paragraph]] = [MASSIF_HEADERS]
    rows += [(_cell(massif.name, styles), str(massif.traversal_count)) for massif in massifs]
    flow.append(_table(rows, MASSIF_COL_WIDTHS_MM))
    if len(massifs) > 1:
        flow += [Spacer(1, 2 * mm), Paragraph(TIE_NOTE, styles["body"])]
    return flow


def build_report_pdf(data: ReportData, font_dir: str | Path) -> bytes:
    """Render the admin report as PDF bytes.

    Args:
        data: report content. ``top_authors`` is printed in the given order, at most 5 rows; tied massifs are listed
            alphabetically with a tie note.
        font_dir: directory with ``DejaVuSans.ttf`` and ``DejaVuSans-Bold.ttf`` (config ``PDF_FONT_PATH``, C4).

    Returns:
        The PDF document. Empty data gives a message in each section and a total of 0, never an exception.
        The generation time is printed in UTC. Characters DejaVu Sans has no glyph for (e.g. emoji, CJK) are dropped.

    Raises:
        ValueError: inconsistent data (counts that are not integers or out of range, rating outside 1–5, naive
            ``generated_at``, unequal tied counts, a massif count above the total).
        FileNotFoundError: a font file is missing in ``font_dir``.
    """
    _validate(data)
    _register_fonts(Path(font_dir))
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=TITLE,
        author=DOCUMENT_AUTHOR,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        # Start the canvas in DejaVu too; otherwise ReportLab puts its default Helvetica into the page resources.
        initialFontName=FONT_REGULAR,
    )
    generated = data.generated_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    story: list[Flowable] = [
        Paragraph(TITLE, styles["title"]),
        Paragraph(f"{GENERATED_LABEL}: {generated}", styles["meta"]),
        *_top_authors_section(data, styles),
        *_massif_section(data, styles),
        Paragraph(SECTION_TOTAL, styles["h2"]),
        Paragraph(str(data.total_traversals), styles["body"]),
    ]
    doc.build(story)
    return buffer.getvalue()
