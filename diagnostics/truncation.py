"""Count truncated shards for the six MISRA channels. Usage: python truncation.py"""
import sqlite3

c = sqlite3.connect("safety_repos.sqlite")
SCOPE = """
FROM shards s JOIN base_queries b ON s.base_id = b.id
WHERE b.term = 'MISRA' AND b.location NOT IN ('src_c', 'src_cpp')
"""

n_shards = c.execute("SELECT COUNT(*) " + SCOPE).fetchone()[0]
n_trunc, lost = c.execute(
    "SELECT COUNT(*), COALESCE(SUM(s.total - 1000), 0) " + SCOPE + " AND s.truncated = 1").fetchone()

print("shards in scope   :", n_shards)
print("truncated shards N:", n_trunc)
print("results not retrievable (sum over truncated shards):", lost)

if n_trunc:
    print("\ntruncated shards:")
    for base_id, q, total in c.execute(
            "SELECT s.base_id, s.q, s.total " + SCOPE + " AND s.truncated = 1 ORDER BY s.total DESC"):
        print(f"  {total:>7}  {q}")
