import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/"tickets.db"

    def cli(self,*args):
        return subprocess.run([sys.executable,str(ROOT/"queue_cli.py"),"--db",str(self.db),*args],
                              capture_output=True,text=True,timeout=10)

    def check(self,*args):
        result = self.cli(*args)
        self.assertEqual(result.returncode,0,result.stderr)
        return json.loads(result.stdout)

    def test_real_priority_and_fifo_queue(self):
        self.check("new","Standard")
        self.check("new","Urgent first","--priority","urgent")
        self.check("new","Urgent second","--priority","urgent")
        self.assertEqual([r["id"] for r in self.check("list")],[2,3,1])

    def test_full_ticket_state_history(self):
        number = str(self.check("new","Printer offline")["id"])
        self.check("assign",number,"Technician")
        self.check("state",number,"in_progress")
        self.check("state",number,"waiting")
        self.check("state",number,"closed")
        self.assertEqual(self.check("list"),[])
        self.assertEqual(self.check("list","--state","closed")[0]["id"],1)
        self.check("state",number,"open")
        item = self.check("show",number)
        self.assertEqual(item["state"],"open")
        self.assertEqual([e["action"] for e in item["history"]],["created","assigned","state","state","state","state"])
        self.assertEqual(self.check("list","--assignee","Technician")[0]["id"],1)

    def test_illegal_transitions_rollback(self):
        number = str(self.check("new","No credentials")["id"])
        for state in ("in_progress","waiting"):
            self.assertEqual(self.cli("state",number,state).returncode,2)
        item = self.check("show",number)
        self.assertEqual(item["state"],"open")
        self.assertEqual(len(item["history"]),1)

    def test_listing_empty_queue_does_not_create_db(self):
        self.assertEqual(self.check("list"),[])
        self.assertFalse(self.db.exists())
