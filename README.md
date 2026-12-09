# Milaan

Evidence-linked consistency review for National Highway Detailed Project Reports (DPRs).
Prototype for NHAI Innovation Hackathon 8.0.

Milaan reads the tables of a DPR, matches each structure across documents by type, chainage and span,
and lists every disagreement as an observation with its source page, the value in each document,
a severity, a suggested action and, where the estimate allows, an indicative rupee impact.
No language model reads or produces a number. It runs offline.

## Run

    pip install -r requirements.txt        # pdftotext (poppler-utils) must also be installed
    python run.py <DPR folder> <output folder>

The DPR folder is the extracted sample set, with its sub-folders unchanged
(`Technical Schedules (PDF Files)`, `Reports`, `PATSC Documents`, `Typical Cross Sections`).
The sample DPR is confidential and is not part of this repository.

Outputs:

- `review.html`: the review page (open in a browser; decisions are kept in the browser and export as CSV)
- `observations.xlsx`: observation sheet for the consultant
- `findings.json`: the same observations as data


## Layout

    milaan/core.py       data model: facts with provenance, chainage and span normalisation
    milaan/sources.py    readers for Schedule B, main report, cost workbook, presentation, TCS schedule
    milaan/pipeline.py   file locations and loading
    milaan/engine.py     matching along chainage, checks, conventions, rupee impact
    milaan/bench.py      seeded-error benchmark
    milaan/evidence.py   source-line image strips from PDF pages
    milaan/report.py     review page, Excel sheet, JSON
    milaan/template.html review page template

## Limits

See section 8 of the technical documentation. In short: structures, cross-sections, counts and cost
abstracts are covered; culverts, drawings and code compliance are not; table readers are written
against the sample DPR's layout.
