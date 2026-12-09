"""Outputs: one self-contained review page, an Excel workbook (observations + structure register) and JSON."""
import json, os, datetime
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from .core import inr, ch_s, span_str
from .evidence import snippet
from .engine import NAMES, STRUCT

CHECKS = {"XDOC-SPAN": "Span / length mismatch", "XDOC-ARRANGEMENT": "Span arrangement", "XDOC-MISSING": "Structure missing", "XDOC-CHAINAGE": "Chainage drift",
          "XDOC-SKEW": "Skew angle", "XDOC-CLASS": "Classification", "COUNT": "Count contradiction", "COST-CHAIN": "Cost transcription", "TCS-ARITH": "TCS arithmetic",
          "TCS-CONT": "TCS continuity", "TCS-XDOC": "TCS schedule mismatch", "PLACE": "Placement logic", "LEFTOVER": "Leftover content", "HIDDEN": "Hidden sheets",
          "HARDCODED": "Typed-in amount", "XDOC-ATTR": "Detail differs", "INTERNAL": "Within one document", "DUPLICATE": "Listed twice", "UNREAD": "Table numbering", "RANGE-TCS": "Stretch against TCS schedule", "RANGE-LEN": "Stretch length", "EXIST-COUNT": "Existing inventory", "EXIST-ACCOUNT": "Existing structures unaccounted", "COUNT-SPLIT": "New / reconstruction split", "TCS-QTY": "Cross-section quantity", "LENGTH": "Length statement", "ARITH": "Arithmetic", "CONVENTION": "Explained difference"}
SEV_FILL = {"Critical": "F8D7D3", "Major": "FBE3C8", "Minor": "D6E4FB", "Advisory": "E6E8EB"}

def _exposure(F):
    seen = {}
    for f in F:
        if f.impact and f.key != "COST@TOTAL": seen[f.key] = max(seen.get(f.key, 0), f.impact)   # the total is the net of its lines
    return sum(seen.values()), len(seen)

def build(F, ents, comp, bench, meta, paths, out_dir, images=True, passed=None, closed=None):
    os.makedirs(out_dir, exist_ok=True)
    cache = {}
    def ev(s):
        k = (s.doc, s.page, s.line, s.where, s.text[:60])
        if k not in cache:
            p = paths.get(s.doc, "")
            img = snippet(p, s.page, s.text) if images and s.page and p.lower().endswith(".pdf") else None
            cache[k] = {"ref": s.ref(), "text": s.text[:260], "img": img, "doc": s.doc}
        return cache[k]
    exp, priced = _exposure(F)
    worst = {}
    order = ["Critical", "Major", "Minor", "Advisory"]
    for f in F:
        if f.key and (f.key not in worst or order.index(f.severity) < order.index(worst[f.key])): worst[f.key] = f.severity
    docs = meta["docs"]
    register = []
    for e in sorted(ents, key=lambda e: (e["ch"], e["kind"])):
        row = {"key": e["key"], "kind": e["kind"], "ch": e["ch"], "sev": worst.get(e["key"], ""), "docs": {}}
        for d, f in e["m"].items():
            a = f.attrs
            row["docs"][d] = {"ch": f.ch, "span": span_str(a["spans"]) if a.get("spans") else "", "skew": a.get("skew") or "", "prop": a.get("proposal") or ""}
        row["absent"] = [d for d in e["covering"] if d not in e["m"]]
        register.append(row)
    per_doc = {d: {"structures": sum(1 for r in register if d in r["docs"]), "items": meta.get("items", {}).get(d, 0), "observations": 0, "file": os.path.basename(paths.get(d, ""))} for d in docs}
    findings = []
    for f in F:
        evs = [ev(s) for s in f.evidence[:6]]
        for d in {e["doc"] for e in evs}:
            if d in per_doc: per_doc[d]["observations"] += 1
        findings.append({"id": f.values.get("_id"), "sev": f.severity, "check": f.check, "title": f.title, "detail": f.detail,
                         "values": {k: v for k, v in f.values.items() if not k.startswith("_")}, "status": f.values.get("_status", ""), "action": f.action, "basis": f.basis,
                         "impact": f.impact, "impact_note": f.impact_note, "key": f.key, "ch": f.ch, "evidence": evs})
    data = {"meta": meta | {"exposure": exp, "priced": priced, "generated": datetime.date.today().isoformat(), "per_doc": per_doc},
            "checks": CHECKS, "names": NAMES, "bench": bench, "comp": comp, "entities": register, "findings": findings, "passed": list(passed or []), "closed": closed}
    with open(os.path.join(os.path.dirname(__file__), "template.html"), encoding="utf-8") as fh: html = fh.read()
    with open(os.path.join(out_dir, "review.html"), "w", encoding="utf-8") as fh:
        fh.write(html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")))
    slim = dict(data); slim["findings"] = [dict(x, evidence=[{"ref": e["ref"], "text": e["text"]} for e in x["evidence"]]) for x in findings]
    with open(os.path.join(out_dir, "findings.json"), "w", encoding="utf-8") as fh: json.dump(slim, fh, indent=1, ensure_ascii=False)
    _xlsx(data, os.path.join(out_dir, "observations.xlsx"))
    return data

def _xlsx(data, path):
    meta, F = data["meta"], data["findings"]
    hdr = lambda ws, row: [setattr(c, "font", Font(bold=True, color="FFFFFF")) or setattr(c, "fill", PatternFill("solid", fgColor="1F2937")) or setattr(c, "alignment", Alignment(wrap_text=True, vertical="top")) for c in ws[row]]
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Summary"
    ws.append([f"DPR consistency review: {meta['project']}"]); ws["A1"].font = Font(bold=True, size=13)
    ws.append([f"Generated {meta['generated']}. Machine-generated observations, marked for review by the concerned officer."]); ws.append([])
    for label, val in [("Observations", len(F))] + [(s, sum(1 for f in F if f["sev"] == s)) for s in SEV_FILL] + [("Structures matched", len(data["entities"])), ("Indicative priced exposure (Rs)", round(meta["exposure"]))]:
        ws.append([label, val])
    ws.append([]); ws.append(["Document", "File", "Rows read", "Structures matched", "Observations citing it"]); hdr(ws, ws.max_row)
    for d, v in meta["per_doc"].items(): ws.append([d, v["file"], v.get("items", ""), v["structures"], v["observations"]])
    for n in meta.get("notes", []): ws.append([n])
    if data["passed"]:
        ws.append([]); ws.append(["What was checked and agrees"]); ws.cell(ws.max_row, 1).font = Font(bold=True)
        for p in data["passed"]: ws.append([p])
    for col, w in zip("ABCD", [34, 56, 18, 24]): ws.column_dimensions[col].width = w
    ws = wb.create_sheet("Observations")
    head = ["ID", "Severity", "Since last review", "Type of check", "Design chainage", "Observation", "Details", "Value in each document", "Evidence (document, page / sheet, row)", "Basis",
            "Suggested action", "Indicative impact (Rs)", "Basis of impact", "Officer decision", "Officer remarks"]
    ws.append(head); hdr(ws, 1)
    for f in F:
        ws.append([f["id"], f["sev"], f["status"], CHECKS.get(f["check"], f["check"]), ch_s(f["ch"]) if f["ch"] else "", f["title"], f["detail"], "\n".join(f"{k}: {v}" for k, v in f["values"].items()),
                   "\n".join(e["ref"] for e in f["evidence"]), f["basis"], f["action"], round(f["impact"]) if f["impact"] else None, f["impact_note"], "", ""])
        ws.cell(ws.max_row, 2).fill = PatternFill("solid", fgColor=SEV_FILL[f["sev"]])
    for col, w in zip("ABCDEFGHIJKLMNO", [7, 10, 12, 20, 12, 52, 60, 40, 44, 40, 48, 16, 36, 16, 30]): ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "F2"; ws.auto_filter.ref = ws.dimensions
    if data["closed"] is not None:
        ws = wb.create_sheet("Closed since last review"); ws.append(["Earlier ID", "Severity", "Type of check", "Observation", "Officer decision then"]); hdr(ws, 1)
        for c in data["closed"]: ws.append([c["id"], c["sev"], CHECKS.get(c["check"], c["check"]), c["title"], c["decision"]])
        for col, w in zip("ABCDE", [10, 10, 22, 90, 22]): ws.column_dimensions[col].width = w
    ws = wb.create_sheet("Structure register")
    docs = [d for d in meta["docs"] if any(d in r["docs"] for r in data["entities"])]
    ws.append(["Structure", "Design chainage"] + [f"{d}: chainage" for d in docs] + [f"{d}: span" for d in docs] + ["Absent from", "Worst observation"]); hdr(ws, 1)
    for r in data["entities"]:
        ws.append([NAMES[r["kind"]], ch_s(r["ch"])] + [ch_s(r["docs"][d]["ch"]) if d in r["docs"] else "" for d in docs] + [r["docs"][d]["span"] if d in r["docs"] else "" for d in docs]
                  + [", ".join(r["absent"]), r["sev"]])
        if r["sev"]: ws.cell(ws.max_row, ws.max_column).fill = PatternFill("solid", fgColor=SEV_FILL[r["sev"]])
    for i in range(1, ws.max_column + 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 22
    ws.freeze_panes = "C2"; ws.auto_filter.ref = ws.dimensions
    wb.save(path)
