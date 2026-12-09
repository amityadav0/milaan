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
             Existing pipe culverts shall be converted into box culverts as per details given in clause
             7.2.8. Apart from this, additional pipe culverts shall be provided at following locations:
                                      (m)
        1  217+020 Pipe Culvert   -    1x1.2                  Balancing Additional
     7.2.3 Widening of existing RCC pipe culverts
     7.2.5 New culverts (given in table below) shall be constructed for width equal to the proposed
         A. Details of New Construction of Box Culverts at Main Carriageway
        1    217+960            -        1    x    3.0              3.0          Balancing
     7.2.6 Widening of existing box culverts
     7.2.8 Reconstruction of Existing Culverts:
       1    216+910          -       1     x      2.0          2.0
     7.2.9 Utility Ducts
     7.3.1 Existing bridges to be re-constructed/widened:
       (i)     Existing bridges proposed for reconstruction as new structures: (Clause No. 7.3 iv(a).
               IRC: SP:84-2019)
           Minor Bridge
                           Proposed Span                 (m)
       1      219+192       2   x    7.0       14.0         33.0        -        -
       6      229+848       1   x 14.0         14.0         22.4      21.0      15o
                           Existing Ch
      19                    2   x    30         60          24.0        -        -
                             250+250
     (ii)      Existing narrow bridges
     (iii)      Existing canal syphon proposed for reconstruction:
       1      219+575       1x2           Canal           40            -          40o      Shelter Lane
     7.3.2 Additional New Bridges
             A. Major Bridges (Main Carriageway)
        3         235+540           2 x 35.00             70.00         Stream     2 x 12.775      -       55°
             B. Minor Bridges (Main Carriageway)
        5     235+100        3       x         10              Stream          2 x 11.0       -         -
     7.3.3 The railings of existing bridges shall be replaced by crash barriers at the following
        7     299+100        3       x         10
     2.10 Typical Cross Section (TCS) of the Project Highway
        1    216+670 217+200            530          TCS-1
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


def test_schedule_b_with_different_numbering_and_headings():
    """Another consultant's layout: other clause numbers, lettered sub-headings. Sections are found by their wording."""
    f = S.schedule_b(P("""
     4.2 Grade separated structures
       (a) Vehicular Underpasses
        1     330+250            22.50              Yes            1 x 20          5.5           -
       (b) Light Vehicular Underpass (LVUP)
        1     326+080            22.50              Yes            1 x 12          4.0           -
       (c) Pedestrian / Cattle Underpass
        1     321+080            11.00              -            1x7              3            -
     4.3 Flyovers
        1     321+325            9 x 30
     5 Cross drainage works
     5.1 Construction of new box culverts
        1    317+960            -        1    x    3.0              3.0          Balancing
     5.2 Reconstruction of existing pipe culverts
        1  317+020 Pipe Culvert   -    1x1.2
     6 Bridges
     6.1 New Bridges
       (a) Major Bridges
        1         333+100           3 x 30.00             90.00         Viaduct
       (b) Minor Bridges
        1     335+100        3       x         10              Stream
     6.2 Bridges to be reconstructed
           Minor Bridge
        1      319+192       2   x    7.0       14.0
     7 Traffic control devices
        1      399+999       2   x    7.0       14.0
"""))
    got = sorted((x.kind, x.ch, x.attrs.get("proposal", "")) for x in f)
    assert got == [("BOXC", 317960, "new"), ("FLY", 321325, "new"), ("LVUP", 326080, "new"), ("MJB", 333100, "new"), ("MNB", 319192, "reconstruction"),
                   ("MNB", 335100, "new"), ("PIPEC", 317020, "reconstruction"), ("PUP", 321080, "new"), ("VUP", 330250, "new")]

def test_cost_workbook_is_read_by_headers_not_by_sheet_names_or_column_positions(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "GS works"                                    # columns in an unusual order
    ws.append(["Estimate for grade separators"]); ws.append(["S.No", "Structure", "Amount", "Chainage", "Size", "Proposal"])
    ws.append([1, "VUP", 23000000, 330250, "1x20", "New construction"]); ws.append([2, "Flyover", 188100000, 349000, "4x35 + 8x30", "New construction"])
    ws = wb.create_sheet("Br"); ws.append(["Sl. No.", "Chainage", "Structure", "Skew", "Proposed structure (No. x Span)", None, None, "Proposal", "Deck width", "Slab Area", "Amount"])
    ws.append([1, 319192, "Minor Bridge", 0, 2, "x", 6.5, "Reconstruction", 23.38, 303.94, 9943577.86]); ws.append([1, 335540, "Major Bridge", 55, 2, "x", 20, "New Construction", 25.55, 1781.8, 86385633])
    ws = wb.create_sheet("CD"); ws.append(["Sr. No.", "Existing Chainage", "Type of structure", "Proposal", "Design Chainage", "Proposed structure (No. x Span)", None, None, "Type of Improvement", "Amount (Rs.)"])
    ws.append([1, None, "Box Culvert", None, 317960, 1, "x", 3, "New Construction", 2500000]); ws.append([1, None, "Pipe Culvert", None, 317020, 1, "x", 1.2, "Reconstruction", 580000])
    ws = wb.create_sheet("Abstract"); ws.append(["Sr", "Description", "Amount"])
    for i, (n, v) in enumerate([("Road work", "=100+1"), ("Drain", "=50+1"), ("Structures", "=30+1"), ("Tolling (lump sum)", 150000000)], 1): ws.append([i, f"Sub Estimate No. {i} : {n}", v])
    ws.append([None, "Total Civil Cost:", 150000153]); ws.append([None, "Total Civil Cost incl. utility shifting:", 160000000])
    ws = wb.create_sheet("Lanes"); ws.title = "Lane Configuration"; ws.append(["Sr No.", "TCS", "Total length", "Structure length"]); ws.append([1, "TCS-1", 19325, 293.5])
    ws = wb.create_sheet("old"); ws.sheet_state = "hidden"
    path = tmp_path / "Estimate.xlsx"; wb.save(path)
    f = S.cost_xlsx(str(path)); by = {}
    for x in f: by.setdefault(x.kind, []).append(x)
    assert {k: len(v) for k, v in by.items() if k in ("VUP", "FLY", "MNB", "MJB", "BOXC", "PIPEC")} == {"VUP": 1, "FLY": 1, "MNB": 1, "MJB": 1, "BOXC": 1, "PIPEC": 1}
    assert by["VUP"][0].ch == 330250 and by["VUP"][0].attrs["amount"] == 23000000 and by["FLY"][0].attrs["spans"] == [(4, 35.0), (8, 30.0)]
    assert by["MJB"][0].attrs["skew"] == 55 and by["MNB"][0].attrs["spans"] == [(2, 6.5)] and by["MNB"][0].attrs["proposal"] == "reconstruction"
    assert by["BOXC"][0].ch == 317960 and by["PIPEC"][0].attrs["proposal"] == "reconstruction"       # 'Design Chainage' wins over 'Existing Chainage'
    assert [x.attrs["item"] for x in by["HARDCODED"]] == ["4"] and by["HARDCODED"][0].attrs["amount"] == 150000000
    assert [(x.attrs["item"], x.attrs["amount"]) for x in by["COST"]] == [("4", 150000000.0), ("TOTAL", 150000153.0)]      # one total line only
    assert by["LANE"][0].attrs == {"tcs": "TCS-1", "total": 19325.0, "structure": 293.5} and by["WBMETA"][0].attrs["hidden"] == ["old"]

def test_schedule_a_existing_inventory():
    f = S.schedule_a(P("""
      4. Major Bridges
              The Site includes the following Major Bridges:
       S.                 Existing                                      No. of Spans
        1      Riverx     362+840     Well                   Cantilever 1 x 32.918 +                       7.5
      8. Minor Bridges
                1           319+650                                       4 x 7.15                   14.00
                2           321+260                                       2 x 6.40                   14.26
      9. Culverts
           1          318+990            Pipe Culvert            1           0.9
           2          320+450            Box Culvert             1            5
           3          321+660            Pipe Culvert            1           0.9                 Canal Syphon
       10. Total number of structures
                   (a)     No. of Major Bridges                                        01
                   (d)     No. of Minor Bridges                                        03
                   (f)     No. of Box Culverts                                         01
                   (g)     No. of Pipe Culverts                                        01
                   (i)     No. of Canal Syphon                                         01
       11. Bus bays and Truck Lay bye
           4          399+990            Pipe Culvert            1           0.9
"""))
    rows = [(x.attrs["of"], x.ch) for x in f if x.kind == "EXIST"]
    assert rows == [("MJB", 362840), ("MNB", 319650), ("MNB", 321260), ("PIPEC", 318990), ("BOXC", 320450), ("PIPEC", 321660)]
    assert {x.attrs["of"]: x.attrs["n"] for x in f if x.kind == "EXSUM"} == {"MJB": 1, "MNB": 3, "BOXC": 1, "PIPEC": 1, "SYPHON": 1}

def test_existing_counts_in_report_text():
    f = S.existing_counts("Main Report", [(1, 1, "1.Major Bridges = 01 Nos.", "t"), (1, 2, "7. Pipe Culvert = 71 Nos. (including 02 Canal Syphon)", "t")])
    assert [(x.attrs["of"], x.attrs["n"]) for x in f] == [("MJB", 1), ("PIPEC", 71)]

def test_stretch_rows_that_name_a_cross_section():
    f = S.schedule_b(P("""
     2.8 Service roads/Slip roads/Connecting Roads:
                          7.50          (RHS)
        7     337+160      337+800       640       640           7.50           1280          TCS-8A
     2.10 Typical Cross Section (TCS) of the Project Highway
        1    316+670 317+200            530          TCS-1           Median
     6.1        Drainage System
        2        320+280         321+880         1600          1600         1.50          TCS-7A
"""))
    assert [(x.kind, x.ch, x.ch_to, x.attrs["tcs"], x.src.where) for x in f] == [("RANGE", 337160, 337800, "TCS-8A", "clause 2.8"), ("RANGE", 320280, 321880, "TCS-7A", "clause 6.1")]
