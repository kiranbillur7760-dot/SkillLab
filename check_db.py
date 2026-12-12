import sqlite3
c = sqlite3.connect("campus_companion.db")
print("Tables:", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")])
for row in c.execute("SELECT project_id, student_name, event_name, topic, status FROM projects"):
    print(row)
c.close()
