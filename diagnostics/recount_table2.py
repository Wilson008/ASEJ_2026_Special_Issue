"""Recount Table 2 (candidate repositories per channel).
CMakeLists.txt files matched by the documentation query (extension:txt) are
counted under the build channel. Usage: python recount_table2.py"""
import sqlite3

c = sqlite3.connect("safety_repos.sqlite", timeout=60)

LABELS = [("doc", "Documentation"), ("repo_text", "Repository text"),
          ("tool_config", "Tool configuration"), ("build", "Build"),
          ("ci", "CI"), ("repo_topic", "Topic"), ("annotation", "Deviation annotation")]

repos = {}
moved = 0
for repo, signal, path in c.execute("SELECT repo, signal, path FROM hits WHERE term='MISRA'"):
    if signal == "doc" and path.split("/")[-1] == "CMakeLists.txt":
        signal = "build"
        moved += 1
    repos.setdefault(signal, set()).add(repo)

total = c.execute("SELECT COUNT(DISTINCT repo) FROM hits WHERE term='MISRA'").fetchone()[0]
print(f"documentation hits moved to build (CMakeLists.txt): {moved}\n")
rows = sorted(((label, len(repos.get(sig, ()))) for sig, label in LABELS if sig in repos),
              key=lambda x: -x[1])
for label, n in rows:
    print(f"{label} & {n:,} \\\\")
print("\\midrule")
print(f"Total (distinct) & {total:,} \\\\")
