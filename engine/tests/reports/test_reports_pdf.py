"""Admin PDF report (REQ-56, api/reports.md "Report content")."""

import io
import math
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pypdf import PageObject, PdfReader
from pypdf.generic import DictionaryObject
from reportlab.lib.units import mm
from reportlab.platypus import Table

from app.reports.pdf import (
    BUNDLED_FONT_DIR,
    EMPTY_MASSIF,
    EMPTY_TOP_AUTHORS,
    SECTION_TOP_AUTHORS,
    TIE_NOTE,
    MassifVisits,
    ReportAuthor,
    ReportData,
    _massif_section,
    _styles,
    _top_authors_section,
    build_report_pdf,
    serbian_sort_key,
)

SERBIAN_LETTERS = ["č", "ć", "š", "đ", "ž", "Č", "Ć", "Š", "Đ", "Ž"]
GENERATED_AT = datetime(2026, 12, 10, 13, 0, tzinfo=UTC)


def _text(pdf: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf))
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    return unicodedata.normalize("NFC", raw)


def _page_fonts(page: PageObject) -> list[DictionaryObject]:
    resources = page["/Resources"].get_object()
    assert isinstance(resources, DictionaryObject)
    fonts = resources["/Font"].get_object()
    assert isinstance(fonts, DictionaryObject)
    result = [ref.get_object() for ref in fonts.values()]
    assert all(isinstance(font, DictionaryObject) for font in result)
    return result


def _font_names(pdf: bytes) -> set[str]:
    reader = PdfReader(io.BytesIO(pdf))
    return {str(font["/BaseFont"]) for page in reader.pages for font in _page_fonts(page)}


def _font_files_embedded(pdf: bytes) -> bool:
    reader = PdfReader(io.BytesIO(pdf))
    for page in reader.pages:
        for font in _page_fonts(page):
            descriptor = font.get("/FontDescriptor")
            if descriptor is None or "/FontFile2" not in descriptor.get_object():
                return False
    return True


def _build(data: ReportData) -> bytes:
    return build_report_pdf(data, BUNDLED_FONT_DIR)


@pytest.fixture
def full_data() -> ReportData:
    return ReportData(
        top_authors=[
            ReportAuthor("Đorđe", "Šćekić", 4.86, 21),
            ReportAuthor("Čedomir", "Žižić", 4.75, 12),
            ReportAuthor("Ana", "A", 4.5, 3),
            ReportAuthor("Bora", "B", 4.4, 3),
            ReportAuthor("Ceca", "C", 4.3, 3),
            ReportAuthor("Šesti", "Autor", 4.2, 3),
        ],
        most_visited_massifs=[MassifVisits("Šar-planina", 18)],
        total_traversals=47,
        generated_at=GENERATED_AT,
    )


def test_returns_pdf_bytes(full_data: ReportData) -> None:
    pdf = _build(full_data)
    assert pdf.startswith(b"%PDF-")
    assert len(PdfReader(io.BytesIO(pdf)).pages) >= 1


def test_font_dir_may_be_a_string(full_data: ReportData) -> None:
    assert build_report_pdf(full_data, str(BUNDLED_FONT_DIR)).startswith(b"%PDF-")


@pytest.mark.parametrize("letter", SERBIAN_LETTERS)
def test_pdf_contains_serbian_letter(letter: str) -> None:
    data = ReportData(
        top_authors=[ReportAuthor("Čćšđž", "ČĆŠĐŽ", 5.0, 1)],
        most_visited_massifs=[MassifVisits("Đerdap", 1)],
        total_traversals=1,
        generated_at=GENERATED_AT,
    )
    assert letter in _text(_build(data))


def test_labels_keep_serbian_letters_with_empty_data() -> None:
    text = _text(_build(ReportData()))
    assert "Izveštaj" in text
    assert "zabeleženih" in text
    assert "prosečnoj" in text


def test_only_dejavu_fonts_are_used_and_embedded(full_data: ReportData) -> None:
    pdf = _build(full_data)
    names = _font_names(pdf)
    assert names, "no fonts found"
    assert all("DejaVuSans" in name for name in names), names
    assert any(name.endswith("DejaVuSans-Bold") for name in names), names
    assert _font_files_embedded(pdf)


def test_sections_present(full_data: ReportData) -> None:
    text = _text(_build(full_data))
    assert "Đorđe Šćekić" in text
    assert "4.86" in text
    assert "Šar-planina" in text
    assert "47" in text
    assert "2026-12-10 13:00 UTC" in text
    assert TIE_NOTE not in text


def test_only_top_five_authors_are_printed_in_given_order(full_data: ReportData) -> None:
    text = _text(_build(full_data))
    assert "Ceca C" in text
    assert "Šesti Autor" not in text
    assert text.index("Đorđe Šćekić") < text.index("Čedomir Žižić") < text.index("Ceca C")


def test_empty_data_gives_messages_not_error() -> None:
    text = _text(_build(ReportData()))
    assert EMPTY_TOP_AUTHORS in text
    assert EMPTY_MASSIF in text
    assert text.rstrip().endswith("0")


def test_tied_massifs_are_all_listed_alphabetically_with_note() -> None:
    data = ReportData(
        most_visited_massifs=[MassifVisits("Tara", 5), MassifVisits("Kopaonik", 5), MassifVisits("Šar-planina", 5)],
        total_traversals=15,
    )
    text = _text(_build(data))
    # Serbian alphabet: K < S < Š < T (code-point order would put Š after T).
    assert text.index("Kopaonik") < text.index("Šar-planina") < text.index("Tara")
    assert TIE_NOTE in text


def test_rating_boundaries_accepted() -> None:
    data = ReportData(top_authors=[ReportAuthor("A", "B", 1.0, 1), ReportAuthor("C", "D", 5, 1)])
    assert _build(data).startswith(b"%PDF-")


def test_names_with_markup_characters_are_printed_verbatim() -> None:
    data = ReportData(
        top_authors=[ReportAuthor("<b>Ana</b>", "& Co", 4.0, 2)],
        most_visited_massifs=[MassifVisits("Rtanj <i>", 1)],
        total_traversals=1,
    )
    text = _text(_build(data))
    assert "<b>Ana</b> & Co" in text
    assert "Rtanj <i>" in text


def test_long_author_list_and_long_names_do_not_fail() -> None:
    authors = [ReportAuthor("Ime" * 30, "Prezime" * 30, 5.0, 1000) for _ in range(50)]
    assert _build(ReportData(top_authors=authors, total_traversals=10**9)).startswith(b"%PDF-")


def test_long_names_wrap_inside_the_page_width() -> None:
    available_width = 170 * mm  # A4 width minus 2 x 20 mm margins
    data = ReportData(
        top_authors=[ReportAuthor("Ime " * 30, "Prezime " * 30, 5.0, 1)],
        most_visited_massifs=[MassifVisits("Masiv " * 40, 1)],
        total_traversals=1,
    )
    _build(data)  # registers the fonts used by the flowables below
    styles = _styles()
    tables = [
        flowable
        for flowable in [*_top_authors_section(data, styles), *_massif_section(data, styles)]
        if isinstance(flowable, Table)
    ]
    assert len(tables) == 2
    for table in tables:
        width, height = table.wrap(available_width, 10_000)
        assert width <= available_width
        # Header + one row of a single line is about 40 pt; a wrapped name makes the row several lines high.
        assert height > 60


def test_section_title_uses_limit() -> None:
    assert SECTION_TOP_AUTHORS.startswith("Top 5 ")


@pytest.mark.parametrize(
    "data",
    [
        ReportData(total_traversals=-1),
        ReportData(total_traversals=True),
        ReportData(generated_at=datetime(2026, 12, 10, 13, 0)),
        ReportData(top_authors=[ReportAuthor("A", "B", math.nan, 1)]),
        ReportData(top_authors=[ReportAuthor("A", "B", math.inf, 1)]),
        ReportData(top_authors=[ReportAuthor("A", "B", 0.99, 1)]),
        ReportData(top_authors=[ReportAuthor("A", "B", 7.0, 1)]),
        ReportData(top_authors=[ReportAuthor("A", "B", "4.5", 1)]),  # type: ignore[arg-type]
        ReportData(top_authors=[ReportAuthor("A", "B", 4.0, -1)]),
        ReportData(top_authors=[ReportAuthor("A", "B", 4.0, 0)]),
        ReportData(most_visited_massifs=[MassifVisits("Tara", 5), MassifVisits("Kopaonik", 4)], total_traversals=9),
        ReportData(most_visited_massifs=[MassifVisits("Tara", -1)]),
        ReportData(most_visited_massifs=[MassifVisits("Tara", 0)]),
        ReportData(most_visited_massifs=[MassifVisits("Tara", 6)], total_traversals=5),
    ],
    ids=[
        "negative-total",
        "bool-total",
        "naive-generated-at",
        "nan-rating",
        "inf-rating",
        "rating-below-1",
        "rating-above-5",
        "string-rating",
        "negative-rating-count",
        "zero-rating-count",
        "unequal-tie",
        "negative-massif-count",
        "zero-massif-count",
        "massif-count-above-total",
    ],
)
def test_inconsistent_data_is_rejected(data: ReportData) -> None:
    with pytest.raises(ValueError, match=r"must"):
        _build(data)


def test_missing_font_dir_raises(tmp_path: Path, full_data: ReportData) -> None:
    with pytest.raises(FileNotFoundError):
        build_report_pdf(full_data, tmp_path / "missing")


def test_missing_bold_font_raises_even_after_fonts_are_registered(tmp_path: Path, full_data: ReportData) -> None:
    _build(full_data)  # registers both fonts in the process-wide registry
    (tmp_path / "DejaVuSans.ttf").write_bytes((BUNDLED_FONT_DIR / "DejaVuSans.ttf").read_bytes())
    with pytest.raises(FileNotFoundError, match=r"DejaVuSans-Bold\.ttf"):
        build_report_pdf(full_data, tmp_path)


def test_bundled_font_and_license_are_present() -> None:
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "LICENSE"):
        assert (BUNDLED_FONT_DIR / name).is_file(), name
    assert "Bitstream" in (BUNDLED_FONT_DIR / "LICENSE").read_text(encoding="utf-8")


def test_serbian_sort_key_orders_alphabet() -> None:
    words = ["Žabljak", "Zlatibor", "Đerdap", "Dinara", "Čemerno", "Ćava", "Cer", "šara", "Sokolovica", "Avala"]
    assert sorted(words, key=serbian_sort_key) == [
        "Avala",
        "Cer",
        "Čemerno",
        "Ćava",
        "Dinara",
        "Đerdap",
        "Sokolovica",
        "šara",
        "Zlatibor",
        "Žabljak",
    ]


def test_serbian_sort_key_handles_decomposed_letters() -> None:
    decomposed = unicodedata.normalize("NFD", "Šar")
    assert serbian_sort_key(decomposed) == serbian_sort_key("Šar")
