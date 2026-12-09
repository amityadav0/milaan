"""Entity resolution along chainage, convention-aware checks, and rupee impact."""
import math, statistics, re
from collections import defaultdict
from .core import Finding, ch_s, span_sig, span_total, span_str, inr
from .sources import SB, MR, CE, PPT, TS, SA

NAMES = {"VUP": "Vehicular Underpass", "LVUP": "Light Vehicular Underpass", "PUP": "Pedestrian/Cattle Underpass", "MNB": "Minor Bridge",
         "MJB": "Major Bridge", "FLY": "Flyover", "FOB": "Foot Over Bridge", "BOXC": "Box Culvert", "PIPEC": "Pipe Culvert", "VIADUCT": "Viaduct",
         "UTURN": "Major Junction (U-turn)", "JUNC": "Minor Intersection", "GSJ": "Junction below a grade separator"}
STRUCT = ["FLY", "MJB", "MNB", "VUP", "LVUP", "PUP", "FOB", "BOXC", "PIPEC", "UTURN", "JUNC", "GSJ"]
CULVERT = ("BOXC", "PIPEC")                              # closely spaced and alike: matched within TOL only
SOFT = CULVERT + ("UTURN", "JUNC", "GSJ")                # absent or different is Major, not Critical   # items matched within TOL only, and Major rather than Critical when absent
TOL, FAR = 30, 100   # culverts are closely spaced and alike, so they are never matched beyond TOL
PRECEDENCE = [SB, CE, MR, PPT]   # assumed order of authority; stated in every action, changeable
CONS = "Annexure I(c)(iv) of the hackathon notice: structure details must be consistent across schedules, reports and drawings."

def _tot(f):
    return span_total(f.attrs["spans"]) if f.attrs.get("spans") else None

def build_entities(sources):
    ents = []
    for kind in STRUCT:
        facts = sorted([(f, d) for d, fs in sources.items() for f in fs if f.kind == kind], key=lambda x: x[0].ch)
        covering = [d for d in sources if any(f.kind == kind for f in sources[d])]
        cl = []
        for f, d in facts:
            c = cl[-1] if cl else None
            if c and f.ch - c["min"] <= TOL and d not in c["m"]: c["m"][d] = f
            else: cl.append({"min": f.ch, "m": {d: f}, "far": False})
        changed = True
        while changed:
            changed = False
            for i in range(len(cl) - 1):
                a, b = cl[i], cl[i + 1]
                if set(a["m"]) & set(b["m"]): continue
                gap = min(f.ch for f in b["m"].values()) - max(f.ch for f in a["m"].values())
                ta = {_tot(f) for f in a["m"].values()} - {None}; tb = {_tot(f) for f in b["m"].values()} - {None}
                if kind not in CULVERT and gap <= FAR and (not ta or not tb or ta & tb):
                    a["m"].update(b["m"]); a["far"] = True; del cl[i + 1]; changed = True; break
        for c in cl:
            ents.append({"kind": kind, "key": f"{kind}@{c['min']}", "ch": c["min"], "m": c["m"], "far": c["far"], "covering": covering})
    return ents

def _gov(docs):
    return next(d for d in PRECEDENCE if d in docs)

def _rate(e):
    f = e["m"].get(CE)
    return (f.attrs.get("amount"), f.attrs.get("area")) if f else (None, None)

def entity_checks(ents, sources, complete=None):
    """complete: {(document, kind): False} for tables whose rows could not all be read. Nothing is reported as
    missing from such a table: an unread row is not an absent structure."""
    out = []
    complete = complete or {}
    gsj = {d: [f for f in fs if f.kind == "GSJ"] for d, fs in sources.items()}
    for d, fs in sources.items():      # one junction scheduled in two tables of the same document
        for f in fs:
            if f.kind != "JUNC": continue
            g = next((x for x in gsj[d] if abs(x.ch - f.ch) <= TOL), None)
            if g:
                out.append(Finding("DUPLICATE", "Major", f"{d} lists the junction at {ch_s(f.ch)} twice: as a minor intersection and below a grade separator",
                    f"{f.src.where} lists it as an at-grade minor intersection; {g.src.where} lists it as an intersection below a grade-separated structure.",
                    [f.src, g.src], {f.src.where: ch_s(f.ch), g.src.where: ch_s(g.ch)}, "Keep the junction in one table only, so that its development is specified and priced once.",
                    "Internal consistency of the schedule.", None, "", f"JUNC@{f.ch}", f.ch))
    med = {}
    for k in STRUCT:
        am = [f.attrs["amount"] for f in sources.get(CE, []) if f.kind == k and f.attrs.get("amount")]
        if am: med[k] = statistics.median(am)
    for e in ents:
        k, m = e["kind"], e["m"]; nm = NAMES[k]; label = f"{nm} at {ch_s(e['ch'])}"
        ev = [f.src for f in m.values()]
        missing = [d for d in e["covering"] if d not in m and complete.get((d, k), True)]
        if k == "JUNC":      # listed under grade-separated junctions elsewhere: already reported, or simply a different table
            missing = [d for d in missing if not any(abs(x.ch - e["ch"]) <= TOL for x in gsj.get(d, []))]
        if missing:
            imp, note = None, ""
            if CE in missing and k in med: imp, note = med[k], f"No cost provision found; valued at the median estimate for a {nm} in the workbook."
            elif CE in m and SB in missing and m[CE].attrs.get("amount"): imp, note = m[CE].attrs["amount"], "Estimate carries a cost for a structure absent from Schedule B."
            out.append(Finding("XDOC-MISSING", "Major" if k in SOFT else "Critical", f"{label} is listed in {', '.join(m)} but not in {', '.join(missing)}",
                f"No {nm} within {TOL if k in CULVERT else FAR} m of this chainage was found in {', '.join(missing)}, which list{'s' if len(missing) == 1 else ''} other structures of this type.",
                ev, {d: ch_s(f.ch) for d, f in m.items()} | {d: "absent" for d in missing},
                (f"Schedule B defines the contract scope. If the structure is to be built, add it to Schedule B; if not, remove it and its cost from {', '.join(m)}."
                 if SB in missing else f"Add the structure to {', '.join(missing)}, or remove it from {', '.join(m)} if it has been dropped. {_gov(list(m))} is taken as governing."),
                CONS, imp, note, e["key"], e["ch"]))
        chs = {d: f.ch for d, f in m.items()}
        if len(set(chs.values())) > 1:
            spread = max(chs.values()) - min(chs.values())
            sev = "Minor" if spread <= 10 else "Major"
            out.append(Finding("XDOC-CHAINAGE", sev, f"{nm}: design chainage differs by {spread} m across documents ({', '.join(sorted({ch_s(c) for c in chs.values()}))})",
                "; ".join(f"{d}: {ch_s(c)}" for d, c in chs.items()) + (". Matched as one structure on type and span despite the distance; confirm." if e["far"] else "."),
                ev, {d: ch_s(c) for d, c in chs.items()}, f"Adopt one chainage in all documents; {_gov(list(m))} states {ch_s(chs[_gov(list(m))])}.", CONS, None, "", e["key"], e["ch"]))
        sp = {d: f.attrs["spans"] for d, f in m.items() if f.attrs.get("spans")}
        sigs = {d: span_sig(s) for d, s in sp.items()}
        if len(set(sigs.values())) > 1:
            tot = {d: span_total(s) for d, s in sp.items()}
            skews = [f.attrs.get("skew") for f in m.values() if f.attrs.get("skew")]
            vals = {d: f"{span_str(s)} (total {tot[d]:g} m)" for d, s in sp.items()}
            det = "; ".join(f"{d}: {v}" for d, v in vals.items()) + "."
            explained = False
            if skews and max(tot.values()) - min(tot.values()) > 0.05:
                c = math.cos(math.radians(skews[0])); lo, hi = min(tot.values()), max(tot.values())
                counts = {sum(n for n, _ in s) for s in sp.values()}
                if len(counts) == 1 and abs(lo / c - hi) / hi < 0.02 and all(abs(t - lo) < 0.05 or abs(t - hi) < 0.05 for t in tot.values()):
                    explained = True
                    out.append(Finding("CONVENTION", "Advisory", f"{label}: span stated on two conventions ({lo:g} m square, {hi:g} m along the road at {skews[0]}° skew)",
                        det + f" {lo:g} m ÷ cos {skews[0]}° = {lo / c:.2f} m, so the figures describe the same bridge. Not an error.",
                        ev, vals, "State in both documents whether spans are square or skew, to prevent misreading at bid stage.", "Arithmetic identity; no code clause relied on.", None, "", e["key"], e["ch"]))
            if not explained:
                if max(tot.values()) - min(tot.values()) <= 0.05:
                    out.append(Finding("XDOC-ARRANGEMENT", "Major", f"{label}: same total length ({min(tot.values()):g} m) but different span arrangement",
                        det + " Deck length agrees; the number of spans, and so of piers or box cells, does not.", ev, vals,
                        f"Confirm the adopted arrangement from the GAD and align the documents; {_gov(list(sp))} states {span_str(sp[_gov(list(sp))])}.", CONS,
                        None, "Same deck area, so no length-based cost difference; substructure cost may differ.", e["key"], e["ch"]))
                else:
                    imp, note = None, ""
                    amt, _ = _rate(e)
                    if amt and CE in tot and tot[CE]:
                        ref = tot.get(SB, max(tot.values())); imp = abs(ref - tot[CE]) / tot[CE] * amt
                        note = f"Estimate amount {inr(amt)} for {tot[CE]:g} m, scaled to the {abs(ref - tot[CE]):g} m difference in total length."
                    out.append(Finding("XDOC-SPAN", "Major" if k in SOFT else "Critical", f"{label}: total length differs ({', '.join(f'{t:g} m' for t in sorted(set(tot.values())))})",
                        det, ev, vals, f"Scope and estimate must describe one structure; {_gov(list(sp))} states {span_str(sp[_gov(list(sp))])}. Correct whichever is superseded.",
                        CONS, imp, note, e["key"], e["ch"]))
        sk = {d: (f.attrs.get("skew") or 0) for d, f in m.items() if f.attrs.get("has_skew_col")}
        if len(set(sk.values())) > 1:
            show = lambda v: f"{v}°" if v else "none stated"
            out.append(Finding("XDOC-SKEW", "Major", f"{label}: skew angle differs ({', '.join(show(v) for v in sorted(set(sk.values())))})",
                "; ".join(f"{d}: {show(v)}" for d, v in sk.items()) + ".", [m[d].src for d in sk], {d: show(v) for d, v in sk.items()},
                "Confirm skew from the GAD; skew changes deck area and bearing layout.", CONS, None, "", e["key"], e["ch"]))
        keys = sorted({k2 for f in m.values() for k2 in (f.attrs.get("cmp") or {})})
        for k2 in keys:
            vals = {d: f.attrs["cmp"][k2] for d, f in m.items() if k2 in (f.attrs.get("cmp") or {})}
            if len(set(vals.values())) > 1:
                show = lambda v: f"{v:g}" if isinstance(v, float) else str(v)
                out.append(Finding("XDOC-ATTR", "Major" if k2 in ("junction type", "vertical clearance (m)") else "Minor", f"{label}: {k2} differs ({', '.join(sorted({show(v) for v in vals.values()}))})",
                    "; ".join(f"{d}: {show(v)}" for d, v in vals.items()) + ".", [m[d].src for d in vals], {d: show(v) for d, v in vals.items()},
                    f"Adopt one value in all documents; {_gov(list(vals))} states {show(vals[_gov(list(vals))])}.", CONS, None, "", e["key"], e["ch"]))
        pr = {d: f.attrs["proposal"] for d, f in m.items() if f.attrs.get("proposal") in ("new", "reconstruction")}
        if len(set(pr.values())) > 1:
            out.append(Finding("XDOC-CLASS", "Major", f"{label}: classified as new construction in {', '.join(d for d, v in pr.items() if v == 'new')} and as reconstruction in {', '.join(d for d, v in pr.items() if v != 'new')}",
                "Reconstruction implies dismantling an existing structure and a traffic diversion; new construction does not.", [m[d].src for d in pr], pr,
                "Confirm against the existing-structure inventory in Schedule A and use one classification.", CONS, None, "", e["key"], e["ch"]))
    return out

def count_checks(sources, complete):
    out = []
    stated = defaultdict(list)
    for d, fs in sources.items():
        for f in fs:
            if f.kind == "COUNT": stated[f.attrs["of"]].append((f"{d}, {f.src.where}", f.attrs["n"], f.src, f.attrs.get("pop", "")))
    via = stated.pop("VIADUCT", [])
    for d, fs in sources.items():
        for f in fs:
            c = f.attrs.get("cols") if f.kind == "COUNT" else None
            if c and c["retain"] + c["widening"] + c["reconstruction"] + c["new"] != c["total"]:
                out.append(Finding("ARITH", "Minor", f"{NAMES.get(f.attrs['of'], f.attrs['of'])}: row total {c['total']} is not the sum of its columns", str(c), [f.src], c, "Correct the row.", "Arithmetic.", None, "", f"ARITH@T68@{f.attrs['of']}"))
    for kind, sts in stated.items():
        rows = []
        for lab, n, src, pop in sts:
            if kind == "MJB" and "viaducts" in pop and via:
                rows.append((lab + f" ({n} major bridges + {via[0][1]} viaducts)", n + via[0][1], src))
            else: rows.append((lab, n, src))
        if kind in STRUCT:
            for d, fs in sources.items():
                it = [f for f in fs if f.kind == kind]
                if it and complete.get((d, kind), True): rows.append((f"{d}, itemised rows", len(it), it[0].src))
        vals = sorted({n for _, n, _ in rows})
        if len(vals) > 1:
            out.append(Finding("COUNT", "Major", f"{NAMES.get(kind, kind)}: documents state {', '.join(map(str, vals))}",
                "; ".join(f"{lab}: {n}" for lab, n, _ in rows) + ".", [s for _, _, s in rows], {lab: n for lab, n, _ in rows},
                "Reconcile every summary table with the itemised schedule and state one total.", CONS, None, "", f"COUNT@{kind}"))
    return out

def cost_checks(sources):
    out = []
    ce = [f for f in sources.get(CE, []) if f.kind == "COST"]
    mr = {f.attrs["item"]: f for f in sources.get(MR, []) if f.kind == "COST"}
    pp = [f for f in sources.get(PPT, []) if f.kind == "COSTCR"]
    order = [f for f in ce if f.attrs["item"] != "TOTAL"]
    ppmap = {}
    for f in pp:
        if f.attrs["item"] == "TOTAL": ppmap["TOTAL"] = f
        elif int(f.attrs["item"]) <= len(order): ppmap[order[int(f.attrs["item"]) - 1].attrs["item"]] = f
    for f in ce:
        it, a = f.attrs["item"], f.attrs["amount"]; ev, vals, bad = [f.src], {CE: inr(a)}, False
        if it in mr:
            ev.append(mr[it].src); vals[MR] = inr(mr[it].attrs["amount"])
            if abs(mr[it].attrs["amount"] - a) > 1: bad = True
        if it in ppmap:
            ev.append(ppmap[it].src); vals[PPT] = f"Rs {ppmap[it].attrs['crore']:.2f} crore"
            if abs(round(a / 1e7, 2) - ppmap[it].attrs["crore"]) > 0.011: bad = True
        if bad:
            diff = abs(mr[it].attrs["amount"] - a) if it in mr else abs(a - ppmap[it].attrs["crore"] * 1e7)
            name = "Total civil cost" if it == "TOTAL" else f"Sub-estimate {it} ({f.attrs['name']})"
            out.append(Finding("COST-CHAIN", "Major" if diff >= 1e5 else "Minor", f"{name}: figure quoted outside the workbook differs by {inr(diff)}",
                "; ".join(f"{d}: {v}" for d, v in vals.items()) + ". The workbook is the source of the estimate; the report and presentation quote it.",
                ev, vals, "Re-issue the cost abstract in the report and presentation from the current workbook revision.",
                "Annexure I(a) of the notice: arithmetic and quantity checks; a quoted figure must equal its source.", diff, "Direct difference between the quoted and source figures.", f"COST@{it}"))
    return out

def tcs_checks(t_sb, t_ts, ents):
    out = []
    for name, rows in ((SB, t_sb), (TS, t_ts)):
        for r in rows:
            calc = r.ch_to - r.ch
            if calc != r.attrs["length"]:
                out.append(Finding("TCS-ARITH", "Major", f"TCS length is not To minus From ({name}, Sr. {r.attrs['sr']})", f"{ch_s(r.ch)} to {ch_s(r.ch_to)} is {calc} m; schedule states {r.attrs['length']} m.",
                    [r.src], {"computed": calc, "stated": r.attrs["length"]}, "Correct the length or the chainages.", "Arithmetic.", None, "", f"TCS@{name}@{r.ch}", r.ch))
        for a, b in zip(rows, rows[1:]):
            if a.ch_to != b.ch:
                gap = b.ch - a.ch_to
                out.append(Finding("TCS-CONT", "Critical", f"TCS schedule {'gap' if gap > 0 else 'overlap'} of {abs(gap)} m after {ch_s(a.ch_to)} ({name})",
                    f"Sr. {a.attrs['sr']} ends at {ch_s(a.ch_to)}; Sr. {b.attrs['sr']} starts at {ch_s(b.ch)}.", [a.src, b.src], {"gap_m": gap},
                    "Every metre of the project must carry exactly one cross-section.", "Schedule B clause 2.10: typical cross-sections by design chainage.", None, "", f"TCSGAP@{name}@{a.ch_to}", a.ch_to))
    if t_sb and t_ts:
        A = {(r.ch, r.ch_to): r for r in t_sb}; B = {(r.ch, r.ch_to): r for r in t_ts}
        for k, r in A.items():
            o = B.get(k)
            if o is None:
                out.append(Finding("TCS-XDOC", "Major", f"TCS stretch {ch_s(k[0])}–{ch_s(k[1])} ({r.attrs['tcs']}) is in {SB} but has no identical stretch in {TS}", "", [r.src], {}, "Reconcile the two TCS schedules.", CONS, None, "", f"TCSX@{k[0]}", k[0]))
            elif o.attrs["tcs"] != r.attrs["tcs"]:
                out.append(Finding("TCS-XDOC", "Critical", f"TCS type differs for {ch_s(k[0])}–{ch_s(k[1])}: {r.attrs['tcs']} against {o.attrs['tcs']}", f"{SB}: {r.attrs['tcs']}; {TS}: {o.attrs['tcs']}.", [r.src, o.src],
                    {SB: r.attrs["tcs"], TS: o.attrs["tcs"]}, "Confirm the governing cross-section; pavement and wall quantities follow it.", CONS, None, "", f"TCSX@{k[0]}", k[0]))
        for k, r in B.items():
            if k not in A:
                out.append(Finding("TCS-XDOC", "Major", f"TCS stretch {ch_s(k[0])}–{ch_s(k[1])} ({r.attrs['tcs']}) is in {TS} but has no identical stretch in {SB}", "", [r.src], {}, "Reconcile the two TCS schedules.", CONS, None, "", f"TCSX@{k[0]}", k[0]))
    want = {"VUP": ("TCS-8", "TCS-9"), "LVUP": ("TCS-8", "TCS-9"), "FLY": ("TCS-13",)}
    for e in ents:
        f = e["m"].get(SB)
        if e["kind"] not in want or not f or not t_sb: continue
        segs = [t for t in t_sb if t.ch <= f.ch <= t.ch_to]
        if not segs:
            out.append(Finding("PLACE", "Critical", f"{NAMES[e['kind']]} at {ch_s(f.ch)} lies outside the TCS schedule", "", [f.src], {}, "Extend the TCS schedule or correct the chainage.", "Schedule B clause 2.10.", None, "", e["key"], f.ch))
        elif not any(t.attrs["tcs"].startswith(want[e["kind"]]) for t in segs):
            s = segs[0]
            out.append(Finding("PLACE", "Major", f"{NAMES[e['kind']]} at {ch_s(f.ch)} sits in a stretch assigned {s.attrs['tcs']}, not a structure-approach cross-section",
                f"Schedule B lists the structure at {ch_s(f.ch)}. Its own TCS table assigns {s.attrs['tcs']} to {ch_s(s.ch)}–{ch_s(s.ch_to)}. Other structures of this type sit in the {' / '.join(want[e['kind']])} series.",
                [f.src, s.src], {"structure": ch_s(f.ch), "TCS": s.attrs["tcs"]}, "Check approach length, RS-wall extent and slip roads at this location against the TCS schedule.",
                "Internal consistency of Schedule B: clause 2.9 (structures) against clause 2.10 (cross-sections).", None, "Approach walls and slip roads may be unpriced; not valued.", e["key"], f.ch))
    return out

def tcs_quantity(sources, t_sb, passed):
    """Length of each cross-section type: Schedule B's TCS table against the estimate's lane-configuration sheet."""
    out = []
    lane = {f.attrs["tcs"]: f for f in sources.get(CE, []) if f.kind == "LANE"}
    if not lane or not t_sb: return out
    sched = defaultdict(list)
    for t in t_sb: sched[t.attrs["tcs"]].append(t)
    same = 0
    for k in sorted(set(lane) | set(sched)):
        a = sum(t.attrs["length"] for t in sched.get(k, [])); f = lane.get(k); b = f.attrs["total"] if f else 0
        if abs(a - b) < 0.5: same += 1; continue
        ev = ([f.src] if f else []) + [t.src for t in sched.get(k, [])[:3]]
        out.append(Finding("TCS-QTY", "Critical" if abs(a - b) >= 100 else "Major", f"{k}: Schedule B totals {a:g} m, the estimate is built on {b:g} m",
            f"Schedule B assigns {k} to {len(sched.get(k, []))} stretch(es) totalling {a:g} m. The estimate's lane-configuration sheet uses {b:g} m for {k}. Pavement, earthwork and drain quantities follow this length.",
            ev, {SB: f"{a:g} m", CE: f"{b:g} m", "difference": f"{a - b:+g} m"}, "Recompute the quantities on the scheduled length, or correct the schedule.",
            "Annexure I(a) of the notice: quantity checks; estimate quantities must follow the scheduled cross-sections.", None, "Not valued: the rate per metre differs by cross-section.", f"TCSQ@{k}"))
    if same: passed.append(f"Cross-section lengths: {same} of {len(set(lane) | set(sched))} TCS types have the same total length in Schedule B and in the estimate's lane-configuration sheet.")
    return out

def passed_checks(ents, F, sources, t_sb, t_ts, passed):
    """Plain statements of what was checked and found consistent. A reviewer needs these as much as the differences."""
    bad = {f.key for f in F if f.check != "CONVENTION"}
    for kind in STRUCT:
        es = [e for e in ents if e["kind"] == kind and len(e["m"]) >= 2]
        if not es: continue
        ok = sum(1 for e in es if e["key"] not in bad); docs = sorted({d for e in es for d in e["m"]}, key=lambda d: PRECEDENCE.index(d) if d in PRECEDENCE else 9)
        passed.append(f"{NAMES[kind]}: {ok} of {len(es)} agree in every document that lists them ({', '.join(docs)}).")
    if t_sb and t_ts and not any(f.check == "TCS-XDOC" for f in F):
        passed.append(f"TCS schedule: all {len(t_sb)} stretches in Schedule B match the standalone TCS schedule in limits and type.")
    if t_sb and not any(f.check in ("TCS-CONT", "TCS-ARITH") for f in F):
        passed.append(f"TCS schedule: continuous from start to end with no gap or overlap; every length equals To minus From ({sum(t.attrs['length'] for t in t_sb) / 1000:.3f} km).")
    ce = [f for f in sources.get(CE, []) if f.kind == "COST" and f.attrs["item"] != "TOTAL"]
    if ce and (MR in sources or PPT in sources):
        diff = sum(1 for f in F if f.check == "COST-CHAIN" and f.key != "COST@TOTAL")
        passed.append(f"Cost abstract: {len(ce) - diff} of {len(ce)} sub-estimate lines are quoted correctly outside the workbook.")
    return passed

def range_checks(sources, t_sb, passed):
    """A Schedule B table that gives a stretch and names its cross-section must agree with the TCS schedule for that stretch."""
    out = []
    rows = [f for f in sources.get(SB, []) if f.kind == "RANGE"]
    if not rows or not t_sb: return out
    ok = 0
    for f in rows:
        segs = [t for t in t_sb if t.ch < f.ch_to and t.ch_to > f.ch]
        same = sum(min(t.ch_to, f.ch_to) - max(t.ch, f.ch) for t in segs if t.attrs["tcs"] == f.attrs["tcs"]); span = f.ch_to - f.ch
        lens = f.attrs.get("lens") or []
        if lens and span not in lens:
            fit = [t for t in t_sb if t.attrs["tcs"] == f.attrs["tcs"] and t.ch_to - t.ch in lens and (t.ch == f.ch or t.ch_to == f.ch_to)]
            hint = f" The TCS schedule has {ch_s(fit[0].ch)}–{ch_s(fit[0].ch_to)} as {f.attrs['tcs']}, which is {fit[0].ch_to - fit[0].ch} m: one chainage in this row looks mistyped." if fit else ""
            out.append(Finding("RANGE-LEN", "Major" if fit else "Minor", f"{ch_s(f.ch)}–{ch_s(f.ch_to)} in {f.src.where}: the row states {' / '.join(map(str, lens))} m but its chainages are {span} m apart",
                f"{f.src.where}, row {f.attrs['sr']}: To minus From is {span} m; the length stated is {' / '.join(map(str, lens))} m." + hint, [f.src] + [t.src for t in fit[:1]],
                {"From–To": f"{span} m", "Stated length": " / ".join(map(str, lens)) + " m"}, "Correct the chainage or the length in this row.", "Arithmetic within one row of Schedule B.", None, "", f"RANGELEN@{f.ch}@{f.src.where}", f.ch))
            if fit and same == fit[0].ch_to - fit[0].ch: continue            # one typo explains both; do not report it twice
        if same == span: ok += 1; continue
        other = sorted({t.attrs["tcs"] for t in segs if t.attrs["tcs"] != f.attrs["tcs"]})
        covered = sum(min(t.ch_to, f.ch_to) - max(t.ch, f.ch) for t in segs)
        types = {t.attrs["tcs"] for t in t_sb}
        what = (f"the TCS schedule has no type of that name (it has {', '.join(sorted(x for x in types if x.startswith(f.attrs['tcs'])) or sorted(other))})" if f.attrs["tcs"] not in types
                else f"the TCS schedule assigns {', '.join(other)} to {span - same} m of it" if other else f"{span - covered} m of it lies outside the TCS schedule")
        out.append(Finding("RANGE-TCS", "Major", f"{ch_s(f.ch)}–{ch_s(f.ch_to)} is stated as {f.attrs['tcs']} in {f.src.where}, but {what}",
            f"{f.src.where} gives this stretch as {f.attrs['tcs']}. In the TCS schedule: " + "; ".join(f"{ch_s(t.ch)}–{ch_s(t.ch_to)} {t.attrs['tcs']}" for t in segs[:6]) + ("…" if len(segs) > 6 else "") + ".",
            [f.src] + [t.src for t in segs if t.attrs["tcs"] != f.attrs["tcs"]][:3], {f.src.where: f.attrs["tcs"], "TCS schedule": ", ".join(sorted({t.attrs["tcs"] for t in segs})) or "none"},
            "Make the stretch limits and cross-section agree in both tables of Schedule B.", "Internal consistency of Schedule B: the table concerned against the TCS schedule.", None, "", f"RANGE@{f.ch}@{f.src.where}", f.ch))
    if ok: passed.append(f"Stretch tables in Schedule B: {ok} of {len(rows)} stretches that name a cross-section agree with the TCS schedule.")
    return out

def internal_checks(sources):
    """Checks inside one document: a junction below a grade separator needs a structure there, and structures of
    one type normally share one vertical clearance."""
    out = []
    for d, fs in sources.items():
        st = [f for f in fs if f.kind in ("VUP", "LVUP", "PUP", "SVUP", "FLY")]
        if st:
            for g in (f for f in fs if f.kind == "GSJ"):
                near = min(st, key=lambda x: abs(x.ch - g.ch)); dist = abs(near.ch - g.ch)
                if dist == 0: continue
                if dist <= FAR:
                    out.append(Finding("INTERNAL", "Minor" if dist <= 10 else "Major", f"{d}: junction below a grade separator at {ch_s(g.ch)}, but the {NAMES[near.kind]} is at {ch_s(near.ch)}",
                        f"The junction table and the structure table of the same document differ by {dist} m for what should be one location.", [g.src, near.src],
                        {g.src.where: ch_s(g.ch), near.src.where: ch_s(near.ch)}, "Use the structure's chainage in the junction table.", "Internal consistency of the document.", None, "", f"GSJ@{g.ch}@{d}", g.ch))
                else:
                    out.append(Finding("INTERNAL", "Major", f"{d}: junction below a grade separator at {ch_s(g.ch)}, but no grade-separated structure is listed there",
                        f"The nearest underpass or flyover in the same document is the {NAMES[near.kind]} at {ch_s(near.ch)}, {dist} m away.", [g.src, near.src],
                        {g.src.where: ch_s(g.ch), "nearest structure": ch_s(near.ch)}, "Confirm whether a structure is proposed here; correct the junction table or add the structure.",
                        "Internal consistency of the document.", None, "", f"GSJ@{g.ch}@{d}", g.ch))
        for kind in ("VUP", "LVUP", "PUP", "SVUP"):
            rows = [f for f in fs if f.kind == kind and "vertical clearance (m)" in (f.attrs.get("cmp") or {})]
            if len(rows) < 4: continue
            vals = [f.attrs["cmp"]["vertical clearance (m)"] for f in rows]; mode = max(set(vals), key=vals.count)
            if vals.count(mode) < 0.7 * len(vals): continue
            for f in rows:
                v = f.attrs["cmp"]["vertical clearance (m)"]
                if v != mode:
                    out.append(Finding("INTERNAL", "Major" if v < mode else "Advisory", f"{d}: {NAMES[kind]} at {ch_s(f.ch)} has {v:g} m vertical clearance; the other {vals.count(mode)} have {mode:g} m",
                        "A clearance below the value used for the rest of the type needs a stated reason." if v < mode else "A clearance above the value used for the rest of the type; confirm it is intended.",
                        [f.src], {"this structure": f"{v:g} m", "others of this type": f"{mode:g} m"}, "Confirm the clearance against the manual and the GAD.",
                        "Internal consistency of the document; the document's own prevailing value is the reference, no code clause is cited.", None, "", f"{kind}@{f.ch}", f.ch))
    return out

def existing_checks(sources, complete, passed):
    """The existing road: do the documents agree on what is there, and is every existing structure given a treatment?"""
    out = []
    EX = {"MJB": "major bridges", "MNB": "minor bridges", "BOXC": "box culverts", "PIPEC": "pipe culverts (including canal syphons)"}
    st = defaultdict(list)                       # kind -> [(label, n, src)]
    sa = sources.get(SA, [])
    summ = {f.attrs["of"]: f for f in sa if f.kind == "EXSUM"}
    for k in EX:
        rows = [f for f in sa if f.kind == "EXIST" and f.attrs["of"] == k]
        if rows: st[k].append((f"{SA}, rows listed", len(rows), rows[0].src))
        if k in summ:
            n = summ[k].attrs["n"] + (summ["SYPHON"].attrs["n"] if k == "PIPEC" and "SYPHON" in summ else 0)
            st[k].append((f"{SA}, its own summary" + (" (pipe culverts + canal syphons)" if k == "PIPEC" and "SYPHON" in summ else ""), n, summ[k].src))
    for d, fs in sources.items():
        for f in fs:
            if f.kind == "EXCOUNT": st[f.attrs["of"]].append((f"{d}, {f.src.where}", f.attrs["n"], f.src))
    for k, rows in st.items():
        vals = sorted({n for _, n, _ in rows})
        if len(vals) > 1:
            out.append(Finding("EXIST-COUNT", "Major", f"Existing {EX[k]}: documents state {', '.join(map(str, vals))}",
                "; ".join(f"{lab}: {n}" for lab, n, _ in rows) + ". Schedule A defines the Site handed over, so its table and summary must agree with each other and with the report.",
                [s for _, _, s in rows], {lab: n for lab, n, _ in rows}, "Reconcile the existing-structure inventory; correct Schedule A's summary or its table.", CONS, None, "", f"EXIST@{k}"))
        elif len(rows) > 1: passed.append(f"Existing {EX[k]}: {vals[0]} in every statement ({len(rows)} statements).")
    cols = {f.attrs["of"]: f for f in sources.get(MR, []) if f.kind == "COUNT" and f.attrs.get("cols")}
    def existing(k):                              # the report's own figure first: like with like
        r = [x for x in st.get(k, []) if x[0].startswith(MR)] or st.get(k, [])
        return r[0] if r else None
    for k in ("MJB", "MNB"):
        if k in cols and existing(k):
            c = cols[k].attrs["cols"]; acc = c["retain"] + c["widening"] + c["reconstruction"]; lab, n, src = existing(k)
            if acc != n:
                out.append(Finding("EXIST-ACCOUNT", "Major", f"Existing {EX[k]}: {n} exist, but the improvement table treats {acc}",
                    f"{lab}: {n}. {cols[k].src.ref()} gives {c['retain']} retained, {c['widening']} widened and {c['reconstruction']} reconstructed, which is {acc}. "
                    "Every existing structure should have exactly one treatment.", [src, cols[k].src], {"existing": n, "retained": c["retain"], "widened": c["widening"], "reconstructed": c["reconstruction"]},
                    "List each existing structure with its treatment (retain, widen, reconstruct or abandon) and make the totals agree.", CONS, None, "", f"EXACC@{k}"))
            else: passed.append(f"Existing {EX[k]}: all {n} are given a treatment in the report's improvement table.")
    if "BOXC" in cols and existing("BOXC") and existing("PIPEC"):
        acc = sum(cols[k].attrs["cols"][x] for k in ("BOXC", "PIPEC") if k in cols for x in ("retain", "widening", "reconstruction")); n = existing("BOXC")[1] + existing("PIPEC")[1]
        if acc != n:
            out.append(Finding("EXIST-ACCOUNT", "Major", f"Existing culverts: {n} exist, but the improvement table treats {acc}",
                f"The report states {existing('BOXC')[1]} box and {existing('PIPEC')[1]} pipe culverts on the existing road. Its improvement table retains, widens or reconstructs {acc} culverts in all. "
                f"The other {abs(n - acc)} have no stated treatment; they may lie on bypassed or realigned stretches, but the DPR does not say so.",
                [existing("BOXC")[2], cols["BOXC"].src], {"existing culverts": n, "treated": acc, "difference": n - acc},
                "State the treatment of every existing culvert, including those abandoned on bypassed stretches.", CONS, None, "", "EXACC@CULV"))
    sbf = sources.get(SB, [])
    for k in ("MNB", "MJB", "BOXC", "PIPEC"):       # the report's new / reconstruction split against Schedule B's tables
        if k not in cols or not complete.get((SB, k), True): continue
        c = cols[k].attrs["cols"]; it = [f for f in sbf if f.kind == k]
        if not it: continue
        got = {"reconstruction": sum(1 for f in it if f.attrs.get("proposal") == "reconstruction"), "new": sum(1 for f in it if f.attrs.get("proposal") == "new")}
        if got["reconstruction"] + got["new"] != len(it): continue
        if (got["reconstruction"], got["new"]) != (c["reconstruction"], c["new"]):
            out.append(Finding("COUNT-SPLIT", "Minor" if got["reconstruction"] + got["new"] == c["reconstruction"] + c["new"] else "Major",
                f"{NAMES[k]}: report has {c['reconstruction']} reconstructed and {c['new']} new; Schedule B lists {got['reconstruction']} and {got['new']}",
                f"{cols[k].src.ref()}: reconstruction {c['reconstruction']}, new construction {c['new']}. Schedule B's tables: reconstruction {got['reconstruction']}, new {got['new']}."
                + (" The totals agree; the split does not." if got["reconstruction"] + got["new"] == c["reconstruction"] + c["new"] else ""),
                [cols[k].src, it[0].src], {MR: f"{c['reconstruction']} reconstruction + {c['new']} new", SB: f"{got['reconstruction']} reconstruction + {got['new']} new"},
                "Classify each structure the same way in both documents.", CONS, None, "", f"SPLIT@{k}"))
    return out

def misc_checks(sources, t_sb, limits):
    out = []
    lo, hi = limits
    for f in sources.get(PPT, []):
        if f.kind == "PPTCH" and not (lo - 5000 <= f.ch <= hi + 5000):
            out.append(Finding("LEFTOVER", "Major", f"Presentation slide {f.src.page} carries a chainage from outside the project ({ch_s(f.ch)})",
                f"Project limits are {ch_s(lo)} to {ch_s(hi)}. Text on the slide: \"{f.src.text[:150]}\".", [f.src], {"chainage": ch_s(f.ch)},
                "Remove text carried over from another project before the presentation goes to the committee.", "Document hygiene; no clause relied on.", None, "", f"LEFT@{f.src.page}"))
    seen = set(); out = [x for x in out if not (x.key in seen or seen.add(x.key))]
    xt = [f for f in sources.get(CE, []) if f.kind == "XTCS"]
    if xt and t_sb:
        bounds = {t.ch for t in t_sb} | {t.ch_to for t in t_sb}
        hit = sum(1 for f in xt if f.ch in bounds and f.ch_to in bounds)
        if hit / len(xt) < 0.5:
            out.append(Finding("LEFTOVER", "Advisory", f"Cost workbook has a {xt[0].attrs['state']} 'TCS Schedule' sheet that does not match the project's TCS schedule ({hit} of {len(xt)} rows agree)",
                f"Example row: {xt[0].src.text}. The sheet appears to be carried over from another project or an old revision.", [f.src for f in xt[:2]], {"rows": len(xt), "matching": hit},
                "Confirm no live formula reads this sheet, then delete it.", "Document hygiene; no clause relied on.", None, "", "LEFT@XTCS"))
    for f in sources.get(CE, []):
        if f.kind == "HARDCODED":
            out.append(Finding("HARDCODED", "Advisory", f"Sub-estimate {f.attrs['item']} ({f.attrs['name']}) is a typed figure of {inr(f.attrs['amount'])}, not a formula",
                f"{f.attrs['formulas']} other lines of the cost summary are formulas that read their own sub-estimate sheet. This line is a number typed into the summary, so no measurement sheet supports it.",
                [f.src], {"amount": inr(f.attrs["amount"])}, "Attach the basis of this amount (quotation, rate analysis or sub-estimate), or mark it as a lump-sum provision.",
                "Annexure I(a) of the notice: arithmetic and quantity checks; every estimate line should trace to its measurement.", None, "", f"HARD@{f.attrs['item']}"))
        if f.kind == "WBMETA" and f.attrs["hidden"]:
            h = f.attrs["hidden"]
            out.append(Finding("HIDDEN", "Advisory", f"Cost workbook has {len(h)} hidden sheets out of {f.attrs['sheets']}",
                "Hidden sheets include: " + ", ".join(h[:12]) + ("…" if len(h) > 12 else "") + ". Hidden sheets can feed visible totals without being reviewed.", [f.src], {"hidden": len(h)},
                "Submit a workbook with superseded sheets removed, or list which hidden sheets are live.", "Document hygiene; no clause relied on.", None, "", "HIDDEN"))
    tl = sum(t.attrs["length"] for t in t_sb) / 1000 if t_sb else None
    ln = defaultdict(list)   # only three-decimal statements are compared; a two-decimal figure is a rounding of either
    for d, fs in sources.items():
        for f in fs:
            if f.kind == "LENGTH" and len(f.attrs.get("raw", "").split(".")[-1]) == 3 and (tl is None or abs(f.attrs["km"] - tl) < 0.05): ln[f.attrs["raw"]].append(f)
    if len(ln) > 1:
        ks = sorted(ln)
        out.append(Finding("LENGTH", "Minor", f"Design length is stated as {' and '.join(k + ' km' for k in ks)}",
            "; ".join(f"{k} km: {ln[k][0].src.ref()}" for k in ks) + (f". The TCS schedule in Schedule B sums to {tl:.3f} km." if tl else "."), [ln[k][0].src for k in ks],
            {k + " km": ", ".join(sorted({f.src.doc for f in ln[k]})) for k in ks}, "State one design length and one end chainage throughout.", CONS, None, "", "LENGTH"))
    for d in (SB, PPT):
        for f in sources.get(d, []):
            if f.attrs.get("total_len") and f.attrs.get("spans"):
                calc = span_total(f.attrs["spans"])
                if abs(calc - f.attrs["total_len"]) > 0.05:
                    out.append(Finding("ARITH", "Minor", f"{NAMES[f.kind]} at {ch_s(f.ch)}: {span_str(f.attrs['spans'])} = {calc:g} m, stated {f.attrs['total_len']:g} m", "", [f.src],
                        {"computed": calc, "stated": f.attrs["total_len"]}, "Correct the span or the total.", "Arithmetic.", None, "", f"ARITH@{f.kind}@{f.ch}", f.ch))
    return out

def completeness(sources):
    """Row-capture check: within each itemised table the serial numbers must run without gaps."""
    res, ok = [], {}
    for d, fs in sources.items():
        by = defaultdict(list)
        for f in fs:
            if f.kind in STRUCT: by[f.src.where].append(f)
        for w, rows in by.items():
            srs = sorted({int(float(f.attrs["sr"])) for f in rows if re.fullmatch(r"\d+(\.0)?", str(f.attrs.get("sr", "")))})
            if not srs: continue
            exp = max(srs) - min(srs) + 1
            res.append({"doc": d, "table": w, "rows": len(rows), "expected": exp, "missing_sr": [x for x in range(min(srs), max(srs) + 1) if x not in srs]})
            if len(srs) < exp:
                for k in {f.kind for f in rows}: ok[(d, k)] = False
    return res, ok

def group_class(F):
    """Collapse a classification difference that repeats in the same pattern across many structures into one finding."""
    pat = defaultdict(list)
    for f in F:
        if f.check == "XDOC-CLASS": pat[tuple(sorted(f.values.items()))].append(f)
    out = [f for f in F if f.check != "XDOC-CLASS"]
    for k, fs in pat.items():
        if len(fs) < 5: out += fs; continue
        d = dict(k); new = [x for x, v in d.items() if v == "new"]; rec = [x for x, v in d.items() if v != "new"]
        names = ", ".join(f.title.split(":")[0].replace(" at ", " ") for f in fs)
        ev = [e for f in fs[:3] for e in f.evidence]
        out.append(Finding("XDOC-CLASS", "Major", f"{len(fs)} bridges are new construction in {', '.join(new)} and reconstruction in {', '.join(rec)}",
            f"Same pattern at: {names}. Reconstruction implies dismantling an existing structure and a traffic diversion; new construction does not. A repeated pattern suggests one column was filled by default.",
            ev, {"structures": len(fs)} | d, "Confirm each against the existing-structure inventory in Schedule A and use one classification in all documents.", CONS, None, "", "CLASS@pattern", fs[0].ch))
    return out

PASSED = []   # filled by the latest run_checks call

def compare_with_previous(F, previous):
    """Mark each observation as new or still open against an earlier run's findings, and list those now closed.
    Observations are matched on what they are about (check type and subject), not on their serial number."""
    old = {(p["check"], p["key"]): p for p in previous if p.get("key")}
    now = set()
    for f in F:
        k = (f.check, f.key); now.add(k)
        f.values["_status"] = "still open" if k in old else "new"
    closed = [{"id": p.get("id", ""), "sev": p.get("sev", ""), "check": p["check"], "title": p.get("title", ""), "decision": p.get("decision", "")} for k, p in old.items() if k not in now]
    return closed

def run_checks(sources, t_sb, t_ts, limits):
    sources = {d: fs for d, fs in sources.items()}
    ents = build_entities({d: [f for f in fs if f.kind in STRUCT] for d, fs in sources.items()})
    comp, ok = completeness(sources)
    passed = []
    F = entity_checks(ents, sources, ok) + count_checks(sources, ok) + cost_checks(sources) + tcs_checks(t_sb, t_ts, ents) + tcs_quantity(sources, t_sb, passed) + internal_checks(sources) + range_checks(sources, t_sb, passed) + existing_checks(sources, ok, passed) + misc_checks(sources, t_sb, limits)
    F = group_class(F)
    for c in comp:
        if c["missing_sr"]:
            first = next(f for f in sources[c["doc"]] if f.kind in STRUCT and f.src.where == c["table"])
            n = c["missing_sr"]
            F.append(Finding("UNREAD", "Advisory", f"{c['doc']}, {c['table']}: serial number{'s' if len(n) > 1 else ''} {', '.join(map(str, n))} not found",
                f"{c['rows']} rows were read; the serial numbers run to {c['rows'] + len(n)}. Either the row is absent or misnumbered in the document, or it is laid out in a way the reader does not handle. "
                "Because of this, nothing is reported as missing from this table.", [first.src], {"rows read": c["rows"], "serials missing": ", ".join(map(str, n))},
                "Check the table in the document; correct the numbering or restore the row.", "Completeness of the source table.", None, "", f"UNREAD@{c['doc']}@{c['table']}"))
    PASSED[:] = passed_checks(ents, F, sources, t_sb, t_ts, passed)
    order = {"Critical": 0, "Major": 1, "Minor": 2, "Advisory": 3}
    F.sort(key=lambda f: (order[f.severity], -(f.impact or 0), f.ch or 0))
    for i, f in enumerate(F, 1): f.values["_id"] = f"F{i:03d}"
    return ents, F, comp
