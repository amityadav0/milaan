from milaan.core import Fact, Src
from milaan import engine as E
from milaan.sources import SB, MR, CE, PPT, TS

def F(kind, ch, doc, spans=None, **a):
    return Fact(kind, ch, Src(doc, 1, 1, f"{kind} {ch}", "t"), attrs={"spans": spans, "sr": 1, **a})

def T(sr, a, b, tcs, doc=SB, length=None):
    return Fact("TCS", a, Src(doc, 1, sr, f"{sr} {a} {b} {tcs}", "TCS schedule"), ch_to=b, attrs={"sr": sr, "length": b - a if length is None else length, "tcs": tcs})

def checks(sources):
    ents = E.build_entities(sources)
    return ents, E.entity_checks(ents, sources)

def kinds(fs): return sorted(f.check for f in fs)

def test_identical_structures_raise_nothing():
    s = {SB: [F("VUP", 230250, SB, [(1, 20.0)])], MR: [F("VUP", 230250, MR, [(1, 20.0)])], CE: [F("VUP", 230250, CE, [(1, 20.0)], amount=1e7)]}
    ents, fs = checks(s)
    assert len(ents) == 1 and fs == []

def test_chainage_drift_is_one_finding_with_all_values():
    s = {SB: [F("LVUP", 240310, SB)], MR: [F("LVUP", 240305, MR)], CE: [F("LVUP", 240300, CE)]}
    ents, fs = checks(s)
    assert len(ents) == 1 and kinds(fs) == ["XDOC-CHAINAGE"] and fs[0].severity == "Minor"
    assert fs[0].values == {SB: "240+310", MR: "240+305", CE: "240+300"}

def test_drift_beyond_ten_metres_is_major():
    _, fs = checks({SB: [F("MJB", 260670, SB)], CE: [F("MJB", 260655, CE)]})
    assert fs[0].check == "XDOC-CHAINAGE" and fs[0].severity == "Major"

def test_span_mismatch_is_priced_from_the_estimate():
    s = {SB: [F("MNB", 238830, SB, [(2, 5.0)])], CE: [F("MNB", 238830, CE, [(2, 6.0)], amount=12_000_000.0, area=240.0)]}
    _, fs = checks(s)
    assert kinds(fs) == ["XDOC-SPAN"] and fs[0].severity == "Critical"
    assert round(fs[0].impact) == 2_000_000          # 2 m of 12 m at Rs 1.2 crore

def test_same_total_different_arrangement_is_major_not_critical():
    _, fs = checks({SB: [F("MNB", 227505, SB, [(1, 36.0)])], CE: [F("MNB", 227505, CE, [(3, 12.0)], amount=1e7)]})
    assert kinds(fs) == ["XDOC-ARRANGEMENT"] and fs[0].severity == "Major" and fs[0].impact is None

def test_equivalent_span_notation_is_not_a_finding():
    _, fs = checks({MR: [F("FLY", 249000, MR, [(4, 30.0), (4, 35.0), (4, 30.0)])], CE: [F("FLY", 249000, CE, [(4, 35.0), (8, 30.0)])]})
    assert fs == []

def test_skew_against_square_span_is_explained():
    s = {SB: [F("MJB", 235540, SB, [(2, 35.0)], skew=55, has_skew_col=True)], CE: [F("MJB", 235540, CE, [(2, 20.0)], skew=55, has_skew_col=True, amount=8e7)]}
    _, fs = checks(s)
    assert kinds(fs) == ["CONVENTION"] and fs[0].severity == "Advisory" and "Not an error" in fs[0].detail

def test_skew_does_not_excuse_an_unrelated_difference():
    s = {SB: [F("MJB", 235540, SB, [(2, 35.0)], skew=10, has_skew_col=True)], CE: [F("MJB", 235540, CE, [(2, 20.0)], skew=10, has_skew_col=True)]}
    assert "XDOC-SPAN" in kinds(checks(s)[1])

def test_missing_structure_only_when_the_document_lists_that_type():
    s = {SB: [F("VUP", 230250, SB), F("VUP", 247320, SB)], MR: [F("VUP", 230250, MR)], CE: [F("MNB", 219192, CE, amount=5e6)]}
    _, fs = checks(s)
    miss = [f for f in fs if f.check == "XDOC-MISSING"]
    assert len(miss) == 1 and "247+320" in miss[0].title and "Main Report" in miss[0].title and "Cost" not in miss[0].title

def test_structure_only_in_estimate_carries_its_amount():
    s = {SB: [F("BOXC", 217960, SB)], CE: [F("BOXC", 217960, CE, amount=3e6), F("BOXC", 272420, CE, amount=2_750_000.0)]}
    _, fs = checks(s)
    m = [f for f in fs if f.check == "XDOC-MISSING"][0]
    assert m.severity == "Major" and round(m.impact) == 2_750_000

def test_far_match_needs_equal_span_and_never_applies_to_culverts():
    ents, fs = checks({MR: [F("FOB", 219700, MR)], CE: [F("FOB", 219630, CE)]})
    assert len(ents) == 1 and "confirm" in fs[0].detail
    ents, _ = checks({SB: [F("MNB", 266053, SB, [(2, 6.0)])], CE: [F("MNB", 266093, CE, [(3, 9.0)])]})
    assert len(ents) == 2                                                  # different bridges
    ents, _ = checks({SB: [F("BOXC", 245435, SB, [(1, 2.0)])], CE: [F("BOXC", 245500, CE, [(1, 2.0)])]})
    assert len(ents) == 2                                                  # culverts 65 m apart stay separate

def test_two_structures_from_one_document_are_never_merged():
    ents, _ = checks({SB: [F("PUP", 247170, SB), F("PUP", 247190, SB)], CE: [F("PUP", 247170, CE)]})
    assert len(ents) == 2

def test_skew_compared_only_where_the_table_has_a_skew_column():
    s = {SB: [F("PUP", 225322, SB, skew=None, has_skew_col=False)], MR: [F("PUP", 225322, MR, skew=None, has_skew_col=True)], PPT: [F("PUP", 225322, PPT, skew=45, has_skew_col=True)]}
    _, fs = checks(s)
    assert kinds(fs) == ["XDOC-SKEW"] and SB not in fs[0].values

def test_repeated_classification_pattern_collapses_to_one_finding():
    s = {SB: [F("MNB", 220000 + i * 1000, SB, proposal="new") for i in range(6)], CE: [F("MNB", 220000 + i * 1000, CE, proposal="reconstruction") for i in range(6)]}
    s[SB].append(F("MNB", 250000, SB, proposal="reconstruction")); s[CE].append(F("MNB", 250000, CE, proposal="new"))
    out = E.group_class(checks(s)[1])
    cls = [f for f in out if f.check == "XDOC-CLASS"]
    assert len(cls) == 2 and any(f.title.startswith("6 bridges") for f in cls)

def C(doc, of, n, where="Table 6-2", pop="proposed"):
    return Fact("COUNT", None, Src(doc, 1, 1, f"{of} {n}", where), attrs={"of": of, "n": n, "pop": pop})

def test_counts_compare_like_with_like():
    s = {MR: [C(MR, "PUP", 12), C(MR, "PUP", 11, "Table 6-8", "reconstruction + new"), C(MR, "MNB", 26), C(MR, "MNB", 26, "Table 6-8", "reconstruction + new")],
         PPT: [C(PPT, "PUP", 13, "Proposed features"), C(PPT, "MJB", 3, "Proposed features", "major bridges, viaducts listed separately"), C(PPT, "VIADUCT", 2, "Proposed features")],
         SB: [F("PUP", 221000 + i * 500, SB) for i in range(12)] + [F("MJB", 233000 + i * 900, SB) for i in range(5)]}
    fs = E.count_checks(s, {})
    assert [f.key for f in fs] == ["COUNT@PUP"]                 # minor bridges agree; 3 major + 2 viaducts = 5 listed
    assert sorted(set(fs[0].values.values())) == [11, 12, 13]

def test_incomplete_table_is_not_used_as_a_count():
    s = {MR: [C(MR, "MNB", 26)], SB: [F("MNB", 219000, SB)]}
    assert E.count_checks(s, {(SB, "MNB"): False}) == []
    assert len(E.count_checks(s, {})) == 1

def K(doc, item, amount, name="x"):
    return Fact("COST", None, Src(doc, 1, 1, f"{item} {amount}", "cost"), attrs={"item": item, "name": name, "amount": amount})

def test_cost_chain_flags_only_real_differences():
    ce = [K(CE, "8", 716433000.14), K(CE, "17", 9510982.0), K(CE, "1", 3141592653.4), K(CE, "TOTAL", 8123456789.51)]
    mr = [K(MR, "8", 718281828), K(MR, "17", 8384312), K(MR, "1", 3141592653), K(MR, "TOTAL", 8124184701)]
    pp = [Fact("COSTCR", None, Src(PPT, 25, i, "", "cost"), attrs={"item": str(i), "name": "", "crore": c}) for i, c in ((1, 71.64), (2, 0.95), (3, 314.16))]
    fs = E.cost_checks({CE: ce, MR: mr, PPT: pp})
    assert sorted(f.key for f in fs) == ["COST@17", "COST@8", "COST@TOTAL"]
    assert round([f for f in fs if f.key == "COST@8"][0].impact) == 1848828

def test_tcs_gap_overlap_arithmetic_and_cross_document():
    sb = [T(1, 216670, 217200, "TCS-1"), T(2, 217250, 217900, "TCS-8A"), T(3, 217850, 218000, "TCS-1"), T(4, 218000, 218500, "TCS-2", length=400)]
    ts = [T(1, 216670, 217200, "TCS-2", TS), T(2, 217250, 217900, "TCS-8A", TS)]
    fs = E.tcs_checks(sb, ts, [])
    c = kinds(fs)
    assert c.count("TCS-CONT") == 3 and c.count("TCS-ARITH") == 1      # two in Schedule B, one in the standalone schedule
    x = [f for f in fs if f.check == "TCS-XDOC"]
    assert sum(f.severity == "Critical" for f in x) == 1 and len(x) == 3     # one type clash, two stretches absent from the other schedule

def test_placement_uses_the_schedule_b_cross_section():
    tcs = [T(1, 236000, 236300, "TCS-8C"), T(2, 236300, 236380, "TCS-3"), T(3, 236380, 237000, "TCS-13B")]
    ents = E.build_entities({SB: [F("LVUP", 236100, SB), F("LVUP", 236310, SB), F("FLY", 236500, SB), F("VUP", 290000, SB)]})
    fs = [f for f in E.tcs_checks(tcs, [], ents) if f.check == "PLACE"]
    assert sorted((f.ch, f.severity) for f in fs) == [(236310, "Major"), (290000, "Critical")]

def test_length_rounding_is_not_a_contradiction():
    L = lambda doc, raw: Fact("LENGTH", None, Src(doc, 1, 1, raw), attrs={"km": float(raw), "raw": raw})
    tcs = [T(1, 300000, 361430, "TCS-1")]
    assert [f for f in E.misc_checks({MR: [L(MR, "61.428"), L(MR, "61.43")]}, tcs, (216670, 275100)) if f.check == "LENGTH"] == []
    fs = [f for f in E.misc_checks({MR: [L(MR, "61.428")], PPT: [L(PPT, "61.430")]}, tcs, (216670, 275100)) if f.check == "LENGTH"]
    assert len(fs) == 1 and "61.428" in fs[0].title

def test_run_checks_survives_empty_and_partial_input():
    assert E.run_checks({}, [], [], (0, 0))[1] == []
    ents, fs, comp = E.run_checks({SB: [F("VUP", 230250, SB, [(1, 20.0)])]}, [], [], (0, 0))
    assert len(ents) == 1 and fs == []

def test_findings_are_ordered_and_numbered():
    s = {SB: [F("MNB", 238830, SB, [(2, 5.0)]), F("LVUP", 240310, SB)], CE: [F("MNB", 238830, CE, [(2, 6.0)], amount=1.2e7), F("LVUP", 240305, CE)]}
    _, fs, _ = E.run_checks(s, [], [], (0, 0))
    assert [f.severity for f in fs] == ["Critical", "Minor"] and [f.values["_id"] for f in fs] == ["F001", "F002"]

def J(kind, ch, doc, where="t", **cmp):
    return Fact(kind, ch, Src(doc, 1, 1, f"{kind} {ch}", where), attrs={"spans": None, "sr": 1, "cmp": cmp})

def test_junction_attributes_are_compared():
    s = {SB: [J("JUNC", 220280, SB, **{"junction type": "T", "crossroad width (m)": 7.0})], MR: [J("JUNC", 220280, MR, **{"junction type": "Y", "crossroad width (m)": 7.0})]}
    _, fs = checks(s)
    assert [(f.check, f.severity) for f in fs] == [("XDOC-ATTR", "Major")] and fs[0].values == {SB: "T", MR: "Y"}

def test_junction_scheduled_twice_in_one_document_is_reported_once():
    s = {SB: [J("JUNC", 231300, SB, "clause 3.1.2"), J("GSJ", 231300, SB, "clause 3.2"), J("JUNC", 240000, SB, "clause 3.1.2")],
         MR: [J("GSJ", 231300, MR, "Table 6-16"), J("JUNC", 240000, MR, "Table 6-15")]}
    ents = E.build_entities(s); fs = E.entity_checks(ents, s)
    assert [f.check for f in fs] == ["DUPLICATE"] and "231+300" in fs[0].title       # and no 'missing from Main Report'

def test_nothing_is_called_missing_from_a_table_that_was_not_fully_read():
    s = {SB: [J("GSJ", 224400, SB), J("GSJ", 226070, SB)], MR: [J("GSJ", 226070, MR)]}
    ents = E.build_entities(s)
    assert [f.check for f in E.entity_checks(ents, s)] == ["XDOC-MISSING"]
    assert E.entity_checks(ents, s, {(MR, "GSJ"): False}) == []

def test_junctions_forty_metres_apart_are_one_junction_with_a_chainage_difference():
    ents, fs = checks({SB: [J("GSJ", 224400, SB)], MR: [J("GSJ", 224440, MR)]})
    assert len(ents) == 1 and [(f.check, f.severity) for f in fs] == [("XDOC-CHAINAGE", "Major")]

def L(tcs, total):
    return Fact("LANE", None, Src(CE, 0, 9, f"{tcs} {total}", "Lane Configuration"), attrs={"tcs": tcs, "total": float(total), "structure": 0.0})

def test_cross_section_quantity_against_estimate():
    tcs = [T(1, 300000, 300500, "TCS-1"), T(2, 300500, 301200, "TCS-8A"), T(3, 301200, 301500, "TCS-1")]
    passed = []
    assert E.tcs_quantity({CE: [L("TCS-1", 800), L("TCS-8A", 700)]}, tcs, passed) == [] and "2 of 2" in passed[0]
    fs = E.tcs_quantity({CE: [L("TCS-1", 650), L("TCS-8A", 700), L("TCS-9", 40)]}, tcs, [])
    assert sorted((f.key, f.severity) for f in fs) == [("TCSQ@TCS-1", "Critical"), ("TCSQ@TCS-9", "Major")]
    assert E.tcs_quantity({}, tcs, []) == []

def test_passed_statements_describe_what_agrees():
    s = {SB: [F("VUP", 230250, SB, [(1, 20.0)]), F("VUP", 247320, SB, [(1, 20.0)])], CE: [F("VUP", 230250, CE, [(1, 20.0)]), F("VUP", 247325, CE, [(1, 20.0)])]}
    E.run_checks(s, [T(1, 230000, 248000, "TCS-8A")], [], (0, 0))
    assert any(p.startswith("Vehicular Underpass: 1 of 2 agree") for p in E.PASSED) and any("no gap or overlap" in p for p in E.PASSED)

def test_comparison_with_an_earlier_review():
    s1 = {SB: [F("MNB", 238830, SB, [(2, 5.0)]), F("LVUP", 240310, SB)], CE: [F("MNB", 238830, CE, [(2, 6.0)], amount=1.2e7), F("LVUP", 240305, CE)]}
    _, f1, _ = E.run_checks(s1, [], [], (0, 0))
    earlier = [{"id": f.values["_id"], "sev": f.severity, "check": f.check, "key": f.key, "title": f.title} for f in f1]
    s2 = {SB: [F("MNB", 238830, SB, [(2, 6.0)]), F("LVUP", 240310, SB), F("VUP", 250000, SB)], CE: [F("MNB", 238830, CE, [(2, 6.0)], amount=1.2e7), F("LVUP", 240305, CE), F("VUP", 250020, CE)]}
    _, f2, _ = E.run_checks(s2, [], [], (0, 0))
    closed = E.compare_with_previous(f2, earlier)
    assert [c["check"] for c in closed] == ["XDOC-SPAN"]                                   # the span was corrected
    assert sorted((f.check, f.key, f.values["_status"]) for f in f2) == [("XDOC-CHAINAGE", "LVUP@240305", "still open"), ("XDOC-CHAINAGE", "VUP@250000", "new")]

def test_within_document_checks():
    s = {SB: [J("GSJ", 226070, SB, "clause 3.2"), J("GSJ", 272900, SB, "clause 3.2"), J("GSJ", 230250, SB, "clause 3.2"),
              F("LVUP", 226080, SB), F("VUP", 230250, SB)] + [F("PUP", 240000 + i * 1000, SB, cmp={"vertical clearance (m)": 3.0}) for i in range(5)]
             + [F("PUP", 250000, SB, cmp={"vertical clearance (m)": 2.5})]}
    fs = E.internal_checks(s)
    got = sorted((f.severity, f.title.split(":")[1].strip()[:40]) for f in fs)
    assert len(fs) == 3 and sum("no grade-separated structure" in f.title for f in fs) == 1
    assert any("2.5 m vertical clearance" in f.title and f.severity == "Major" for f in fs) and any(f.severity == "Minor" and "226+070" in f.title for f in fs)

from milaan.sources import SA
def X(kind, of, n=None, doc=SA, where="t", **a):
    return Fact(kind, None, Src(doc, 1, 1, f"{kind} {of} {n}", where), attrs={"of": of, **({"n": n} if n is not None else {}), **a})

def test_existing_inventory_and_accounting():
    cols = lambda of, r, w, rc, nw: Fact("COUNT", None, Src(MR, 3, 1, of, "Table 6-8"), attrs={"of": of, "n": rc + nw, "cols": {"retain": r, "widening": w, "reconstruction": rc, "new": nw, "total": r + w + rc + nw}})
    s = {SA: [X("EXIST", "MNB") for _ in range(21)] + [X("EXSUM", "MNB", 20), X("EXSUM", "MJB", 1), X("EXIST", "MJB")],
         MR: [X("EXCOUNT", "MNB", 21, MR), X("EXCOUNT", "MJB", 1, MR), X("EXCOUNT", "BOXC", 21, MR), X("EXCOUNT", "PIPEC", 71, MR),
              cols("MNB", 4, 0, 19, 7), cols("MJB", 1, 0, 0, 5), cols("BOXC", 1, 0, 57, 37), cols("PIPEC", 0, 0, 0, 22)],
         SB: [F("BOXC", 300000 + i * 100, SB, proposal="reconstruction") for i in range(58)] + [F("BOXC", 320000 + i * 100, SB, proposal="new") for i in range(36)]}
    passed = []
    fs = E.existing_checks(s, {}, passed)
    got = {f.key: f for f in fs}
    assert set(got) == {"EXIST@MNB", "EXACC@MNB", "EXACC@CULV", "SPLIT@BOXC"}
    assert sorted(set(got["EXIST@MNB"].values.values())) == [20, 21]            # Schedule A's summary against its own rows and the report
    assert got["EXACC@MNB"].values["existing"] == 21 and "treats 23" in got["EXACC@MNB"].title
    assert got["EXACC@CULV"].values == {"existing culverts": 92, "treated": 58, "difference": 34}
    assert got["SPLIT@BOXC"].severity == "Minor" and any(p.startswith("Existing major bridges: all 1") for p in passed)
    assert E.existing_checks({}, {}, []) == []

def test_stretch_tables_against_the_tcs_schedule():
    tcs = [T(1, 300000, 300620, "TCS-11B"), T(2, 300620, 301800, "TCS-13B"), T(3, 301800, 302450, "TCS-1")]
    R = lambda a, b, code: Fact("RANGE", a, Src(SB, 1, 1, f"{a} {b} {code}", "clause 6.1"), ch_to=b, attrs={"sr": 1, "tcs": code, "topic": "Drainage System"})
    passed = []
    fs = E.range_checks({SB: [R(300000, 300620, "TCS-11B"), R(300280, 301880, "TCS-13B"), R(300620, 301800, "TCS-13"), R(302000, 302600, "TCS-1")]}, tcs, passed)
    assert len(fs) == 3 and "1 of 4" in passed[0]
    assert "assigns TCS-1, TCS-11B" in fs[0].title and "no type of that name (it has TCS-13B" in fs[1].title and "150 m of it lies outside" in fs[2].title

def test_stretch_row_whose_length_does_not_match_its_chainages():
    tcs = [T(1, 300380, 300760, "TCS-9B"), T(2, 300760, 300960, "TCS-3")]
    r = Fact("RANGE", 300570, Src(SB, 1, 1, "row", "clause 2.8"), ch_to=300800, attrs={"sr": 1, "tcs": "TCS-9B", "topic": "", "lens": [380]})
    fs = E.range_checks({SB: [r]}, tcs, [])
    assert [f.check for f in fs] == ["RANGE-LEN", "RANGE-TCS"] and "states 380 m but its chainages are 230 m apart" in fs[0].title
    r2 = Fact("RANGE", 300250, Src(SB, 1, 2, "row", "clause 2.8"), ch_to=300760, attrs={"sr": 2, "tcs": "TCS-9B", "topic": "", "lens": [380]})
    fs = E.range_checks({SB: [r2]}, tcs, [])
    assert [f.check for f in fs] == ["RANGE-LEN"] and "looks mistyped" in fs[0].detail and fs[0].severity == "Major"
