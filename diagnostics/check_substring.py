"""Check whether the collected hits contain substring false positives such as
CONFIG_BOOT_RUNFROMISRAM (RUNFRO-MISRA-M). Usage: python check_substring.py"""
import sqlite3

c = sqlite3.connect("safety_repos.sqlite", timeout=60)

print("Hits in apache/nuttx (MISRA term), by channel and path:")
rows = c.execute("SELECT location, path FROM hits WHERE lower(repo)='apache/nuttx' AND term='MISRA' "
                 "ORDER BY location, path").fetchall()
for loc, path in rows:
    print(f"  {loc:20} {path}")
print(f"  total: {len(rows)}")

print("\nBuild-channel hits under a boards/ directory (typical place of RUNFROMISRAM):")
n_boards = c.execute("SELECT COUNT(*), COUNT(DISTINCT repo) FROM hits WHERE term='MISRA' "
                     "AND signal='build' AND path LIKE '%boards/%'").fetchone()
n_build = c.execute("SELECT COUNT(*), COUNT(DISTINCT repo) FROM hits WHERE term='MISRA' "
                    "AND signal='build'").fetchone()
print(f"  {n_boards[0]} hits in {n_boards[1]} repos (all build hits: {n_build[0]} in {n_build[1]} repos)")

print("\nExamples (up to 15):")
for repo, path in c.execute("SELECT repo, path FROM hits WHERE term='MISRA' AND signal='build' "
                            "AND path LIKE '%boards/%' LIMIT 15"):
    print(f"  {repo}  {path}")
