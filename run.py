import sys, json, os, collections
from milaan.pipeline import load, FILES
from milaan.engine import run_checks, PRECEDENCE
from milaan import bench, report
from milaan.core import inr
D, OUT = sys.argv[1], sys.argv[2]; os.makedirs(OUT, exist_ok=True)
sources, t_sb, t_ts, limits = load(D, os.path.join(OUT, "cache"))
ents, F, comp = run_checks(sources, t_sb, t_ts, limits)
B = bench.run(sources, t_sb, t_ts, limits, n=int(os.environ.get("BENCH_N", "300")))
meta = {"project": "NH-753B, GJ/MH Border – Sagbara – Dediapada – Netrang (four-laning, HAM)", "lo": t_sb[0].ch, "hi": t_sb[-1].ch_to, "docs": list(sources),
        "precedence": " over ".join(PRECEDENCE),
        "limits": ["Reads Schedule B, the main report, the cost workbook, the PATSC presentation and the TCS schedule. Schedules A, C and D, the traffic and pavement reports, the drawings and the alignment file are not yet checked.",
                   "Culverts, junctions, service roads, drains and retaining walls are not yet reconciled item by item.",
                   "Rupee figures are indicative: they scale the workbook's own amount for a structure and ignore substructure, approaches and walls.",
                   "The order of authority between documents is an assumption and should be confirmed by NHAI.",
                   "The span-convention explanation (square against skew span) is arithmetic; a bridge engineer should confirm it before it is relied on.",
                   "No IRC or MoRTH clause is cited, because none has been verified against the code text. Code-compliance checks are future work.",
                   "Table parsers were written against this DPR's layout. A second DPR will need its table captions mapped before the same accuracy can be claimed."]}
data = report.build(F, ents, comp, B, meta, {k: os.path.join(D, v) for k, v in FILES.items()}, OUT)
print("entities", len(ents), "| findings", len(F), dict(collections.Counter(f.severity for f in F)), dict(collections.Counter(f.check for f in F)))
print("exposure", inr(data["meta"]["exposure"]), "| bench", json.dumps(B))
print("images", sum(1 for f in data["findings"] for e in f["evidence"] if e["img"]), "of", sum(len(f["evidence"]) for f in data["findings"]), "| html KB", os.path.getsize(os.path.join(OUT, "review.html")) // 1024)
print("incomplete:", [c for c in comp if c["rows"] != c["expected"]])
