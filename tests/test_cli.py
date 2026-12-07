import json

from stop_probes.cli import main
from stop_probes.registry import UNRUN


def test_list_runs(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "UNRUN" in out and "crewai" in out


def test_every_unrun_has_a_reason():
    assert all(u["reason"].strip() for u in UNRUN)


def test_run_writes_json_and_report(tmp_path):
    j, md = tmp_path / "r.json", tmp_path / "r.md"
    # A framework that may be missing still produces a record: rows or UNRUN lines.
    assert main(["run", "--framework", "langgraph", "--scenario", "sibling", "--style", "async",
                 "--runs", "1", "--json", str(j), "--report", str(md)]) == 0
    data = json.loads(j.read_text())
    assert "not a scorecard" in data["note"]
    assert data["runs"] or data["unrun"]
    assert "# stop-probes run" in md.read_text()
