import sqlite3

connection = sqlite3.connect("/app/data/splitarr.db")
connection.row_factory = sqlite3.Row

row = connection.execute("select * from scan_tasks order by id desc limit 1").fetchone()
assert row is not None, "no scan tasks"
assert row["status"] == "completed", dict(row)
assert row["total_files"] == 3, dict(row)
assert row["processed_files"] == 3, dict(row)
assert row["error_message"] is None, dict(row)

print("WATCHDOG_SCAN_OK id=%d" % row["id"])
