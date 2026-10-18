"""agentbill CLI: record token usage and report cost per tool."""
import argparse
import json

from .bill import Ledger


def main():
    ap = argparse.ArgumentParser(prog="agentbill")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="record a call")
    a.add_argument("tool", choices=["claude-code", "cursor", "codex"])
    a.add_argument("--model", default="other")
    a.add_argument("--tokens-in", type=int, default=0)
    a.add_argument("--tokens-out", type=int, default=0)

    r = sub.add_parser("report", help="aggregate by tool")
    r.add_argument("period", nargs="?", default="today",
                   choices=["today", "week", "all"])
    r.add_argument("--by-model", action="store_true",
                   help="aggregate by model family instead of tool")

    e = sub.add_parser("export", help="write entries to CSV")
    e.add_argument("--out", default=None)

    dl = sub.add_parser("delete", help="remove a recorded entry by id")
    dl.add_argument("entry_id", type=int)

    m = sub.add_parser("monthly", help="full calendar-month report")
    m.add_argument("ym", help="YYYY-MM (e.g. 2026-10)")

    b = sub.add_parser("budget", help="set or check monthly budgets")
    bsub = b.add_subparsers(dest="bcmd", required=True)
    bs = bsub.add_parser("set", help="set a budget cap")
    bs.add_argument("tool", choices=["claude-code", "cursor", "codex"])
    bs.add_argument("--limit", type=float, required=True, help="monthly $ cap")
    bsub.add_parser("status", help="show spending vs budget")
    ba = bsub.add_parser("alert", help="tools over or near their budget")
    ba.add_argument("--warn-at", type=float, default=0.8,
                    help="warn when spending reaches this fraction (0.8)")

    args = ap.parse_args()
    ledger = Ledger()

    if args.cmd == "add":
        rid = ledger.add(args.tool, args.model,
                         args.tokens_in, args.tokens_out)
        print(json.dumps({"recorded": True, "id": rid}))
    elif args.cmd == "report":
        if getattr(args, "by_model", False):
            print(json.dumps(ledger.usage_by_model(period=args.period), indent=2))
        else:
            print(json.dumps(ledger.summary(period=args.period), indent=2))
        print(f"total: ${ledger.total_cost(period=args.period)}")
    elif args.cmd == "export":
        out = ledger.export_csv(args.out)
        print(json.dumps({"exported": str(out)}))
    elif args.cmd == "delete":
        ok = ledger.delete_entry(args.entry_id)
        print(json.dumps({"deleted": ok, "id": args.entry_id}))
    elif args.cmd == "monthly":
        try:
            year, month = (int(p) for p in args.ym.split("-"))
        except ValueError:
            raise SystemExit("expected YYYY-MM, e.g. 2026-10")
        print(json.dumps(ledger.monthly_report(year, month), indent=2))
    elif args.cmd == "budget":
        if args.bcmd == "set":
            over = ledger.set_budget(args.tool, args.limit)
            print(json.dumps({"budget": args.tool, "limit": args.limit,
                              "already_over": over}))
        elif args.bcmd == "status":
            print(json.dumps(ledger.budget_status(), indent=2))
        elif args.bcmd == "alert":
            print(json.dumps(ledger.budget_alert(warn_at=args.warn_at),
                             indent=2))
    ledger.close()


if __name__ == "__main__":
    main()
