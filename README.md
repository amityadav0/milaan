# Milaan

Evidence-linked consistency review for National Highway Detailed Project Reports (DPRs).
Prototype for NHAI Innovation Hackathon 8.0.

A DPR describes one road many times: in the technical schedules, the main report, the cost estimate,
the drawings and the presentation placed before the appraisal committee. Milaan reads the tables of a
DPR, matches every structure across documents by type, chainage and span, and lists each disagreement
as an observation for the reviewing officer.

- Every observation shows the value in each document, the page or sheet row it came from, an image of
  the source line, a severity, a suggested action and, where the estimate allows, an indicative rupee impact.
- No language model reads or produces a number. Reading and checking are deterministic. It runs offline.
- Differences that are not errors (span notation, skew against square span, counts that include
  retained structures) are recognised and explained instead of being raised.

## Run

    pip install -r requirements.txt        # pdftotext (poppler-utils) must also be installed
    python -m milaan <DPR folder> [output folder]

Point it at the folder holding the DPR. Documents are recognised by name and content, in any
sub-folder: Schedule A, Schedule B, the main report, the TCS schedule (PDF), the cost estimate
(Excel) and the appraisal presentation (PowerPoint). Whatever is missing is reported and the checks
that need it are skipped.

Options: `--project "title"`, `--bench N` (seeded-error trials, 0 to skip), `--no-images`,
`--previous findings.json` (compare with the review of the earlier revision: each observation is
marked new or still open, and those the consultant has closed are listed).

For people who will not use a command line:

    python -m milaan serve

opens a local page (127.0.0.1 only) where a DPR is uploaded as a zip or picked as a folder, and past
reviews are listed. Nothing leaves the computer.

Outputs:

- `review.html`: the review page. Summary, structures along the chainage, filterable observations
  with evidence, officer decisions (kept in the browser, exported as CSV), a structure register and
  the accuracy figures. Prints to PDF.
- `observations.xlsx`: summary, observation sheet and the matched structure register.
- `findings.json`: the same as data.

## Checks

| Check | What it tests |
| --- | --- |
| Span / length mismatch | Total structure length differs between documents |
| Span arrangement | Same total length, different number of spans |
| Explained difference | A difference accounted for by skew against square span |
| Structure missing | Listed in some documents, absent from another that lists that type |
| Chainage drift | The same structure at different design chainages |
| Skew angle, classification | Skew differs; new construction against reconstruction |
| Count contradiction | Summary counts against each other and against itemised rows, like with like |
| Cost transcription | Cost lines quoted in the report or presentation against the workbook |
| Typed-in amount, hidden sheets | Cost summary lines that are not formulas; hidden workbook sheets |
| TCS schedule | Gaps, overlaps, arithmetic; Schedule B against the standalone TCS schedule |
| Placement logic | An underpass or flyover in a stretch not assigned an approach cross-section |
| Leftover content | Chainages or sheets carried over from another project |
| Cross-section quantity | Length of each TCS type in Schedule B against the estimate's lane-configuration sheet |
| Junctions | Major junctions, minor intersections and junctions below grade separators across documents; a junction scheduled twice |
| Within one document | A junction below a grade separator with no structure at that chainage; a vertical clearance unlike the rest of its type |
| Table numbering | Serial numbers missing from a table; nothing is then reported as missing from that table |
| Stretch against TCS schedule | Any Schedule B table that gives a stretch and names its cross-section (service roads, drains, pavement) against the TCS schedule |
| Stretch length | In those tables, the length stated in a row against its From and To chainages |
| Existing inventory | Existing bridges and culverts: Schedule A's table against its own summary, the report and the presentation |
| Existing structures unaccounted | Existing structures against those retained, widened or reconstructed in the improvement table |
| New / reconstruction split | The report's split against Schedule B's tables |

The review page also lists what was checked and agrees.

Structures covered: flyovers, major and minor bridges, vehicular, light vehicular and pedestrian
underpasses, foot over bridges, box and pipe culverts, junctions.

## Tests

    pip install pytest
    python -m pytest tests

The unit tests build their own inputs. The sample DPR supplied for the hackathon is confidential and
is not in this repository; to run the end-to-end tests against it, set `MILAAN_SAMPLE` to its folder.

## Layout

    milaan/core.py       facts with provenance; chainage and span normalisation
    milaan/sources.py    readers: Schedule B, main report, cost workbook, presentation, TCS schedule
    milaan/pipeline.py   document discovery and loading
    milaan/engine.py     matching along chainage, checks, conventions, rupee impact
    milaan/bench.py      seeded-error benchmark
    milaan/evidence.py   source-line image strips from PDF pages
    milaan/report.py     review page, Excel workbook, JSON
    milaan/cli.py        command line
    milaan/serve.py      local web page (standard library only)

## Limits

Service roads, drains and walls are not reconciled item by item. Drawings, Schedules C and
D and the traffic and pavement reports are not read. No IRC or MoRTH clause is cited and code
compliance is not checked. The table readers follow the layout of the DPR they were developed on;
the review page lists exactly which tables were read and how many rows each yielded.
