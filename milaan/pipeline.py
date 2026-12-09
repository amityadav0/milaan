"""Find the DPR documents in a folder and load them. Nothing is assumed about file names beyond common wording."""
import os, re, subprocess
from .core import pdf_pages, lines
from . import sources as S

SA = "Schedule A"
NAME_RULES = [  # (document key, extension, pattern on the file name)
    (S.SB, ".pdf", r"schedule[\s_-]*b\b"), (SA, ".pdf", r"schedule[\s_-]*a\b"),
    (S.TS, ".pdf", r"tcs.*schedule|schedule.*tcs|cross[\s_-]*section.*schedule"),
    (S.MR, ".pdf", r"main[\s_-]*report|dpr.*report|project[\s_-]*report"),
    (S.CE, ".xlsx", r"cost|estimate|boq"), (S.CE, ".xlsm", r"cost|estimate|boq"), (S.PPT, ".pptx", r".")]
CONTENT_RULES = [(S.SB, r"SCHEDULE\s*[-–]?\s*B\b"), (SA, r"SCHEDULE\s*[-–]?\s*A\b"), (S.MR, r"EXECUTIVE SUMMARY|TABLE OF CONTENTS")]

def discover(folder):
    """Return {document key: path}. File name first; unresolved PDFs are then identified from their first pages."""
    files = sorted(os.path.join(r, f) for r, _, fs in os.walk(folder) for f in fs if not f.startswith(("~", ".")))
    found, unresolved = {}, []
    for path in files:
        name, ext = os.path.basename(path).lower(), os.path.splitext(path)[1].lower()
        key = next((k for k, e, pat in NAME_RULES if e == ext and re.search(pat, name)), None)
        if key and key not in found: found[key] = path
        elif ext == ".pdf" and not key: unresolved.append(path)
    for path in unresolved:
        if os.path.getsize(path) > 60e6: continue          # drawing sets
        try: head = subprocess.run(["pdftotext", "-l", "3", path, "-"], capture_output=True, text=True, timeout=60).stdout[:6000]
        except Exception: continue
        for key, pat in CONTENT_RULES:
            if key not in found and re.search(pat, head): found[key] = path; break
    return found

def load(folder, cache, files=None):
    files = files or discover(folder)
    P = lambda k: list(lines(pdf_pages(files[k], cache))) if k in files else []
    sb = P(S.SB)
    sources, notes = {}, []
    readers = [(SA, lambda: S.schedule_a(P(SA))), (S.SB, lambda: S.schedule_b(sb)), (S.MR, lambda: S.main_report(P(S.MR))), (S.CE, lambda: S.cost_xlsx(files[S.CE])), (S.PPT, lambda: S.pptx_facts(files[S.PPT]))]
    for key, fn in readers:
        if key not in files:
            if key != SA: notes.append(f"{key}: not found in the folder; checks that need it were skipped.")
            continue
        try: sources[key] = fn()
        except Exception as e: notes.append(f"{key}: could not be read ({type(e).__name__}: {e}); checks that need it were skipped.")
    t_sb, t_ts = S.tcs_rows(S.SB, sb), S.tcs_rows(S.TS, P(S.TS))
    if S.TS not in files: notes.append(f"{S.TS}: not found in the folder; the TCS cross-check was skipped.")
    chs = [f.ch for fs in sources.values() for f in fs if f.ch and f.kind in ("VUP", "LVUP", "PUP", "MNB", "MJB", "FLY", "BOXC", "PIPEC")]
    lo, hi = (t_sb[0].ch, t_sb[-1].ch_to) if t_sb else ((min(chs), max(chs)) if chs else (0, 0))
    design = (lo, hi)
    for p, l, ln in P(SA):
        m = re.search(r"km\s*(\d+)/(\d+)\s*to\s*km\s*(\d+)/(\d+)", ln)
        if m:
            lo = min(lo, int(m[1]) * 1000 + int(m[2])); hi = max(hi, int(m[3]) * 1000 + int(m[4])); break
    return {"sources": sources, "t_sb": t_sb, "t_ts": t_ts, "limits": (lo, hi), "design": design, "files": files, "notes": notes}
