"""Command line: python -m milaan <DPR folder> [output folder]"""
import argparse, collections, json, os, re, sys
from .pipeline import load, SA
from .engine import run_checks, PRECEDENCE, PASSED, compare_with_previous
from . import bench, report
from .core import inr, pdf_pages
from .sources import SB

LIMITS = [
    "Reads Schedule A, Schedule B, the main report, the cost workbook, the presentation and the TCS schedule. Schedules C and D, the traffic and pavement reports, the drawings and the alignment file are not checked. From Schedule A only the existing bridges and culverts are read.",
    "Service roads, drains, retaining walls, bus bays and toll facilities are not reconciled item by item.",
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

def review(folder, out, project=None, bench_n=300, images=True, previous=None, say=print):
    """Run the whole review on a folder. Returns (exit code, summary dict)."""
    os.makedirs(out, exist_ok=True)
    L = load(folder, os.path.join(out, "cache")); L["cache"] = os.path.join(out, "cache")
    if not L["sources"]:
        say(f"No DPR documents were recognised in {folder}")
        for n in L["notes"]: say(" - " + n)
        return 2, {"notes": L["notes"]}
    ents, F, comp = run_checks(L["sources"], L["t_sb"], L["t_ts"], L["limits"])
    passed = list(PASSED); closed = None
    if previous:
        with open(previous, encoding="utf-8") as fh: closed = compare_with_previous(F, json.load(fh)["findings"])
    B = bench.run(L["sources"], L["t_sb"], L["t_ts"], L["limits"], n=bench_n) if bench_n else None
    meta = {"project": project or project_name(L, folder), "lo": L["design"][0], "hi": L["design"][1], "docs": list(L["sources"]) + (["TCS Schedule"] if L["t_ts"] and "TCS Schedule" in L["files"] else []),
            "items": dict({d: len(v) for d, v in L["sources"].items()}, **({"TCS Schedule": len(L["t_ts"])} if L["t_ts"] else {})),
            "precedence": " over ".join(d for d in PRECEDENCE if d in L["sources"]) or "the first document listed", "limits": LIMITS, "notes": L["notes"]}
    data = report.build(F, ents, comp, B, meta, L["files"], out, images=images, passed=passed, closed=closed)
    sev = collections.Counter(f.severity for f in F)
    say(meta["project"])
    say(f"Documents read: {', '.join(L['sources'])}")
    for n in L["notes"]: say("Note: " + n)
    say(f"{len(ents)} structures and junctions matched; {len(F)} observations ({sev['Critical']} critical, {sev['Major']} major, {sev['Minor']} minor, {sev['Advisory']} advisory)")
    if closed is not None:
        st = collections.Counter(f.values.get("_status") for f in F)
        say(f"Against the earlier review: {len(closed)} closed, {st['still open']} still open, {st['new']} new")
    if data["meta"]["exposure"]: say("Indicative priced exposure: " + inr(data["meta"]["exposure"]))
    if B: say(f"Seeded-error recall: {B['detected']} of {B['trials']}")
    gaps = [c for c in comp if c["rows"] != c["expected"]]
    if gaps: say("Tables with unread rows: " + "; ".join(f"{c['doc']} {c['table']} ({c['rows']}/{c['expected']})" for c in gaps))
    say("Wrote " + os.path.join(out, "review.html") + ", observations.xlsx, findings.json")
    return 0, {"project": meta["project"], "observations": len(F), "critical": sev["Critical"], "major": sev["Major"], "structures": len(ents)}

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "serve":
        from .serve import serve
        sp = argparse.ArgumentParser(prog="milaan serve", description="Local web page: choose a DPR folder or upload a zip, get the review.")
        sp.add_argument("--port", type=int, default=8765); sp.add_argument("--runs", default="milaan-runs", help="where reviews are kept")
        o = sp.parse_args(argv[1:]); return serve(o.port, o.runs)
    ap = argparse.ArgumentParser(prog="milaan", description="Evidence-linked consistency review of a highway DPR. 'milaan serve' starts a local web page instead.")
    ap.add_argument("folder", help="folder holding the DPR documents (sub-folders are searched)")
    ap.add_argument("out", nargs="?", default="milaan-out", help="output folder (default: milaan-out)")
    ap.add_argument("--project", help="project title for the report (default: read from Schedule B, else the folder name)")
    ap.add_argument("--bench", type=int, default=300, metavar="N", help="seeded-error trials for the accuracy figure (0 to skip)")
    ap.add_argument("--previous", metavar="findings.json", help="findings.json of the review of the earlier revision; observations are then marked new, still open or closed")
    ap.add_argument("--no-images", action="store_true", help="do not render source-line images (smaller, faster report)")
    a = ap.parse_args(argv)
    if not os.path.isdir(a.folder): ap.error(f"not a folder: {a.folder}")
    return review(a.folder, a.out, a.project, a.bench, not a.no_images, a.previous)[0]

if __name__ == "__main__":
    sys.exit(main())
