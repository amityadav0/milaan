import os
from milaan.core import ch_m, ch_s, parse_spans, span_sig, span_total, span_str, inr
from milaan import sources as S
from milaan.pipeline import discover, load

def P(text):  # one page of layout text -> (page, line, text) triples
    return [(1, i, ln) for i, ln in enumerate(text.split("\n"), 1)]

def test_chainage_roundtrip():
    assert ch_m("230+250") == 230250 and ch_m("Km 99 + 005") == 99005 and ch_m("none") is None
    assert ch_s(230250) == "230+250" and ch_s(99005) == "99+005"

def test_span_parsing_and_notation():
    assert parse_spans("1 x 36.0   36.0") == [(1, 36.0)]
    assert parse_spans("4x30 + 4x35 + 4x30") == [(4, 30.0), (4, 35.0), (4, 30.0)]
    assert parse_spans("3 x 30.00   90.00  Viaduct 2 x 12.775") == [(3, 30.0)]      # width column is not a span
    assert parse_spans("no span here") is None
    assert span_sig(parse_spans("4x30 + 4x35 + 4x30")) == span_sig(parse_spans("4x35 + 8x30"))
    assert span_total(parse_spans("3 x 35.35")) == 106.05 and span_str([(2, 7.0)]) == "2 x 7"

def test_indian_number_format():
    assert inr(8123456789.51) == "Rs 8,12,34,56,790" and inr(999) == "Rs 999" and inr(-250000) == "-Rs 2,50,000"

def test_tcs_rows():
    rows = S.tcs_rows("Schedule B", P("  1    216+670 217+200            530          TCS-1    Median\n  2    217+200 217+900   700   TCS - 8A  Approach\n junk 12"))
    assert [(r.ch, r.ch_to, r.attrs["length"], r.attrs["tcs"]) for r in rows] == [(216670, 217200, 530, "TCS-1"), (217200, 217900, 700, "TCS-8A")]

SB_TEXT = """
     2.9.2 Vehicle Underpasses (VUP)
        1     230+250            22.50              Yes            1 x 20          5.5           -
     2.9.3 Light Vehicle Underpasses (LVUP)
        1     226+080            22.50              Yes            1 x 12          4.0           -
     2.9.6 Something else
        9     299+999            22.50              Yes            1 x 12          4.0           -
     7.2.2 New/ Reconstruction of existing RCC pipe culverts:
        1  217+020 Pipe Culvert   -    1x1.2                  Balancing Additional
     7.2.3 Widening of existing RCC pipe culverts
     7.2.5 New culverts (given in table below)
        1    217+960            -        1    x    3.0              3.0          Balancing
     7.2.6 Widening of existing box culverts
     7.2.8 Reconstruction of Existing Culverts:
       1    216+910          -       1     x      2.0          2.0
     7.2.9 Utility Ducts
     7.3.1 Reconstruction
       1      219+192       2   x    7.0       14.0         33.0        -        -
       6      229+848       1   x 14.0         14.0         22.4      21.0      15o
                           Existing Ch
      19                    2   x    30         60          24.0        -        -
                             250+250
     (ii)      Existing narrow bridges
     (iii)      Existing canal syphon proposed for reconstruction:
       1      219+575       1x2           Canal           40            -          40o      Shelter Lane
             A. Major Bridges (Main Carriageway)
        3         235+540           2 x 35.00             70.00         Stream     2 x 12.775      -       55°
             B. Minor Bridges (Main Carriageway)
        5     235+100        3       x         10              Stream          2 x 11.0       -         -
     7.4 Next
        7     299+100        3       x         10
"""

def test_schedule_b_sections():
    f = S.schedule_b(P(SB_TEXT)); by = {}
    for x in f: by.setdefault(x.kind, []).append(x)
    assert {k: len(v) for k, v in by.items()} == {"VUP": 1, "LVUP": 1, "PIPEC": 1, "BOXC": 3, "MNB": 4, "MJB": 1}
    assert all(x.ch < 299000 for x in f)                                   # rows outside known tables are ignored
    mnb = {x.ch: x for x in by["MNB"]}
    assert mnb[219192].attrs["total_len"] == 14.0 and mnb[219192].attrs["proposal"] == "reconstruction"
    assert mnb[229848].attrs["skew"] == 15 and mnb[235100].attrs["proposal"] == "new"
    assert 250250 in mnb and mnb[250250].attrs["spans"] == [(2, 30.0)]      # chainage printed on the next line
    mjb = by["MJB"][0]
    assert mjb.attrs["spans"] == [(2, 35.0)] and mjb.attrs["skew"] == 55 and mjb.attrs["total_len"] == 70.0
    assert {x.ch for x in by["BOXC"]} == {217960, 216910, 219575}           # canal syphon is read as a culvert

MR_TEXT = """
      Table 2-1 Key Features of the Existing Road
       3   Major Bridges     1 Nos.
      Table 6-2 Key Features of the Proposed Alignment
       9     Major Bridges                                             05 Nos.
      13      PUP                                                      12 Nos.
      Table 6-8 Proposed improvement to structures along project road
       2      Major Bridge          01           -               -               05 Nos.         06 Nos.
              Pedestrian
       6                              -            -               -               11 Nos.         11 Nos.
              Underpass
      Table 6-10 Proposed VUP Locations
       1.       230+250           1 x 20             -          4-Lane          New Construction
      Table 6-14 Locations of U-Turn Facility
       1.       240+000           1 x 20
      alignment is 61.428 km.   Existing length 61.555 km is excluded
"""

def test_main_report_tables_and_populations():
    f = S.main_report(P(MR_TEXT))
    counts = [(x.attrs["of"], x.attrs["n"], x.src.where) for x in f if x.kind == "COUNT"]
    assert ("MJB", 5, "Table 6-2") in counts and ("PUP", 12, "Table 6-2") in counts
    assert ("MJB", 5, "Table 6-8") in counts          # total 6 includes 1 retained: proposed works are 5
    assert ("PUP", 11, "Table 6-8") in counts
    assert not any(w == "Table 2-1" for _, _, w in counts)      # existing-road table is not a proposed count
    assert [x.ch for x in f if x.kind == "VUP"] == [230250]      # the U-turn table is not read as VUPs
    assert [x.attrs["raw"] for x in f if x.kind == "LENGTH"] == []   # the line mentions 'existing'

def test_cost_table_pairs_amount_with_nearest_sub_estimate():
    f = S.main_report(P("""
              Sub Estimate No. 1 : Road Work - Main Carriageway
       1                                                                  Rs. 3,14,15,92,653
              (Reconstruction)
       7     Sub Estimate No. 8 : Grade Separated Structure                                Rs. 71,82,81,828
             Total Civil Cost:                                                           Rs. 8,12,41,84,701
"""))
    cost = {x.attrs["item"]: x.attrs["amount"] for x in f if x.kind == "COST"}
    assert cost == {"1": 3141592653, "8": 718281828, "TOTAL": 8124184701}

def test_discover_by_name(tmp_path):
    for n in ["Schedule B (X).pdf", "Schedule A (X).pdf", "X Draft DPR (Main Report)-R1.pdf", "TCS Schedule X.pdf", "Cost Estimate R4.xlsx", "PATSC deck.pptx", "~$lock.xlsx", "notes.txt"]:
        (tmp_path / n).write_bytes(b"")
    found = discover(str(tmp_path))
    assert set(found) == {"Schedule B", "Schedule A", "Main Report", "TCS Schedule", "Cost Estimate", "PATSC Presentation"}
    assert os.path.basename(found["Cost Estimate"]) == "Cost Estimate R4.xlsx"

def test_load_empty_folder_reports_what_is_missing(tmp_path):
    L = load(str(tmp_path), str(tmp_path / "cache"))
    assert L["sources"] == {} and len(L["notes"]) == 5 and L["t_sb"] == []

def test_junction_tables_in_schedule_b():
    f = S.schedule_b(P("""
     3.1.1 Major Junctions (U-Turn Facility):
       1 218+000           X       Aaa Bbb  No       VR          7.0            150
     3.1.2 Minor Intersections:
        3      220+280         T     Ccc               -       No         VR             7.0           50
     3.2       At-Grade Intersections below Grade Separators/ Interchanges: (clause No. 3.4.7 of
         6          231+300     Y           -       Ddd          NH             10.0           150
     4      Road Embankment
         9          299+300     Y           -       Eee          NH             10.0           150
"""))
    assert [(x.kind, x.ch) for x in f] == [("UTURN", 218000), ("JUNC", 220280), ("GSJ", 231300)]
    assert f[1].attrs["cmp"] == {"junction type": "T", "crossroad width (m)": 7.0, "length to develop (m)": 50.0}
