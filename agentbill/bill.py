"""agentbill ledger: record token usage and dollar cost per tool.

Storage is a single SQLite file (zero setup). Rows are keyed by
(tool, ts, model, tokens_in, tokens_out) with a computed cost.
"""
from __future__ import annotations

import csv
import os
import sqlite3
import time
from pathlib import Path
from typing import Optional

# Approximate $ per 1k tokens (input, output) by model family.
PRICES = {
    "claude": (0.003, 0.015),
    "gpt": (0.0025, 0.01),
    "gemini": (0.00125, 0.005),
    "other": (0.002, 0.008),
}


def db_path() -> Path:
    root = os.environ.get("AGENTBILL_DIR")
    if root:
        return Path(root) / "ledger.db"
    return Path.home() / ".agentbill" / "ledger.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    tool TEXT NOT NULL,
    model TEXT,
    tokens_in INTEGER DEFAULT 0,
    tokens_out INTEGER DEFAULT 0,
    cost REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS budgets (
    tool TEXT PRIMARY KEY,
    monthly_limit REAL NOT NULL
);
"""


def _price_family(model: str) -> str:
    m = (model or "").lower()
    for key in ("claude", "gpt", "gemini"):
        if key in m:
            return key
    return "other"


def _cost(model: str, tokens_in: int, tokens_out: int) -> float:
    in_rate, out_rate = PRICES[_price_family(model)]
    return (tokens_in / 1000) * in_rate + (tokens_out / 1000) * out_rate


class Ledger:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)

    def add(self, tool: str, model: str = "other",
            tokens_in: int = 0, tokens_out: int = 0,
            ts: Optional[str] = None) -> int:
        ts = ts or time.strftime("%Y-%m-%dT%H:%M:%S")
        cost = _cost(model, tokens_in, tokens_out)
        cur = self.conn.execute(
            "INSERT INTO entries (ts, tool, model, tokens_in, tokens_out, cost) "
            "VALUES (?,?,?,?,?,?)",
            (ts, tool, model, tokens_in, tokens_out, round(cost, 6)))
        self.conn.commit()
        return cur.lastrowid

    def summary(self, period: str = "today") -> dict:
        """Aggregate by tool for a period: today | week | all."""
        if period == "today":
            day = time.strftime("%Y-%m-%d")
            where = "WHERE ts LIKE ?"
            arg = (day + "%",)
        elif period == "week":
            where = "WHERE ts >= datetime('now', '-7 days')"
            arg = ()
        else:
            where = ""
            arg = ()
        rows = self.conn.execute(
            f"SELECT tool, COUNT(*), SUM(tokens_in), SUM(tokens_out), "
            f"SUM(cost) FROM entries {where} GROUP BY tool ORDER BY SUM(cost) DESC",
            arg).fetchall()
        return {r[0]: {"calls": r[1], "tokens_in": r[2], "tokens_out": r[3],
                       "cost": round(r[4] or 0, 6)} for r in rows}

    def total_cost(self, period: str = "today") -> float:
        return round(sum(v["cost"] for v in self.summary(period).values()), 6)

    def usage_by_model(self, period: str = "today") -> dict:
        """Aggregate cost by model family for a period: today | week | all."""
        if period == "today":
            day = time.strftime("%Y-%m-%d")
            where = "WHERE ts LIKE ?"
            arg = (day + "%",)
        elif period == "week":
            where = "WHERE ts >= datetime('now', '-7 days')"
            arg = ()
        else:
            where = ""
            arg = ()
        rows = self.conn.execute(
            f"SELECT model, COUNT(*), SUM(tokens_in), SUM(tokens_out), "
            f"SUM(cost) FROM entries {where} "
            f"GROUP BY model ORDER BY SUM(cost) DESC", arg).fetchall()
        return {r[0] or "other": {"calls": r[1], "tokens_in": r[2],
                                  "tokens_out": r[3],
                                  "cost": round(r[4] or 0, 6)} for r in rows}

    def top_calls(self, n: int = 5, period: str = "all") -> list:
        """Most expensive individual entries for the period."""
        if period == "today":
            where, arg = "WHERE ts LIKE ?", (time.strftime("%Y-%m-%d") + "%",)
        elif period == "week":
            where, arg = "WHERE ts >= datetime('now', '-7 days')", ()
        else:
            where, arg = "", ()
        rows = self.conn.execute(
            f"SELECT id, ts, tool, model, tokens_in, tokens_out, cost "
            f"FROM entries {where} ORDER BY cost DESC LIMIT ?",
            (*arg, n)).fetchall()
        keys = ["id", "ts", "tool", "model", "tokens_in", "tokens_out",
                "cost"]
        return [dict(zip(keys, r)) for r in rows]

    def cost_by_day(self, days: int = 7) -> list:
        """Daily cost series for the last *days* days (oldest first).

        Returns [{"day": "2026-10-13", "calls": n, "tokens_in": n,
        "tokens_out": n, "cost": f}]. Days with no activity are included
        with zero cost so the series is gap-free for charting.
        """
        import datetime
        today = datetime.date.today()
        start = today - datetime.timedelta(days=days - 1)
        rows = self.conn.execute(
            "SELECT substr(ts, 1, 10) AS day, COUNT(*), "
            "SUM(tokens_in), SUM(tokens_out), SUM(cost) "
            "FROM entries WHERE ts >= ? GROUP BY day ORDER BY day",
            (start.isoformat(),)).fetchall()
        by_day = {r[0]: r for r in rows}
        out = []
        for i in range(days):
            day = (start + datetime.timedelta(days=i)).isoformat()
            r = by_day.get(day)
            if r:
                out.append({"day": day, "calls": r[1],
                            "tokens_in": r[2] or 0, "tokens_out": r[3] or 0,
                            "cost": round(r[4] or 0, 6)})
            else:
                out.append({"day": day, "calls": 0, "tokens_in": 0,
                            "tokens_out": 0, "cost": 0.0})
        return out

    def export_csv(self, path: Optional[Path] = None,
                   period: str = "all") -> Path:
        """Write entries to CSV (optionally filtered by period: today | week
        | all). Returns the output path."""
        out = Path(path) if path else self.path.with_name("ledger.csv")
        if period == "today":
            where, arg = "WHERE ts LIKE ?", (time.strftime("%Y-%m-%d") + "%",)
        elif period == "week":
            where, arg = "WHERE ts >= datetime('now', '-7 days')", ()
        else:
            where, arg = "", ()
        rows = self.conn.execute(
            f"SELECT id, ts, tool, model, tokens_in, tokens_out, cost "
            f"FROM entries {where} ORDER BY ts", arg).fetchall()
        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "ts", "tool", "model",
                             "tokens_in", "tokens_out", "cost"])
            writer.writerows(rows)
        return out

    def close(self):
        self.conn.close()

    def import_csv(self, path, replace: bool = False) -> int:
        """Restore entries from an export_csv file.

        Skips rows whose id already exists (or all existing ids when
        *replace* is False, i.e. pure append of new ids). Returns the
        number of entries imported.
        """
        rows = []
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                rows.append({
                    "id": int(r["id"]),
                    "ts": r["ts"],
                    "tool": r["tool"],
                    "model": r.get("model") or "other",
                    "tokens_in": int(r.get("tokens_in") or 0),
                    "tokens_out": int(r.get("tokens_out") or 0),
                    "cost": float(r.get("cost") or 0),
                })
        existing = {r[0] for r in self.conn.execute(
            "SELECT id FROM entries").fetchall()}
        n = 0
        for r in rows:
            if r["id"] in existing and not replace:
                continue
            self.conn.execute(
                "INSERT OR REPLACE INTO entries "
                "(id, ts, tool, model, tokens_in, tokens_out, cost) "
                "VALUES (?,?,?,?,?,?,?)",
                (r["id"], r["ts"], r["tool"], r["model"],
                 r["tokens_in"], r["tokens_out"], r["cost"]))
            existing.add(r["id"])
            n += 1
        self.conn.commit()
        return n

    def delete_entry(self, entry_id: int) -> bool:
        """Remove one entry (e.g. a mistaken recording). True if removed."""
        cur = self.conn.execute("DELETE FROM entries WHERE id = ?",
                                (entry_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def monthly_report(self, year: int, month: int) -> dict:
        """Aggregate a full calendar month (1-12).

        Returns {"year", "month", "total_cost", "calls", "by_tool",
        "by_model", "top_entry"} — useful for invoicing and budgets.
        """
        prefix = f"{year:04d}-{month:02d}"
        total, calls = self.conn.execute(
            "SELECT COALESCE(SUM(cost),0), COUNT(*) FROM entries "
            "WHERE ts LIKE ?", (prefix + "%",)).fetchone()
        by_tool = {r[0]: {"calls": r[1], "cost": round(r[2] or 0, 6)}
                   for r in self.conn.execute(
                       "SELECT tool, COUNT(*), SUM(cost) FROM entries "
                       "WHERE ts LIKE ? GROUP BY tool ORDER BY SUM(cost) DESC",
                       (prefix + "%",))}
        by_model = {r[0] or "other": {"calls": r[1], "cost": round(r[2] or 0, 6)}
                    for r in self.conn.execute(
                        "SELECT model, COUNT(*), SUM(cost) FROM entries "
                        "WHERE ts LIKE ? GROUP BY model ORDER BY SUM(cost) DESC",
                        (prefix + "%",))}
        top = self.conn.execute(
            "SELECT id, ts, tool, model, cost FROM entries WHERE ts LIKE ? "
            "ORDER BY cost DESC LIMIT 1", (prefix + "%",)).fetchone()
        return {
            "year": year, "month": month,
            "total_cost": round(total or 0, 6), "calls": calls,
            "by_tool": by_tool, "by_model": by_model,
            "top_entry": {"id": top[0], "ts": top[1], "tool": top[2],
                          "model": top[3], "cost": round(top[4], 6)}
            if top else None,
        }

    def set_budget(self, tool: str, monthly_limit: float) -> bool:
        """Set a monthly $ budget cap for a tool. Returns True if it was
        already over budget."""
        self.conn.execute(
            "INSERT OR REPLACE INTO budgets (tool, monthly_limit) VALUES (?,?)",
            (tool, monthly_limit))
        self.conn.commit()
        return self.budget_status().get(tool, {}).get("over", False)

    def budget_status(self) -> dict:
        """Per-tool spending vs budget for the current calendar month."""
        month = time.strftime("%Y-%m")
        spent = {}
        for row in self.conn.execute(
                "SELECT tool, SUM(cost) FROM entries "
                "WHERE ts LIKE ? GROUP BY tool", (month + "%",)):
            spent[row[0]] = round(row[1] or 0, 6)
        out = {}
        for tool, limit in self.conn.execute("SELECT tool, monthly_limit FROM budgets"):
            used = spent.get(tool, 0.0)
            out[tool] = {
                "spent": used,
                "limit": limit,
                "remaining": round(limit - used, 6),
                "over": used > limit,
            }
        return out

    def budget_alert(self, warn_at: float = 0.8) -> list:
        """Return tools that are over budget or approaching it.

        *warn_at* is the fraction of the monthly limit that triggers a
        warning (default 0.8 = 80%). Each item carries the same fields as
        :meth:`budget_status` plus ``usage`` (spent/limit) and ``level``
        (``"over"`` or ``"warn"``).
        """
        alerts = []
        for tool, st in self.budget_status().items():
            usage = round(st["spent"] / st["limit"], 3) if st["limit"] else None
            if st["over"]:
                alerts.append({**st, "tool": tool, "usage": usage,
                               "level": "over"})
            elif st["limit"] and st["spent"] / st["limit"] >= warn_at:
                alerts.append({**st, "tool": tool, "usage": usage,
                               "level": "warn"})
        return alerts

    def report_json(self, period: str = "today") -> dict:
        """One-shot JSON report for CI / dashboards.

        Bundles the aggregates a dashboard needs into a single dict:
        per-tool breakdown, per-model breakdown, total cost and a
        gap-free daily cost series for the last 7 days.
        """
        return {
            "period": period,
            "total_cost": self.total_cost(period),
            "calls": sum(v["calls"] for v in self.summary(period).values()),
            "by_tool": self.summary(period),
            "by_model": self.usage_by_model(period),
            "daily_cost": self.cost_by_day(7),
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def prune(self, keep_days: int = 90) -> int:
        """Delete entries older than *keep_days* days.

        Returns the number of rows removed. Keeps the ledger from
        growing forever; run it as a scheduled janitor.
        """
        import datetime
        cutoff = (datetime.date.today()
                  - datetime.timedelta(days=keep_days)).isoformat()
        cur = self.conn.execute(
            "DELETE FROM entries WHERE ts < ?", (cutoff + " 00:00:00",))
        self.conn.commit()
        return cur.rowcount

    def forecast_month_end(self) -> dict:
        """Project this month's total from the spend so far.

        Returns {"spent", "day", "days_in_month", "run_rate",
        "projected", "days_left"}. A linear run-rate projection is
        enough to answer "am I about to blow the budget" mid-month;
        it deliberately ignores weekday/weekend skew.
        """
        import calendar
        import datetime
        today = datetime.date.today()
        prefix = today.strftime("%Y-%m")
        spent = self.conn.execute(
            "SELECT COALESCE(SUM(cost),0) FROM entries WHERE ts LIKE ?",
            (prefix + "%",)).fetchone()[0] or 0.0
        days_in_month = calendar.monthrange(today.year, today.month)[1]
        day = today.day
        run_rate = spent / day if day else 0.0
        return {"spent": round(spent, 6), "day": day,
                "days_in_month": days_in_month,
                "days_left": days_in_month - day,
                "run_rate": round(run_rate, 6),
                "projected": round(run_rate * days_in_month, 6)}

    def compare_periods(self, period_a: str = "today",
                        period_b: str = "week") -> dict:
        """Per-tool cost delta between two periods.

        Returns {"a": summary, "b": summary, "delta": {tool: {"a",
        "b", "change"}}, "total_change"} where change is b - a. The
        panel for "spending jumped this week — which tool?"
        """
        a = self.summary(period_a)
        b = self.summary(period_b)
        tools = sorted(set(a) | set(b))
        delta = {}
        for t in tools:
            ca = (a.get(t) or {}).get("cost", 0.0)
            cb = (b.get(t) or {}).get("cost", 0.0)
            delta[t] = {"a": ca, "b": cb, "change": round(cb - ca, 6)}
        total_a = round(sum(v["cost"] for v in a.values()), 6)
        total_b = round(sum(v["cost"] for v in b.values()), 6)
        return {"a": a, "b": b, "delta": delta,
                "total_change": round(total_b - total_a, 6)}
