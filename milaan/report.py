import json, os, datetime
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill
from .core import inr, ch_s
from .evidence import snippet
from .engine import NAMES

CHECKS = {"XDOC-SPAN": "Span / length mismatch", "XDOC-ARRANGEMENT": "Span arrangement", "XDOC-MISSING": "Structure missing", "XDOC-CHAINAGE": "Chainage drift",
          "XDOC-SKEW": "Skew angle", "XDOC-CLASS": "Classification", "COUNT": "Count contradiction", "COST-CHAIN": "Cost transcription", "TCS-ARITH": "TCS arithmetic",
          "TCS-CONT": "TCS continuity", "TCS-XDOC": "TCS schedule mismatch", "PLACE": "Placement logic", "LEFTOVER": "Leftover content", "HIDDEN": "Hidden sheets",
          "LENGTH": "Length statement", "ARITH": "Arithmetic", "CONVENTION": "Explained difference"}

def build(F, ents, comp, bench, meta, paths, out_dir):
    cache = {}
    def ev(s):
        k = (s.doc, s.page, s.line, s.where, s.text[:60])
        if k not in cache:
            img = snippet(paths[s.doc], s.page, s.text) if s.page and paths.get(s.doc, "").lower().endswith(".pdf") else None
            cache[k] = {"ref": s.ref(), "text": s.text[:260], "img": img}
        return cache[k]
    seen = {}
    for f in F:
        if f.impact and f.key != "COST@TOTAL": seen[f.key] = max(seen.get(f.key, 0), f.impact)   # the total is the net of its lines
    data = {"meta": meta | {"exposure": sum(seen.values()), "priced": len(seen), "generated": datetime.date.today().isoformat()},
            "checks": CHECKS, "names": NAMES, "bench": bench, "comp": comp,
            "entities": [{"key": e["key"], "kind": e["kind"], "ch": e["ch"], "docs": {d: f.ch for d, f in e["m"].items()}} for e in ents],
            "findings": [{"id": f.values.get("_id"), "sev": f.severity, "check": f.check, "title": f.title, "detail": f.detail,
                          "values": {k: v for k, v in f.values.items() if k != "_id"}, "action": f.action, "basis": f.basis,
                          "impact": f.impact, "impact_note": f.impact_note, "key": f.key, "ch": f.ch, "evidence": [ev(s) for s in f.evidence[:6]]} for f in F]}
    with open(os.path.join(os.path.dirname(__file__), "template.html"), encoding="utf-8") as fh: html = fh.read()
    html = html.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(out_dir, "review.html"), "w", encoding="utf-8") as fh: fh.write(html)
    json.dump({k: v for k, v in data.items() if k != "findings"} | {"findings": [{k: v for k, v in x.items() if k != "evidence"} | {"evidence": [{"ref": e["ref"], "text": e["text"]} for e in x["evidence"]]} for x in data["findings"]]},
              open(os.path.join(out_dir, "findings.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Observations"
    head = ["ID", "Severity", "Type of check", "Observation", "Details", "Value in each document", "Evidence (document, page / sheet, row)", "Basis", "Suggested action",
            "Indicative impact (Rs)", "Basis of impact", "Officer decision", "Officer remarks"]
    ws.append([f"DPR consistency review: {meta['project']}"]); ws.append([f"Generated {data['meta']['generated']}. Machine-generated observations, marked for review by the concerned officer."]); ws.append([]); ws.append(head)
    for c in ws[4]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F2937"); c.alignment = Alignment(wrap_text=True, vertical="top")
    ws["A1"].font = Font(bold=True, size=13)
    for f in data["findings"]:
        ws.append([f["id"], f["sev"], CHECKS.get(f["check"], f["check"]), f["title"], f["detail"], "\n".join(f"{k}: {v}" for k, v in f["values"].items()),
                   "\n".join(e["ref"] for e in f["evidence"]), f["basis"], f["action"], round(f["impact"]) if f["impact"] else None, f["impact_note"], "", ""])
    for col, w in zip("ABCDEFGHIJKLM", [7, 10, 20, 52, 60, 40, 44, 40, 48, 16, 36, 16, 30]): ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=5):
        for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A5"
    wb.save(os.path.join(out_dir, "observations.xlsx"))
    return data
