"""End-to-end runs. The sample DPR is confidential and not in the repository: set MILAAN_SAMPLE to its folder to run
the sample test; the others build their own tiny inputs."""
import json, os, shutil, pytest
from milaan.cli import main
from milaan import report, engine as E
from milaan.core import Fact, Src
from milaan.sources import SB, CE

SAMPLE = os.environ.get("MILAAN_SAMPLE")
needs_sample = pytest.mark.skipif(not (SAMPLE and os.path.isdir(SAMPLE)), reason="MILAAN_SAMPLE not set")

def test_cli_on_folder_without_documents(tmp_path, capsys):
    assert main([str(tmp_path), str(tmp_path / "out")]) == 2
    assert "No DPR documents were recognised" in capsys.readouterr().out

def test_report_builds_from_minimal_findings(tmp_path):
    F = lambda doc, spans, **a: Fact("MNB", 238830, Src(doc, 0, 3, "11 | 238830 | Minor Bridge", "Bridge"), attrs={"spans": spans, "sr": 1, **a})
    src = {SB: [F(SB, [(2, 5.0)])], CE: [F(CE, [(2, 6.0)], amount=1.2e7)]}
    ents, fs, comp = E.run_checks(src, [], [], (0, 0))
    meta = {"project": "Test <b>road</b>", "lo": 0, "hi": 0, "docs": list(src), "precedence": "Schedule B over Cost Estimate", "limits": ["x"], "notes": ["TCS Schedule: not found"]}
    data = report.build(fs, ents, comp, None, meta, {}, str(tmp_path), images=False)
    html = (tmp_path / "review.html").read_text(encoding="utf-8")
    assert "__DATA__" not in html and "<b>road</b>" not in html.split('<script id="data"')[0]      # title is never injected as markup
    payload = json.loads(html.split('<script id="data" type="application/json">')[1].split("</script>")[0].replace("<\\/", "</"))
    assert payload["findings"][0]["id"] == "F001" and round(payload["meta"]["exposure"]) == 2_000_000
    assert (tmp_path / "observations.xlsx").stat().st_size > 5000 and json.load(open(tmp_path / "findings.json"))["entities"][0]["kind"] == "MNB"

@needs_sample
def test_sample_runs_end_to_end(tmp_path):
    """Checks the run itself; the expected findings for the confidential sample are kept outside the repository."""
    assert main([SAMPLE, str(tmp_path), "--bench", "40"]) == 0
    d = json.load(open(tmp_path / "findings.json"))
    assert d["entities"] and d["findings"] and sum(c["rows"] != c["expected"] for c in d["comp"]) <= 1
    assert all(f["evidence"] and f["action"] and f["basis"] for f in d["findings"])
    assert (tmp_path / "review.html").stat().st_size > 100_000 and (tmp_path / "observations.xlsx").exists()
