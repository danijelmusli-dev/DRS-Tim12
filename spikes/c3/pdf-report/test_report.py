import io
import unicodedata

import pytest
from pypdf import PdfReader

from report import (
    EMPTY_MASSIF,
    EMPTY_TOP_AUTHORS,
    TIE_NOTE,
    MassifVisits,
    ReportData,
    TopAuthor,
    build_report_pdf,
)

SERBIAN_LETTERS = ["č", "ć", "š", "đ", "ž"]


def _text(pdf: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf))
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    return unicodedata.normalize("NFC", raw)


def _font_names(pdf: bytes) -> set[str]:
    reader = PdfReader(io.BytesIO(pdf))
    names: set[str] = set()
    for page in reader.pages:
        fonts = page["/Resources"]["/Font"]
        for ref in fonts.values():
            names.add(str(ref.get_object()["/BaseFont"]))
    return names


@pytest.fixture
def full_data() -> ReportData:
    return ReportData(
        top_authors=[
            TopAuthor("Đorđe", "Šćekić", 4.86, 21),
            TopAuthor("Čedomir", "Žižić", 4.75, 12),
            TopAuthor("Ana", "A", 4.5, 3),
            TopAuthor("Bora", "B", 4.4, 3),
            TopAuthor("Ceca", "C", 4.3, 3),
            TopAuthor("Šesti", "Autor", 4.2, 3),
        ],
        most_visited_massifs=[MassifVisits("Šar-planina", 18)],
        total_traversals=47,
    )


def test_returns_pdf_bytes(full_data):
    pdf = build_report_pdf(full_data)
    assert pdf.startswith(b"%PDF-")
    assert len(PdfReader(io.BytesIO(pdf)).pages) >= 1


@pytest.mark.parametrize("letter", SERBIAN_LETTERS)
def test_pdf_contains_serbian_letter(full_data, letter):
    assert letter in _text(build_report_pdf(full_data))


def test_pdf_contains_serbian_letters_from_labels_even_when_empty():
    # Labels alone ("Izveštaj", "Prosečna", "Još", "Izjednačeno") must survive with an empty dataset too.
    text = _text(build_report_pdf(ReportData()))
    assert "Izveštaj" in text and "zabeleženih" in text


def test_font_is_embedded_dejavu(full_data):
    names = _font_names(build_report_pdf(full_data))
    assert names, "no fonts found"
    assert all("DejaVuSans" in name for name in names), names


def test_sections_present(full_data):
    text = _text(build_report_pdf(full_data))
    assert "Đorđe Šćekić" in text
    assert "Šar-planina" in text
    assert "47" in text


def test_only_top_five_authors_are_printed(full_data):
    text = _text(build_report_pdf(full_data))
    assert "Ceca C" in text
    assert "Šesti Autor" not in text


def test_empty_data_gives_messages_not_error():
    text = _text(build_report_pdf(ReportData()))
    assert EMPTY_TOP_AUTHORS in text
    assert EMPTY_MASSIF in text
    assert "0" in text


def test_tied_massifs_are_all_listed_alphabetically():
    data = ReportData(most_visited_massifs=[MassifVisits("Tara", 5), MassifVisits("Kopaonik", 5)], total_traversals=10)
    text = _text(build_report_pdf(data))
    assert text.index("Kopaonik") < text.index("Tara")
    assert TIE_NOTE in text


def test_negative_total_is_rejected():
    with pytest.raises(ValueError):
        build_report_pdf(ReportData(total_traversals=-1))
