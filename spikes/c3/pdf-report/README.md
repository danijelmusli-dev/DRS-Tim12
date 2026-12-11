# Spike: PDF report with ReportLab + DejaVu Sans (NOT FOR MERGE)

`report.py` has `build_report_pdf(data: ReportData) -> bytes` (REQ-56): top 5 authors by average rating, the most
visited massif (every tied massif is listed, alphabetically), total number of traversals. Empty data → a message in each
section, never an exception. Text uses DejaVu Sans (TTF, embedded as a subset), because the built-in PDF fonts have no `đ`.

Tests (`test_report.py`) extract the text with pypdf and check that every one of `č ć š đ ž` is in the PDF, that the only
embedded font is DejaVu Sans, that only 5 authors are printed, empty data, ties.

```bash
cd spikes/c3/pdf-report
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python fetch_font.py       # downloads DejaVu Sans 2.37 from the official GitHub release into fonts/
.venv/Scripts/python -m pytest -v
.venv/Scripts/python make_sample.py      # writes out/sample-report.pdf and out/sample-report-empty.pdf
```

Findings for the real module (`engine/app/reports/`):

- The font file must be in the Docker image (C4): either Debian `fonts-dejavu-core`
  (`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`) or a vendored TTF; path via config `PDF_FONT_PATH`.
- `build_report_pdf` stays pure (data in, bytes out); the RQ job loads data, calls it, stores bytes in `reports.content`.
- The report labels are in Serbian (user-facing text); code and identifiers stay in English (decision D-02).
