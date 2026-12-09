import os, re
from .core import pdf_pages, lines
from . import sources as S

FILES = {S.SB: "Technical Schedules (PDF Files)/Schedule B (NH-753B).pdf", S.MR: "Reports/NH 753B Draft DPR (Main Report)-R1.pdf",
         S.TS: "Typical Cross Sections/TCS Schedule NH-753B (02-09-2026).pdf", S.CE: "PATSC Documents/Cost Estimate - Road works (R4) (15.09.2026).xlsx",
         S.PPT: "PATSC Documents/PATSC PPT (NH-753B) Netrang-Sagbara (R02).pptx", "Schedule A": "Technical Schedules (PDF Files)/Schedule A (NH-753B).pdf"}

def load(D, cache):
    P = lambda k: list(lines(pdf_pages(os.path.join(D, FILES[k]), cache)))
    sb = P(S.SB)
    sources = {S.SB: S.schedule_b(sb), S.MR: S.main_report(P(S.MR)), S.CE: S.cost_xlsx(os.path.join(D, FILES[S.CE])), S.PPT: S.pptx_facts(os.path.join(D, FILES[S.PPT]))}
    t_sb, t_ts = S.tcs_rows(S.SB, sb), S.tcs_rows(S.TS, P(S.TS))
    lo, hi = (t_sb[0].ch, t_sb[-1].ch_to) if t_sb else (0, 10**9)
    for p, l, ln in P("Schedule A"):
        m = re.search(r"km\s*(\d+)/(\d+)\s*to\s*km\s*(\d+)/(\d+)", ln)
        if m:
            lo = min(lo, int(m[1]) * 1000 + int(m[2])); hi = max(hi, int(m[3]) * 1000 + int(m[4])); break
    return sources, t_sb, t_ts, (lo, hi)
