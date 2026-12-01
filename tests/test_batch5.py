"""Tests for agentbill batch 5: month-end forecast and period comparison."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agentbill.bill import Ledger


def test_forecast_month_end(tmp):
    lg = Ledger(tmp / "l.db")
    lg.add("code", model="gpt", tokens_in=1000, tokens_out=200)
    fc = lg.forecast_month_end()
    assert fc["day"] >= 1 and fc["days_in_month"] >= 28
    assert fc["spent"] > 0
    assert fc["projected"] >= fc["spent"]
    assert fc["days_left"] == fc["days_in_month"] - fc["day"]
    print("test_forecast_month_end: ok")


def test_compare_periods_reports_delta(tmp):
    lg = Ledger(tmp / "l2.db")
    lg.add("code", model="gpt", tokens_in=5000, tokens_out=1000,
           ts="2026-01-01T00:00:00")
    lg.add("search", model="gpt", tokens_in=1000, tokens_out=100)
    cmp = lg.compare_periods("all", "today")
    assert "code" in cmp["delta"] and "search" in cmp["delta"]
    assert cmp["delta"]["code"]["a"] > 0
    assert cmp["delta"]["code"]["change"] < 0  # nothing today
    assert cmp["total_change"] == round(
        cmp["delta"]["code"]["change"] + cmp["delta"]["search"]["change"], 6)
    print("test_compare_periods_reports_delta: ok")


if __name__ == "__main__":
    import shutil
    d = tempfile.mkdtemp()
    try:
        test_forecast_month_end(Path(d))
        test_compare_periods_reports_delta(Path(d))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("agentbill batch5 tests passed")
