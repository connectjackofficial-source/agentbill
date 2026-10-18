"""Tests for agentbill batch 3: CSV import/restore."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agentbill.bill import Ledger


def _ledger():
    return Ledger(Path(tempfile.mkdtemp()) / "l.db")


def test_import_restores_export():
    l1 = _ledger()
    l1.add("search", model="gpt", tokens_in=100, tokens_out=20)
    l1.add("extract", model="claude", tokens_in=500, tokens_out=50)
    csv_path = l1.export_csv(Path(tempfile.mkdtemp()) / "out.csv")

    l2 = _ledger()
    assert l2.total_cost("all") == 0.0
    n = l2.import_csv(csv_path)
    assert n == 2
    assert l2.total_cost("all") == l1.total_cost("all")
    assert l2.summary("all") == l1.summary("all")
    print("test_import_restores_export: ok")


def test_import_skips_existing_ids():
    l1 = _ledger()
    l1.add("search", model="gpt", tokens_in=10)
    csv_path = l1.export_csv(Path(tempfile.mkdtemp()) / "out.csv")
    # import into the same ledger: ids already exist -> 0 imported
    assert l1.import_csv(csv_path) == 0
    print("test_import_skips_existing_ids: ok")


if __name__ == "__main__":
    test_import_restores_export()
    test_import_skips_existing_ids()
    print("agentbill batch3 tests passed")
