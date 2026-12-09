"""Deterministic extractors, one per document type. No language model reads a number."""
import re, openpyxl
from .core import Fact, Src, CH, SPAN, SPANCHAIN, parse_spans, span_total

ROW = re.compile(r"^\s*(\d{1,3})\.?\s+" + CH + r"\s+(.*)$")
RANGEROW = re.compile(r"^\s*(\d{1,3})\s+" + CH + r"\s+" + CH + r"\s+(.*)$")
TCSROW = re.compile(r"^\s*(\d{1,3})\s+" + CH + r"\s+" + CH + r"\s+(\d+)\s+(TCS\s*-?\s*\w+)")
SB, MR, CE, PPT, TS, SA = "Schedule B", "Main Report", "Cost Estimate", "PATSC Presentation", "TCS Schedule", "Schedule A"

def _skew(rest):
    m = re.search(r"(\d{1,2})\s*[o°º](?!\w)", rest)
    return int(m.group(1)) if m else None

def tcs_rows(doc, pages):
    out = []
    for p, l, ln in pages:
        m = TCSROW.match(ln)
        if m:
            f, t = int(m[2]) * 1000 + int(m[3]), int(m[4]) * 1000 + int(m[5])
            out.append(Fact("TCS", f, Src(doc, p, l, ln.strip(), "TCS schedule"), ch_to=t,
                            attrs={"sr": int(m[1]), "length": int(m[6]), "tcs": re.sub(r"\s", "", m[7]).upper()}))
    return out

JTYPE = re.compile(r"^\s*([TYX+])\s")

def _junction(rest):
    """Junction type letter, crossroad carriageway width and length to be developed, as compared attributes."""
    cmp = {}
    m = JTYPE.match(rest)
    if m: cmp["junction type"] = m.group(1)
    nums = re.findall(r"(?<![\w+.])(\d+(?:\.\d+)?)(?![\w+.])", rest)
    if len(nums) >= 2: cmp["crossroad width (m)"] = float(nums[-2]); cmp["length to develop (m)"] = float(nums[-1])
    return cmp

# ---- Schedule B: sections are recognised by the wording of their headings, never by clause number ------------------
HEAD = re.compile(r"^\s*(?:(\d+(?:\.\d+)+)\.?|(\d{1,2})\.?|(\([ivxIVX]+\)|\([a-h]\))|([A-Z])\.)\s+(\S.*?)\s*$")
CAPTION = {"minor bridge": "MNB", "minor bridges": "MNB", "major bridge": "MJB", "major bridges": "MJB", "canal syphon": "BOXC", "canal syphons": "BOXC"}
SENTENCE = {"the", "all", "any", "a", "an", "in", "for", "it", "if", "where", "this", "these", "no", "overall", "lengths", "apart", "each", "such", "as", "*clear", "clear"}

def _heading(ln):
    """(number label, sub label, title) for a heading line, else None. Table rows and running sentences are not headings."""
    m = HEAD.match(ln)
    if not m or re.search(CH, ln): return None
    title = re.sub(r"\((?:clause|ref).*$", "", m[5], flags=re.I).strip(" :")
    if m[2] and not re.match(r"[A-Z][a-z]", title): return None                 # '19   2 x 30' is a row, not section 19
    if not title[:1].isalpha(): return None                                      # '7.50   (RHS)' is a table header fragment, not clause 7.50
    words = title.split()
    if not words or len(words) > 14 or words[0].lower() in SENTENCE: title = ""  # a numbered paragraph: ends the previous table
    return (m[1] or m[2] or ""), (m[3] or m[4] or ""), title

def _classify(title, ctx):
    """Heading title -> (kind, proposal). ctx carries the proposal set by an enclosing bridge heading."""
    t = title.lower().replace("-", "").replace("re constructed", "reconstructed")
    prop = "reconstruction" if "reconstruct" in t else ("new" if re.search(r"\bnew\b|additional|construction", t) else "")
    if "reconstruct" in t and re.search(r"\bnew\b", t) and "as new" not in t: prop = ""      # 'New / Reconstruction of ...': stated row by row
    if "widening" in t or "retained" in t or "crossroad" in t or "cross road" in t: return None, ""
    if "syphon" in t: return "BOXC", prop or "reconstruction"
    if "underpass" in t:
        if "light" in t: return "LVUP", "new"
        if "small" in t: return "SVUP", "new"
        if "cattle" in t or "pedestrian" in t: return "PUP", "new"
        if "vehic" in t: return "VUP", "new"
        return None, ""
    if "overpass" in t: return "VOP", "new"
    if t.startswith("flyover"): return "FLY", "new"
    if "uturn" in t or "u turn" in t or "major junction" in t: return "UTURN", ""
    if "minor intersection" in t or "minor junction" in t: return "JUNC", ""
    if "below grade separat" in t: return "GSJ", ""
    if "culvert" in t:
        if "pipe" in t: return "PIPEC", prop or "new"
        if "box" in t or prop: return "BOXC", prop or "new"
        return None, ""
    if "bridge" in t and "rail" not in t and "rob" not in t:
        p2 = prop or ctx
        if "major bridge" in t: return "MJB", p2
        if "minor bridge" in t: return "MNB", p2
        return "BRIDGE?", p2                                                 # kind follows on a caption line
    return None, ""

def schedule_b(pages):
    out, cur, prop, where, num, ctx, topic = [], None, "", "", "", "", ""
    pages = list(pages); nxt = {(p, l): ln for p, l, ln in pages}; buf = []; prev = ""
    for p, l, ln in pages:
        buf.append(ln); buf = buf[-3:]
        h = _heading(ln)
        if h and re.search(r"(clauses?|para(graph)?|section|annex(ure)?|table|schedule)\s*$", prev, re.I): h = None   # 'as given in clause / 7.2.8. Apart from...' is a wrapped sentence
        if ln.strip(): prev = ln
        if h:
            n, sub, title = h
            if n and "." in n or (n and not sub): num = n
            kind, pr = _classify(title, ctx) if title else (None, "")
            if n and not sub and "bridge" not in title.lower(): ctx = ""
            if kind == "BRIDGE?": ctx = pr; cur = None
            else:
                cur, prop = kind, pr
                if kind in ("MNB", "MJB") and pr: ctx = pr
            where = "clause " + " ".join(x for x in (num, sub if sub != n else "") if x)
            if title: topic = title
            continue
        rg = RANGEROW.match(ln)
        if rg and not TCSROW.match(ln):          # a from-to row that names a cross-section, outside the TCS schedule itself
            a0, b0 = int(rg[2]) * 1000 + int(rg[3]), int(rg[4]) * 1000 + int(rg[5]); code = re.search(r"TCS\s*-?\s*(\w+)", rg[6])
            if code and a0 < b0:
                out.append(Fact("RANGE", a0, Src(SB, p, l, ln.strip(), where), ch_to=b0, attrs={"sr": int(rg[1]), "tcs": "TCS-" + code.group(1).upper(), "topic": topic[:60],
                                                                                          "lens": [int(x) for x in re.findall(r"\d+", (re.match(r"\s*((?:-|\d{2,5})\s+(?:-|\d{2,5}))\s", rg[6]) or [0, ""])[1])]}))
            continue
        cap = CAPTION.get(ln.strip().lower())
        if cap and (ctx or cur in ("MNB", "MJB", "BOXC")):
            cur, prop = cap, (ctx or prop or ("reconstruction" if cap == "BOXC" else "")); continue
        if cur is None or cur == "VOP": 
            if cur is None: continue
        m = ROW.match(ln)
        if not m:
            m2 = re.match(r"^\s*(\d{1,3})\s+(\d+\s*[xX]\s*[\d.]+.*)$", ln)
            if not (m2 and cur in ("MNB", "MJB")): continue
            near = [x for x in buf[:-1]] + [nxt.get((p, l + 1), ""), nxt.get((p, l + 2), "")]
            c = next((re.fullmatch(r"\s*" + CH + r"\s*", x) for x in near if re.fullmatch(r"\s*" + CH + r"\s*", x)), None)
            if not c: continue
            m = (None, m2[1], c.group(1), c.group(2), m2[2])
        rest = m[4]; sp = parse_spans(rest)
        a = {"sr": int(m[1]), "spans": sp, "skew": _skew(rest), "has_skew_col": cur in ("MNB", "MJB", "VUP", "LVUP", "PUP", "SVUP"), "proposal": prop}
        if sp and cur in ("MNB", "MJB"):
            end = re.search(r"\d+\s*[xX]\s*[\d.]+", rest).end()
            t = re.search(r"\s(\d+(?:\.\d+)?)", rest[end:]); tot = span_total(sp)
            if t and tot and abs(float(t.group(1)) - tot) / tot < 0.15: a["total_len"] = float(t.group(1))      # a total-length column, if the table has one
        if cur in ("VUP", "LVUP", "PUP", "SVUP") and sp:
            end = SPANCHAIN.search(rest).end()
            vc = re.match(r"\s+(\d+(?:\.\d+)?)(?=\s|$)", rest[end:])
            if vc: a["cmp"] = {"vertical clearance (m)": float(vc.group(1))}
        if cur in ("UTURN", "JUNC"): a.update(spans=None, skew=None, has_skew_col=False, cmp=_junction(rest))
        if cur == "GSJ": a.update(spans=None, skew=None, has_skew_col=False, proposal="")
        out.append(Fact(cur, int(m[2]) * 1000 + int(m[3]), Src(SB, p, l, ln.strip(), where), attrs=a))
    return out

MR_CAP = re.compile(r"Table\s+[\d.-]+\s+Proposed\s+(Flyover|VUP|LVUP|PUP|FOB)", re.I)
MR_KIND = {"flyover": "FLY", "vup": "VUP", "lvup": "LVUP", "pup": "PUP", "fob": "FOB"}
MR_CAP2 = [(re.compile(r"Table\s+[\d.-]+\s+Locations? of U-?Turn", re.I), "UTURN"), (re.compile(r"Table\s+[\d.-]+\s+Locations? of Minor Intersections", re.I), "JUNC"),
           (re.compile(r"Table\s+[\d.-]+\s+Locations? of Junctions with Grade Separated", re.I), "GSJ")]
LABELS = {"Flyover": "FLY", "Flyovers": "FLY", "Major Bridge": "MJB", "Major Bridges": "MJB", "Minor Bridge": "MNB",
          "Minor Bridges": "MNB", "VUP": "VUP", "LVUP": "LVUP", "PUP": "PUP", "Vehicular": "VUP", "Light Vehicular": "LVUP",
          "Pedestrian": "PUP", "Foot Over": "FOB", "FOB": "FOB", "Box Culvert": "BOXC", "Box Culverts": "BOXC",
          "Pipe Culvert": "PIPEC", "Pipe Culverts": "PIPEC"}
_LK = sorted(LABELS, key=len, reverse=True)

def _label(text, exact=False):
    for k in _LK:
        if exact:
            if re.fullmatch(r"(\d+\s+)?" + re.escape(k), text.strip()): return LABELS[k]
        elif re.search(r"(?<![A-Za-z])" + re.escape(k) + r"(?![A-Za-z])", text): return LABELS[k]
    return None

def main_report(pages):
    out, cur, ctx, ctxkind = [], None, "", ""
    pl = list(pages)
    for i, (p, l, ln) in enumerate(pl):
        if "...." in ln: continue
        cap = re.search(r"Table\s+([\d.-]+)\s+(.+)", ln)
        hit = False
        if cap:
            ctx = "Table " + cap.group(1); title = cap.group(2).lower()
            ctxkind = "key" if ("key features" in title and "propos" in title) else ("improve" if "improvement to structures" in title else "")
            mk = MR_CAP.search(ln)
            cur = MR_KIND[mk.group(1).lower()] if mk else next((k for rx, k in MR_CAP2 if rx.search(ln)), None)
            hit = cur is not None
        if re.match(r"^\s*\d+\.\d+\.?\s+[A-Z]", ln) and cur and not ROW.match(ln): cur = None
        if hit: continue
        if cur:
            m = ROW.match(ln)
            if m:
                rest = m[4]; sp = parse_spans(rest)
                if not sp and cur == "FLY":
                    near = " ".join(pl[j][2] for j in (i - 1, i + 1) if 0 <= j < len(pl))
                    sp = [(int(a), float(b)) for a, b in SPAN.findall(near)] or None
                if cur in ("UTURN", "JUNC", "GSJ"):
                    out.append(Fact(cur, int(m[2]) * 1000 + int(m[3]), Src(MR, p, l, ln.strip(), ctx), attrs={"sr": int(m[1]), "spans": None, "skew": None, "has_skew_col": False,
                                    "cmp": _junction(rest) if cur != "GSJ" else {}}))
                else:
                    out.append(Fact(cur, int(m[2]) * 1000 + int(m[3]), Src(MR, p, l, ln.strip(), ctx),
                                    attrs={"sr": int(m[1]), "spans": sp, "skew": _skew(rest), "has_skew_col": cur != "FLY", "proposal": "new"}))
        if ctxkind:
            nos = re.findall(r"(\d+)\s*Nos\.?", ln)
            if nos:
                lab = _label(ln)
                if not lab:
                    for j in (i - 1, i + 1, i - 2):
                        if 0 <= j < len(pl):
                            lab = _label(pl[j][2], exact=True)
                            if lab: break
                if lab and ctxkind == "key":
                    out.append(Fact("COUNT", None, Src(MR, p, l, ln.strip(), ctx), attrs={"of": lab, "n": int(nos[-1]), "pop": "proposed"}))
                elif lab:
                    # Table 6-8 columns: Retain | Widening | Reconstruction | New Construction | Total
                    body = re.sub(r"^\s*\d+\s+", "", ln); body = re.sub(r"[A-Za-z][A-Za-z ]+", " ", body)
                    toks = re.findall(r"\d+|(?<![\w])-(?![\w])", body.replace("Nos.", " "))
                    if len(toks) >= 5:
                        c = [0 if t == "-" else int(t) for t in toks[-5:]]
                        out.append(Fact("COUNT", None, Src(MR, p, l, ln.strip(), ctx), attrs={"of": lab, "n": c[2] + c[3], "pop": "reconstruction + new",
                                        "cols": {"retain": c[0], "widening": c[1], "reconstruction": c[2], "new": c[3], "total": c[4]}}))
    out += existing_counts(MR, [(p, l, ln, "Key features (existing)") for p, l, ln in pl if "...." not in ln])
    # cost table (chapter 10): pair each sub-estimate with the nearest amount
    subs, amts = [], []
    for i, (p, l, ln) in enumerate(pl):
        m = re.search(r"Sub Estimate No\.\s*(\w+)\s*:\s*(.+?)(\s{3,}|$)", ln)
        if m and "...." not in ln: subs.append((i, m.group(1), m.group(2).strip(), p, l))
        a = re.search(r"Rs\.\s*([\d,]{6,})", ln)
        if a: amts.append((i, int(a.group(1).replace(",", "")), p, l, ln.strip()))
        if "Total Civil Cost:" in ln and a:
            out.append(Fact("COST", None, Src(MR, p, l, ln.strip(), "Chapter 10 cost abstract"), attrs={"item": "TOTAL", "name": "Total Civil Cost", "amount": int(a.group(1).replace(",", ""))}))
    used = set()
    for i, no, name, p, l in subs:
        best = None
        for k, (j, amt, ap, al, txt) in enumerate(amts):
            if k in used or abs(j - i) > 1: continue
            if best is None or abs(j - i) < abs(amts[best][0] - i): best = k
        if best is not None:
            used.add(best); j, amt, ap, al, txt = amts[best]
            out.append(Fact("COST", None, Src(MR, ap, al, (name + "  " + txt).strip(), "Chapter 10 cost abstract"), attrs={"item": no, "name": name, "amount": amt}))
    # length statements
    for p, l, ln in pl:
        if "...." in ln or re.search(r"existing", ln, re.I): continue
        for m in re.finditer(r"\b(5[5-7]\.\d{2,3})\s*[Kk]m", ln):
            out.append(Fact("LENGTH", None, Src(MR, p, l, ln.strip()), attrs={"km": float(m.group(1)), "raw": m.group(1)}))
    return out

def _sheet(wb, *keys, exact=None):
    for ws in wb.worksheets:
        t = ws.title.strip().lower()
        if exact and t == exact: return ws
        if not exact and all(k in t for k in keys): return ws
    return None

EXIST_RX = re.compile(r"(Major Bridges?|Minor Bridges?|Box Culverts?|Pipe Culverts?)\s*=\s*(\d+)\s*Nos", re.I)
EXIST_KIND = {"major bridge": "MJB", "minor bridge": "MNB", "box culvert": "BOXC", "pipe culvert": "PIPEC"}

def existing_counts(doc, rows):
    """'Major Bridges = 01 Nos.' statements about the existing road. rows: (page, line, text, where)."""
    out = []
    for p, l, ln, where in rows:
        for m in EXIST_RX.finditer(ln):
            k = EXIST_KIND[m.group(1).lower().rstrip("s")]
            out.append(Fact("EXCOUNT", None, Src(doc, p, l, ln.strip()[:200], where), attrs={"of": k, "n": int(m.group(2)), "incl_syphon": k == "PIPEC" and "syphon" in ln.lower()}))
    return out

def schedule_a(pages):
    """Schedule A (the Site): existing bridges and culverts row by row, and its own 'total number of structures' summary."""
    out, cur, where = [], None, ""
    for p, l, ln in pages:
        h = _heading(ln)
        if h and h[2] and h[0]:                      # numbered sections only: '(a) No. of ...' and 'S. No.' are table lines here
            t = h[2].lower()
            cur = "MJB" if t.startswith("major bridge") else "MNB" if t.startswith("minor bridge") else "CULV" if t.startswith("culvert") else "SUM" if t.startswith("total number of structures") else None
            where = "section " + (h[0] or h[1]) + " " + h[2][:40]; continue
        if cur == "SUM":
            m = re.match(r"^\s*\(([a-z])\)\s+No\.? of (.+?)\s{2,}(\d+|-)\s*$", ln)
            if m:
                name = m.group(2).lower()
                k = "MJB" if "major bridge" in name else "MNB" if "minor bridge" in name else "BOXC" if "box culvert" in name else "PIPEC" if "pipe culvert" in name else "SYPHON" if "syphon" in name else None
                if k: out.append(Fact("EXSUM", None, Src(SA, p, l, ln.strip(), where), attrs={"of": k, "n": 0 if m.group(3) == "-" else int(m.group(3))}))
            continue
        if cur in ("MJB", "MNB", "CULV"):
            m = re.match(r"^\s*(\d{1,3})\s+(.*)$", ln); chs = re.findall(CH, ln)
            if not m or len(chs) != 1: continue
            k = cur
            if cur == "CULV":
                low = ln.lower(); k = "BOXC" if "box" in low else "PIPEC" if "pipe" in low else "SLABC" if "slab" in low else "CULV"
            out.append(Fact("EXIST", int(chs[0][0]) * 1000 + int(chs[0][1]), Src(SA, p, l, ln.strip(), where), attrs={"of": k, "sr": int(m.group(1)), "syphon": "syphon" in ln.lower(), "spans": parse_spans(ln)}))
    return out

def cost_xlsx(path):
    out = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    KM = {"vup": "VUP", "lvup": "LVUP", "pup": "PUP", "flyover": "FLY", "fob": "FOB", "svup": "SVUP", "minor bridge": "MNB", "major bridge": "MJB",
          "box culvert": "BOXC", "pipe culvert": "PIPEC"}
    num = lambda v: float(v) if isinstance(v, (int, float)) else (float(v) if isinstance(v, str) and re.fullmatch(r"[\d.]+", v.strip()) else None)
    prop = lambda v: "new" if "new" in str(v or "").lower() else ("reconstruction" if "reconstruct" in str(v or "").lower() else "")
    txt = lambda r, n=12: " | ".join(str(round(x, 2) if isinstance(x, float) else x) for x in r[:n] if x is not None)
    # Structure sheets are recognised by their header row (a 'chainage' and a 'structure' column), whatever the sheet is called.
    SUFFIX = {"MJB": " (major)", "BOXC": " (box)", "PIPEC": " (pipe)"}
    for ws in wb.worksheets:
        if ws.sheet_state != "visible": continue
        rows = ws.iter_rows(values_only=True); hdr = None; hi = 0
        for ri, r in enumerate(rows, 1):
            low = [str(c or "").strip().lower() for c in r]
            if any("chainage" in c for c in low) and any(c in ("structure", "type of structure") or c.startswith("structure") for c in low): hdr, hi = low, ri; break
            if ri >= 12: break
        if not hdr: continue
        def col(*keys, avoid=()):
            return next((i for i, h in enumerate(hdr) if any(h.startswith(k) or k == h for k in keys) and not any(x in h for x in avoid)), None)
        c_ch = col("design chainage"); c_ch = col("chainage") if c_ch is None else c_ch
        c_kind = col("structure", "type of structure"); c_span = col("proposed structure"); c_size = col("size")
        c_skew = col("skew"); c_prop = col("type of improvement"); c_prop = col("proposal") if c_prop is None else c_prop
        c_amt = col("amount"); c_area = col("slab area"); c_w = col("deck width")
        if c_ch is None or c_kind is None: continue
        g = lambda r, i: r[i] if i is not None and i < len(r) else None
        for ri, r in enumerate(rows, hi + 1):
            if not isinstance(g(r, c_kind), str) or num(g(r, c_ch)) is None: continue
            kind = KM.get(r[c_kind].strip().lower()); c = num(r[c_ch])
            if not kind or c < 1000: continue
            if c_span is not None:
                n, sp = num(g(r, c_span)), num(g(r, c_span + 2)); spans = [(int(n), sp)] if n and sp else None
            else: spans = parse_spans(g(r, c_size)) if c_size is not None else None
            sk = num(g(r, c_skew))
            shown = [g(r, 0), r[c_kind], int(c)] + [g(r, i) for i in ((c_span, c_span + 1, c_span + 2) if c_span is not None else (c_size,))] + [g(r, c_skew), g(r, c_prop), g(r, c_w), g(r, c_area), g(r, c_amt)]
            out.append(Fact(kind, int(c), Src(CE, 0, ri, txt([x for x in shown if x is not None and x != ""], 14), ws.title + SUFFIX.get(kind, "")),
                            attrs={"sr": g(r, 0), "has_skew_col": c_skew is not None and kind in ("MNB", "MJB"), "spans": spans, "proposal": prop(g(r, c_prop)),
                                   "width": num(g(r, c_w)), "area": num(g(r, c_area)), "amount": num(g(r, c_amt)), "skew": int(sk) if sk else None}))
    # Cost summary: the first visible sheet with at least three 'Sub Estimate No. N : name' lines, wherever its columns are.
    SUB = re.compile(r"Sub[\s-]*Estimate\s+No\.?\s*(\w+)\s*:\s*(.+)", re.I)
    def summary_rows(sheet):
        found = []
        for ri, r in enumerate(sheet.iter_rows(values_only=True), 1):
            for ci, c in enumerate(r[:8]):
                m = SUB.match(c.strip()) if isinstance(c, str) else None
                tot = isinstance(c, str) and re.fullmatch(r"total civil cost\s*:?", c.strip(), re.I) and not any(x[2] == "TOTAL" for x in found)
                if m or tot:
                    ai = next((j for j in range(ci + 1, min(len(r), ci + 6)) if r[j] is not None and r[j] != ""), ci + 1)   # a formula never computed reads as empty
                    found.append((ri, ai, "TOTAL" if tot else m.group(1), "Total Civil Cost" if tot else m.group(2).strip(), r[ai] if ai < len(r) else None))
                    break
        return found
    ws = next((w for w in wb.worksheets if w.sheet_state == "visible" and sum(1 for x in summary_rows(w) if x[2] != "TOTAL") >= 3), None)
    if ws is not None:
        rows = summary_rows(ws)
        for ri, ai, item, name, v in rows:
            if num(v) is not None:
                out.append(Fact("COST", None, Src(CE, 0, ri, f"{name} | {num(v):.2f}", ws.title), attrs={"item": item, "name": name, "amount": num(v)}))
        try:      # amounts typed in as numbers where the other lines are formulas
            wf = openpyxl.load_workbook(path, read_only=True, data_only=False)[ws.title]
            raw = {ri: r for ri, r in enumerate(wf.iter_rows(values_only=True), 1)}
            cells = [(ri, item, name, raw[ri][ai] if ri in raw and ai < len(raw[ri]) else None) for ri, ai, item, name, v in rows if item != "TOTAL"]
            formulas = sum(1 for _, _, _, c in cells if isinstance(c, str) and c.startswith("="))
            for ri, item, name, c in cells:
                if isinstance(c, (int, float)) and formulas >= 3:
                    out.append(Fact("HARDCODED", None, Src(CE, 0, ri, f"{name} | {c} (typed value, not a formula)", ws.title), attrs={"item": item, "name": name, "amount": float(c), "formulas": formulas}))
        except Exception:
            pass
    ws = _sheet(wb, "lane", "config")
    if ws is not None:
        for ri, r in enumerate(ws.iter_rows(values_only=True), 1):
            if len(r) > 2 and isinstance(r[1], str) and r[1].strip().upper().startswith("TCS") and num(r[2]) is not None:
                out.append(Fact("LANE", None, Src(CE, 0, ri, txt(r, 5), ws.title), attrs={"tcs": re.sub(r"\s", "", r[1]).upper(), "total": num(r[2]), "structure": (num(r[3]) if len(r) > 3 else None) or 0.0}))
    hidden = [w.title for w in wb.worksheets if w.sheet_state != "visible"]
    out.append(Fact("WBMETA", None, Src(CE, 0, 0, "", "workbook"), attrs={"sheets": len(wb.sheetnames), "hidden": hidden}))
    ws = _sheet(wb, "tcs", "schedule")
    if ws is not None:
        for ri, r in enumerate(ws.iter_rows(values_only=True), 1):
            if len(r) > 5 and num(r[1]) and num(r[2]) and num(r[1]) > 1000:
                out.append(Fact("XTCS", int(num(r[1])), Src(CE, 0, ri, f"{r[1]} | {r[2]} | {r[4]} | {r[5]}", ws.title), ch_to=int(num(r[2])),
                                attrs={"tcs": str(r[4]), "desc": str(r[5]), "state": ws.sheet_state}))
    return out

def pptx_facts(path):
    from pptx import Presentation
    out = []
    prs = Presentation(path)
    TYPE = {"pup": "PUP", "lvup": "LVUP", "vup": "VUP", "flyover": "FLY", "fob": "FOB"}
    for si, s in enumerate(prs.slides, 1):
        shapes = sorted(s.shapes, key=lambda x: (x.top or 0))
        heading = ""
        for sh in shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                t = sh.text_frame.text.strip()
                if t in ("Major Bridges", "Minor Bridges", "Viaducts", "Grade Separated Structures"): heading = t
                for m in re.finditer(r"[Kk]m\s*(\d{2,3})[.+/](\d{3})", t):
                    out.append(Fact("PPTCH", int(m.group(1)) * 1000 + int(m.group(2)), Src(PPT, si, 0, t.replace("\n", " ")[:220], "text box")))
                for m in re.finditer(r"\b(5[5-7]\.\d{2,3})\s*[Kk]m", t):
                    if not re.search(r"existing|Length-56\.355", t, re.I):
                        out.append(Fact("LENGTH", None, Src(PPT, si, 0, t.replace("\n", " ")[:160], "text box"), attrs={"km": float(m.group(1)), "raw": m.group(1)}))
            if not (getattr(sh, "has_table", False) and sh.has_table): continue
            rows = [[c.text.strip().replace("\n", " ") for c in r.cells] for r in sh.table.rows]
            if not rows: continue
            hdr = [h.lower() for h in rows[0]]
            col = lambda *keys: next((i for i, h in enumerate(hdr) if any(k in h for k in keys)), None)
            cch, ctype, cspan, cskew, crem, cvc = col("chainage"), col("structure type"), col("span"), col("skew"), col("remarks"), col("vertical clearance")
            for ri, r in enumerate(rows[1:], 2):
                txt = " ; ".join(r)
                if cch is not None and re.search(CH, r[cch] or ""):
                    kind = None
                    if ctype is not None:
                        kind = next((v for k, v in TYPE.items() if (r[ctype] or "").lower().startswith(k)), None)
                    elif heading == "Major Bridges": kind = "MJB"
                    elif heading == "Viaducts": kind = "MJB"
                    elif heading == "Minor Bridges": kind = "MNB"
                    if not kind: continue
                    m = re.search(CH, r[cch])
                    prop = (r[crem] if crem is not None else "").lower()
                    a = {"sr": r[0], "spans": parse_spans(r[cspan]) if cspan is not None else None, "skew": _skew(r[cskew]) if cskew is not None else None,
                         "has_skew_col": cskew is not None, "proposal": "new" if "new" in prop else ("reconstruction" if "reconstruct" in prop else ""),
                         "viaduct": heading == "Viaducts"}
                    if cvc is not None and re.fullmatch(r"\d+(\.\d+)?", r[cvc] or ""): a["cmp"] = {"vertical clearance (m)": float(r[cvc])}
                    out.append(Fact(kind, int(m.group(1)) * 1000 + int(m.group(2)), Src(PPT, si, ri, txt, heading or "table"), attrs=a))
                if "(existing)" in txt.lower(): out += existing_counts(PPT, [(si, ri, txt, "Existing features")])
                # counts
                if len(r) >= 3 and "description" in " ".join(hdr):
                    desc = r[1]; feat = " ".join(r[2:])
                    def add(kind, n, pop="proposed total"):
                        out.append(Fact("COUNT", None, Src(PPT, si, ri, txt[:200], "Proposed features"), attrs={"of": kind, "n": int(n), "pop": pop}))
                    for k, lab in (("VUP", r"(?<!L)VUP\s*[–-]\s*(\d+)"), ("LVUP", r"LVUP\s*[–-]\s*(\d+)"), ("PUP", r"PUP\s*[–-]\s*(\d+)")):
                        m = re.search(lab, feat)
                        if m and "Underpass" in desc: add(k, m.group(1))
                    m = re.search(r"Total\s*=\s*(\d+)\s*Nos", feat)
                    if desc == "Major Bridges" and m: add("MJB", m.group(1), "major bridges, viaducts listed separately")
                    if desc == "Minor Bridges" and m: add("MNB", m.group(1))
                    m2 = re.match(r"\s*(\d+)\s*Nos", feat)
                    if desc == "Viaduct" and m2: add("VIADUCT", m2.group(1))
                    if desc == "Flyover" and m2: add("FLY", m2.group(1))
                    if desc.startswith("Foot Over") and m2: add("FOB", m2.group(1))
                    if desc == "Culverts":
                        for k, lab in (("BOXC", r"Box Culvert\s*Total\s*=\s*(\d+)"), ("PIPEC", r"Pipe Culvert\s*Total\s*=\s*(\d+)")):
                            m = re.search(lab, feat)
                            if m: add(k, m.group(1))
                # cost abstract (crore)
                if len(hdr) == 3 and "amount" in hdr[2]:
                    try: amt = float(r[2].replace(",", ""))
                    except ValueError: continue
                    item = r[0] if re.fullmatch(r"\d+", r[0] or "") else ("TOTAL" if r[1].startswith("Total Civil Cost:") else None)
                    if item: out.append(Fact("COSTCR", None, Src(PPT, si, ri, txt, "Abstract of civil cost"), attrs={"item": item, "name": r[1], "crore": amt}))
    return out
