# agentbill

> Track token usage and dollar cost across Claude Code, Cursor, Codex, and other AI
> coding agents. Zero-config, terminal-first.

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](#)

AI coding tools bill by the token. You switch between Claude Code, Cursor, and
Codex during a week and have no idea what it actually costs you. `agentbill`
reads the local usage logs these tools already write and prints one terminal
table: how many tokens, how many dollars, per tool, today.

## Install

```bash
git clone https://github.com/connectjackofficial-source/agentbill.git
cd agentbill
python -m pip install -r requirements.txt
```

## Usage

```bash
# record a call (from your own scripts or the log parsers)
python -m agentbill add claude-code --model claude-sonnet --tokens-in 1000 --tokens-out 500

# report per tool (today / week / all)
python -m agentbill report today
python -m agentbill report week

# same report, but grouped by model family instead of tool
python -m agentbill report today --by-model

# export everything to CSV for a spreadsheet
python -m agentbill export --out ledger.csv

# cap monthly spend per tool
python -m agentbill budget set claude-code --limit 20
python -m agentbill budget status
# {"claude-code": {"spent": 3.2, "limit": 20.0, "remaining": 16.8, "over": false}}

# daily cost series for charting (gap-free, N days)
python -m agentbill report --by-day 14

# which tools are over / near their monthly budget?
python -m agentbill budget alert
# [{"tool": "claude-code", "spent": 18.2, "limit": 20.0, "usage": 0.91, "level": "warn"}]

# undo a mistaken recording, or report a full calendar month
python -m agentbill delete 42
# {"deleted": true, "id": 42}
python -m agentbill monthly 2026-10
# {"year": 2026, "month": 10, "total_cost": 5.4, "calls": 31, "by_tool": {...}, ...}

# one-shot JSON report for CI/dashboards (tools, models, daily series)
python -m agentbill report all --json

# drop entries older than N days (ledger janitor)
python -m agentbill prune --keep-days 90
# {"removed": 128}
```

## Backups & restore

Export every entry to CSV, move it anywhere, and restore it later —
existing ids are skipped, so re-importing a file twice is safe:

```python
from agentbill.bill import Ledger

ledger = Ledger()
csv_path = ledger.export_csv()          # write snapshot
restored = Ledger()                     # fresh db
restored.import_csv(csv_path)           # {"imported": 42}
```

As a library, the daily series is one call — every day is present (zero
cost on idle days), so you can feed it straight into a chart:

```python
from agentbill.bill import Ledger
series = Ledger().cost_by_day(days=30)
# [{"day": "2026-09-14", "calls": 12, "tokens_in": 3400, "tokens_out": 900, "cost": 0.012}, ...]
```

## Budget forecasting

Mid-month, the question is not "what did I spend" but "am I about to
blow the budget". The run-rate projection answers it in one call, and the
period comparison tells you which tool moved:

```python
ledger = Ledger()
ledger.forecast_month_end()
# {"spent": 4.2, "day": 12, "days_in_month": 30, "days_left": 18,
#  "run_rate": 0.35, "projected": 10.5}

ledger.compare_periods("all", "week")
# {"a": {...}, "b": {...}, "delta": {"claude-code": {"a": 12.0, "b": 3.2, "change": -8.8}}, ...}
```

## How it works

A local SQLite ledger (`~/.agentbill/ledger.db`) stores every call. Costs are
estimated from per-model-family prices (input/output per 1k tokens) with zero
configuration. Log parsers for Claude Code / Cursor / Codex feed into the
same ledger.

## FAQ

**Why not just check the provider dashboard?** Because you use three providers.
This gives you one table.

**Are the prices exact?** They are approximate model-family rates. Pass exact
costs if you need invoice-grade numbers.

## License

MIT
