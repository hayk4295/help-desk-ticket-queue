# Help Desk Ticket Queue

A local SQLite CLI for creating, prioritizing, assigning, and tracking support requests. The queue sorts urgent, high, normal, then low priority; ties use ticket ID in creation order. Python 3.10+, no dependencies.

```text
python queue_cli.py --db lab.db new "Desktop cannot print" --priority high
python queue_cli.py --db lab.db new "Request a spare keyboard"
python queue_cli.py --db lab.db list
python queue_cli.py --db lab.db assign 1 "Lab technician"
python queue_cli.py --db lab.db state 1 in_progress
python queue_cli.py --db lab.db state 1 waiting
python queue_cli.py --db lab.db show 1
```

Use a new database for this example. Moving a ticket into progress requires an assignee. State flow: open can move into progress or close; in progress can wait or close; waiting can move into progress or close; a closed ticket can reopen. Changes and history entries are written in the same transaction. List defaults to active tickets; use `--state all` or `--assignee` for other views. Errors exit 2. The tool does not authenticate people, send email, or store attachments. Avoid sensitive data in tickets and keep the database private.

**Exercise:** Close the printer ticket and check that it disappears from the default queue but remains in `list --state closed`. Reopen it and review its history.

```text
python -m unittest discover -v
```
