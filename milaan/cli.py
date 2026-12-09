"""Command line: python -m milaan <DPR folder> [output folder]"""
import argparse, collections, os, re, sys
from .pipeline import load, SA
from .engine import run_checks, PRECEDENCE
from . import bench, report
from .core import inr, pdf_pages
from .sources import SB

LIMITS = [
    "Reads Schedule B, the main report, the cost workbook, the presentation and the TCS schedule. Schedules C and D, the traffic and pavement reports, the drawings and the alignment file are not checked; Schedule A is read only for the project limits.",
    "Junctions, service roads, drains and retaining walls are not reconciled item by item.",
    "Rupee figures are indicative: they scale the workbook's own amount for a structure and ignore substructure, approaches and walls.",
    "The order of authority between documents is an assumption and should be confirmed by the Authority.",
    "The span-convention explanation (square against skew span) is arithmetic; a bridge engineer should confirm it before it is relied on.",
    "No IRC or MoRTH clause is cited, because none has been verified against the code text. Code-compliance checks are future work.",
    "Table readers follow the layout of the DPR they were developed on. On another consultant's layout some tables may not be recognised; the 'tables read' list shows exactly what was read."]

def project_name(L, folder):
    """Project title as the schedules print it in their page footer; else the folder name."""
    path = L["files"].get(SB)
    if path:
        text = re.sub(r"\s+", " ", " ".join(" ".join(pg) for pg in pdf_pages(path, L["cache"])[:6]))
        text = re.sub(r"\(Design Ch\.[^)]*\)", "", text)
        text = re.sub(r"(?<=[a-z)]) \d{1,3} (?=to |of )", " ", text)          # page number caught between footer lines
        c = re.findall(r"((?:Up-?gradation|Construction|Development|Widening|Four[- ]laning|Six[- ]laning) of [^.]{10,200}? of NH[-\s]?\d+\w*[^.]{0,70}?State of [A-Z]\w+(?: Pradesh| Nadu| Bengal)?)", text)
        if c: return re.sub(r"\s+", " ", min(c, key=len)).strip()
    return os.path.basename(os.path.abspath(folder))

def main(argv=None):
    ap = argparse.ArgumentParser(prog="milaan", description="Evidence-linked consistency review of a highway DPR.")
    ap.add_argument("folder", help="folder holding the DPR documents (sub-folders are searched)")
    ap.add_argument("out", nargs="?", default="milaan-out", help="output folder (default: milaan-out)")
    ap.add_argument("--project", help="project title for the report (default: read from Schedule B, else the folder name)")
    ap.add_argument("--bench", type=int, default=300, metavar="N", help="seeded-error trials for the accuracy figure (0 to skip)")
    ap.add_argument("--no-images", action="store_true", help="do not render source-line images (smaller, faster report)")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder): ap.error(f"not a folder: {a.folder}")
    os.makedirs(a.out, exist_ok=True)
    L = load(a.folder, os.path.join(a.out, "cache")); L["cache"] = os.path.join(a.out, "cache")
    if not L["sources"]:
        print("No DPR documents were recognised in", a.folder); [print(" -", n) for n in L["notes"]]; return 2
    ents, F, comp = run_checks(L["sources"], L["t_sb"], L["t_ts"], L["limits"])
    B = bench.run(L["sources"], L["t_sb"], L["t_ts"], L["limits"], n=a.bench) if a.bench else None
    meta = {"project": a.project or project_name(L, a.folder), "lo": L["design"][0], "hi": L["design"][1], "docs": list(L["sources"]),
            "precedence": " over ".join(d for d in PRECEDENCE if d in L["sources"]) or "the first document listed", "limits": LIMITS, "notes": L["notes"]}
    data = report.build(F, ents, comp, B, meta, L["files"], a.out, images=not a.no_images)
    sev = collections.Counter(f.severity for f in F)
    print(f"{meta['project']}")
    print(f"Documents read: {', '.join(L['sources'])}")
    for n in L["notes"]: print("Note:", n)
    print(f"{len(ents)} structures matched; {len(F)} observations ({sev['Critical']} critical, {sev['Major']} major, {sev['Minor']} minor, {sev['Advisory']} advisory)")
    if data["meta"]["exposure"]: print("Indicative priced exposure:", inr(data["meta"]["exposure"]))
    if B: print(f"Seeded-error recall: {B['detected']} of {B['trials']}")
    gaps = [c for c in comp if c["rows"] != c["expected"]]
    if gaps: print("Tables with unread rows:", "; ".join(f"{c['doc']} {c['table']} ({c['rows']}/{c['expected']})" for c in gaps))
    print("Wrote", os.path.join(a.out, "review.html"), "observations.xlsx, findings.json")
    return 0

if __name__ == "__main__":
    sys.exit(main())
