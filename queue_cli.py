"""Manage a local help desk queue with SQLite, priority ordering, and state history."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

PRIORITIES = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
TRANSITIONS = {"open": {"in_progress", "closed"}, "in_progress": {"waiting", "closed"},
               "waiting": {"in_progress", "closed"}, "closed": {"open"}}
COLUMNS = "id,title,priority,state,assignee,created_at,updated_at"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def text(value, limit, label):
    value = value.strip()
    if not 1 <= len(value) <= limit:
        raise ValueError(f"{label} must be 1–{limit} characters")
    return value


def setup(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS tickets (
      id INTEGER PRIMARY KEY, title TEXT NOT NULL, priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 3),
      state TEXT NOT NULL CHECK(state IN ('open','in_progress','waiting','closed')), assignee TEXT,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ticket_order ON tickets(state,priority,id);
    CREATE TABLE IF NOT EXISTS history (
      id INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets(id), at TEXT NOT NULL,
      action TEXT NOT NULL, detail TEXT NOT NULL
    );""")


def ticket(row):
    data = dict(row)
    data["priority"] = tuple(PRIORITIES)[data["priority"]]
    return data


def lookup(db, number):
    row = db.execute(f"SELECT {COLUMNS} FROM tickets WHERE id=?", (number,)).fetchone()
    if row is None:
        raise ValueError(f"Ticket {number} not found")
    return ticket(row)


def event(db, number, at, action, detail):
    db.execute("INSERT INTO history(ticket,at,action,detail) VALUES (?,?,?,?)",
               (number, at, action, detail))


def write(db, args):
    at = now()
    db.execute("BEGIN IMMEDIATE")
    if args.operation == "new":
        title = text(args.title, 200, "Title")
        number = db.execute("INSERT INTO tickets(title,priority,state,created_at,updated_at) VALUES (?,?,'open',?,?)",
                            (title, PRIORITIES[args.priority], at, at)).lastrowid
        event(db, number, at, "created", args.priority)
    else:
        number = args.id
        current = lookup(db, number)
        if args.operation == "assign":
            if current["state"] == "closed":
                raise ValueError("Reopen the ticket before changing its assignee")
            assignee = text(args.assignee, 80, "Assignee")
            if current["assignee"] != assignee:
                db.execute("UPDATE tickets SET assignee=?, updated_at=? WHERE id=?", (assignee, at, number))
                event(db, number, at, "assigned", assignee)
        else:
            previous = current["state"]
            if args.state not in TRANSITIONS[previous]:
                raise ValueError(f"Transition {previous} → {args.state} is not allowed")
            if args.state == "in_progress" and not current["assignee"]:
                raise ValueError("Assign someone before moving the ticket into progress")
            db.execute("UPDATE tickets SET state=?, updated_at=? WHERE id=?", (args.state, at, number))
            event(db, number, at, "state", f"{previous} → {args.state}")
    return lookup(db, number)


def read(db, args):
    if args.operation == "show":
        output = lookup(db, args.id)
        output["history"] = [dict(row) for row in db.execute(
            "SELECT at,action,detail FROM history WHERE ticket=? ORDER BY id",(args.id,))]
        return output
    criteria = ["state != 'closed'"] if args.state == "active" else (
        [] if args.state == "all" else ["state=?"])
    values = [] if args.state in ("active","all") else [args.state]
    if args.assignee is not None:
        criteria.append("assignee=?")
        values.append(args.assignee)
    where = (" WHERE " + " AND ".join(criteria)) if criteria else ""
    return [ticket(row) for row in db.execute(f"SELECT {COLUMNS} FROM tickets{where} ORDER BY priority,id", values)]


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--db", type=Path, required=True)
    sub = cli.add_subparsers(dest="operation", required=True)
    new = sub.add_parser("new")
    new.add_argument("title")
    new.add_argument("--priority", choices=PRIORITIES, default="normal")
    listing = sub.add_parser("list")
    listing.add_argument("--state", choices=("active","all",*TRANSITIONS), default="active")
    listing.add_argument("--assignee")
    for op in ("show","assign","state"):
        item = sub.add_parser(op)
        item.add_argument("id", type=int)
        if op == "assign":
            item.add_argument("assignee")
        if op == "state":
            item.add_argument("state", choices=TRANSITIONS)
    args = cli.parse_args(argv)
    try:
        retrieving = args.operation in {"list","show"}
        if retrieving and not args.db.is_file():
            if args.operation == "show":
                raise ValueError(f"Ticket {args.id} not found")
            output = []
        elif retrieving:
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                output = read(db,args)
        else:
            with closing(sqlite3.connect(args.db,timeout=5)) as db, db:
                db.row_factory = sqlite3.Row
                setup(db)
                output = write(db,args)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"help-desk: {exc}",file=sys.stderr)
        return 2
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
