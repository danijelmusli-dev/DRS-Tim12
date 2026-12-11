"""Write two sample PDFs to ./out/: one with data, one with empty data."""

from __future__ import annotations

from pathlib import Path

from report import MassifVisits, ReportData, TopAuthor, build_report_pdf

OUT_DIR = Path(__file__).resolve().parent / "out"

SAMPLE = ReportData(
    top_authors=[
        TopAuthor("Đorđe", "Šćekić", 4.86, 21),
        TopAuthor("Čedomir", "Žižić", 4.75, 12),
        TopAuthor("Ljiljana", "Đukić", 4.75, 8),
        TopAuthor("Milica", "Petrović", 4.40, 15),
        TopAuthor("Nikša", "Ćosić", 4.10, 10),
    ],
    most_visited_massifs=[MassifVisits("Šar-planina", 18), MassifVisits("Kopaonik", 18)],
    total_traversals=47,
)


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    for name, data in (("sample-report.pdf", SAMPLE), ("sample-report-empty.pdf", ReportData())):
        path = OUT_DIR / name
        path.write_bytes(build_report_pdf(data))
        print(path)


if __name__ == "__main__":
    main()
