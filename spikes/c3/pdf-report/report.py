"""Admin PDF report (REQ-56): top 5 authors, most visited massif, total traversals.

``build_report_pdf(data) -> bytes`` is pure: it gets plain data (no DB, no ORM) and returns PDF bytes. In the real module
the RQ job loads the data, calls this function and stores the bytes in ``reports.content``.
Text uses DejaVu Sans so Serbian Latin letters (č ć š đ ž) render; the built-in PDF fonts (Helvetica) do not have đ.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONTS_DIR = Path(__file__).resolve().parent / "fonts"
FONT_REGULAR = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
TOP_AUTHORS_LIMIT = 5

TITLE = "Izveštaj platforme planinarskih staza"
SECTION_TOP_AUTHORS = "Top 5 autora po prosečnoj oceni"
SECTION_MASSIF = "Najposećeniji planinski masiv"
SECTION_TOTAL = "Ukupan broj zabeleženih prelazaka"
EMPTY_TOP_AUTHORS = "Još nema ocenjenih autora."
EMPTY_MASSIF = "Još nema zabeleženih prelazaka."
TIE_NOTE = "Izjednačeno: više masiva ima isti broj prelazaka."
AUTHOR_HEADERS = ("#", "Autor", "Prosečna ocena", "Broj ocena")
MASSIF_HEADERS = ("Masiv", "Broj prelazaka")


@dataclass(frozen=True, slots=True)
class TopAuthor:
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
    top_authors: Sequence[TopAuthor] = ()
    # Every massif tied for the most traversals (empty when there are no logs).
    most_visited_massifs: Sequence[MassifVisits] = ()
    total_traversals: int = 0
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def _register_fonts() -> None:
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in ((FONT_REGULAR, "DejaVuSans.ttf"), (FONT_BOLD, "DejaVuSans-Bold.ttf")):
        if name not in registered:
            path = FONTS_DIR / filename
            if not path.exists():
                raise FileNotFoundError(f"Font not found: {path}. Run fetch_font.py first.")
            pdfmetrics.registerFont(TTFont(name, str(path)))


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName=FONT_BOLD, fontSize=18, leading=22, spaceAfter=4 * mm),
        "meta": ParagraphStyle("meta", fontName=FONT_REGULAR, fontSize=9, textColor=colors.grey, spaceAfter=6 * mm),
        "h2": ParagraphStyle("h2", fontName=FONT_BOLD, fontSize=13, leading=16, spaceBefore=4 * mm, spaceAfter=2 * mm),
        "body": ParagraphStyle("body", fontName=FONT_REGULAR, fontSize=11, leading=14),
    }


def _table(rows: list[tuple[str, ...]]) -> Table:
    table = Table(rows, hAlign="LEFT")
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


def _top_authors_section(data: ReportData, styles: dict[str, ParagraphStyle]) -> list:
    flow: list = [Paragraph(SECTION_TOP_AUTHORS, styles["h2"])]
    authors = list(data.top_authors)[:TOP_AUTHORS_LIMIT]
    if not authors:
        return [*flow, Paragraph(EMPTY_TOP_AUTHORS, styles["body"])]
    rows = [AUTHOR_HEADERS] + [
        (str(rank), f"{a.first_name} {a.last_name}", f"{a.avg_rating:.2f}", str(a.rating_count))
        for rank, a in enumerate(authors, start=1)
    ]
    return [*flow, _table(rows)]


def _massif_section(data: ReportData, styles: dict[str, ParagraphStyle]) -> list:
    flow: list = [Paragraph(SECTION_MASSIF, styles["h2"])]
    massifs = sorted(data.most_visited_massifs, key=lambda m: m.name)
    if not massifs:
        return [*flow, Paragraph(EMPTY_MASSIF, styles["body"])]
    flow.append(_table([MASSIF_HEADERS] + [(m.name, str(m.traversal_count)) for m in massifs]))
    if len(massifs) > 1:
        flow += [Spacer(1, 2 * mm), Paragraph(TIE_NOTE, styles["body"])]
    return flow


def build_report_pdf(data: ReportData) -> bytes:
    """Render the admin report. Empty data gives messages in each section, never an exception."""
    if data.total_traversals < 0:
        raise ValueError("total_traversals must not be negative")
    _register_fonts()
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title=TITLE,
        author="DRS-Tim12",
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        # Start the canvas in DejaVu too; otherwise ReportLab puts its default Helvetica into the page resources.
        initialFontName=FONT_REGULAR,
    )
    generated = data.generated_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    story = [
        Paragraph(TITLE, styles["title"]),
        Paragraph(f"Generisano: {generated}", styles["meta"]),
        *_top_authors_section(data, styles),
        *_massif_section(data, styles),
        Paragraph(SECTION_TOTAL, styles["h2"]),
        Paragraph(str(data.total_traversals), styles["body"]),
    ]
    doc.build(story)
    return buffer.getvalue()
