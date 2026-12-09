"""Seeded-error benchmark: inject one known error into the extracted facts, rerun the checks, see if it is reported."""
import copy, random
from collections import Counter
from .engine import run_checks, STRUCT, build_entities

EXPECT = {"shift": {"XDOC-CHAINAGE", "XDOC-MISSING"}, "span": {"XDOC-SPAN", "XDOC-ARRANGEMENT", "CONVENTION"}, "drop": {"XDOC-MISSING"},
          "skew": {"XDOC-SKEW"}, "cost": {"COST-CHAIN"}, "count": {"COUNT"}}

def _sig(F):
    return {(f.check, f.title, f.detail) for f in F}

def run(sources, t_sb, t_ts, limits, n=300, seed=7):
    rnd = random.Random(seed)
    base = _sig(run_checks(sources, t_sb, t_ts, limits)[1])
    ents = build_entities({d: [f for f in fs if f.kind in STRUCT] for d, fs in sources.items()})
    multi = [(d, f) for e in ents if len(e["m"]) >= 2 for d, f in e["m"].items()]
    res, noise = Counter(), []
    if not multi: return None                      # nothing is listed in two documents, so there is nothing to seed
    for _ in range(n):
        typ = rnd.choice(list(EXPECT))
        S = copy.deepcopy(sources)
        d, f0 = rnd.choice(multi)
        idx = sources[d].index(f0); f = S[d][idx]
        if typ == "shift": f.ch += rnd.choice([-20, -10, -5, 5, 10, 20])
        elif typ == "span":
            if not f.attrs.get("spans"): continue
            n0, l0 = f.attrs["spans"][0]; f.attrs["spans"] = [(n0 + 1, l0)] + list(f.attrs["spans"][1:])
        elif typ == "drop":
            gone = S[d][idx]; del S[d][idx]
            for x in S[d]:      # a genuine omission leaves the table's serial numbers continuous
                try:
                    if x.src.where == gone.src.where and x.kind in STRUCT and float(x.attrs["sr"]) > float(gone.attrs["sr"]): x.attrs["sr"] = float(x.attrs["sr"]) - 1
                except (TypeError, ValueError, KeyError): pass
        elif typ == "skew":
            if not f.attrs.get("has_skew_col"): continue
            f.attrs["skew"] = (f.attrs.get("skew") or 0) + 10
        elif typ == "cost":
            c = [x for x in S.get("Main Report", []) if x.kind == "COST"]
            if not c: continue
            x = rnd.choice(c); x.attrs["amount"] += rnd.choice([250000, 1500000, -900000])
        elif typ == "count":
            c = [x for dd in S for x in S[dd] if x.kind == "COUNT"]
            if not c: continue
            x = rnd.choice(c); x.attrs["n"] += 1
        new = _sig(run_checks(S, t_sb, t_ts, limits)[1]) - base
        hit = any(k in EXPECT[typ] for k, _, _ in new)
        res[(typ, hit)] += 1
        noise.append(len([1 for k, _, _ in new if k not in EXPECT[typ]]))
    out = {}
    for typ in EXPECT:
        h, m = res[(typ, True)], res[(typ, False)]
        if h + m: out[typ] = {"trials": h + m, "detected": h, "recall": round(h / (h + m), 3)}
    tot = sum(v["trials"] for v in out.values()); det = sum(v["detected"] for v in out.values())
    if not tot: return None
    return {"by_type": out, "trials": tot, "detected": det, "recall": round(det / tot, 3), "mean_unrelated_new_findings": round(sum(noise) / max(1, len(noise)), 2), "seed": seed}
