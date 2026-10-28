"""Tests for agentbill batch 4: JSON report and ledger prune."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agentbill.bill import Ledger


def test_report_json_bundles_aggregates(tmp: Path):
    lg = Ledger(tmp / "ledger.db")
    lg.add("web_search", model="gpt-4o", tokens_in=1000, tokens_out=500,
           ts="2026-10-20T10:00:00")
    lg.add("code", model="claude-3.5", tokens_in=2000, tokens_out=1000,
           ts="2026-10-21T10:00:00")
    rep = lg.report_json("all")
    assert set(rep) == {"period", "total_cost", "calls", "by_tool",
                        "by_model", "daily_cost", "generated"}
    assert rep["calls"] == 2
    assert rep["total_cost"] > 0
    assert "web_search" in rep["by_tool"]
    assert len(rep["daily_cost"]) == 7
    print("test_report_json_bundles_aggregates: ok")


def test_prune_removes_old_rows(tmp: Path):
    lg = Ledger(tmp / "ledger2.db")
    lg.add("code", ts="2026-01-01T00:00:00")
    lg.add("code", ts="2026-09-01T00:00:00")
    lg.add("code", ts="2026-10-10T00:00:00")
    removed = lg.prune(keep_days=30)
    assert removed == 2
    assert lg.report_json("all")["calls"] == 1
    print("test_prune_removes_old_rows: ok")


if __name__ == "__main__":
    import shutil
    d = tempfile.mkdtemp()
    try:
        test_report_json_bundles_aggregates(Path(d))
        test_prune_removes_old_rows(Path(d))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("agentbill batch4 tests passed")
