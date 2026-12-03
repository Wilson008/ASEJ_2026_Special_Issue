"""Show collection progress. Usage: python progress.py"""
import os
import sqlite3

from collect_repos import active_plan

DB = "safety_repos.sqlite"
LOG = "collect_repos.log"
ACTIVE_IDS = [b["id"] for b in active_plan()]

c = sqlite3.connect(DB, timeout=60)


def q(sql, args=()):
    return c.execute(sql, args).fetchone()[0]


marks = ",".join("?" * len(ACTIVE_IDS))
print("base queries done  :", q(f"SELECT COUNT(*) FROM base_queries WHERE sharded=1 AND id IN ({marks})",
                                ACTIVE_IDS), "/", len(ACTIVE_IDS))
print("MISRA repos        :", q("SELECT COUNT(DISTINCT repo) FROM hits WHERE term='MISRA'"))
print("metadata fetched   :", q("SELECT COUNT(*) FROM repos WHERE status != 504"),
      "  (timed out, retried on next 'meta':", q("SELECT COUNT(*) FROM repos WHERE status = 504"), ")")

print("\nMISRA repos by signal type:")
for sig, n in c.execute("SELECT signal, COUNT(DISTINCT repo) FROM hits WHERE term='MISRA' "
                        "GROUP BY signal ORDER BY 2 DESC"):
    print(f"  {sig:12} {n}")

if os.path.exists(LOG):
    with open(LOG, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()[-5:]
    print("\nlast log lines:")
    print("".join(lines).rstrip() if lines else "  (log is empty)")
else:
    print("\nlog file not found in this folder")
