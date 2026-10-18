"""Tests for Ledger.delete_entry and monthly_report."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agentbill.bill import Ledger


def _ledger():
    tmp = tempfile.mkdtemp()
    return Ledger(Path(tmp) / "b.db")


def test_delete_entry():
    lg = _ledger()
    e1 = lg.add("gpt", "gpt-4o", 1000, 500, ts="2026-10-01T10:00:00")
    e2 = lg.add("claude", "claude-3.5", 1000, 500, ts="2026-10-02T10:00:00")
    assert lg.delete_entry(e1) is True
    assert lg.total_cost("all") == lg.usage_by_model("all")["claude-3.5"]["cost"]
    assert lg.delete_entry(e2) is True
    assert lg.delete_entry(99999) is False
    print("test_delete_entry: ok")


def test_monthly_report():
    lg = _ledger()
    lg.add("gpt", "gpt-4o", 2000, 1000, ts="2026-10-05T10:00:00")
    lg.add("gpt", "gpt-4o", 2000, 1000, ts="2026-10-06T10:00:00")
    lg.add("claude", "claude-3.5", 1000, 500, ts="2026-09-30T23:59:59")
    r = lg.monthly_report(2026, 10)
    assert r["calls"] == 2, r
    assert r["by_tool"]["gpt"]["calls"] == 2
    assert r["by_model"]["gpt-4o"]["calls"] == 2
    assert "claude" not in r["by_tool"]
    assert r["top_entry"]["tool"] == "gpt"
    print("test_monthly_report: ok")


def test_monthly_report_empty():
    lg = _ledger()
    r = lg.monthly_report(2026, 1)
    assert r["calls"] == 0
    assert r["total_cost"] == 0.0
    assert r["by_tool"] == {}
    assert r["top_entry"] is None
    print("test_monthly_report_empty: ok")


if __name__ == "__main__":
    test_delete_entry()
    test_monthly_report()
    test_monthly_report_empty()
    print("agentbill batch2 tests passed")
