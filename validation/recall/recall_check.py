"""
recall_check.py - quasi-gold-standard recall check for the repository search.

  python recall_check.py

Reads gold_candidates.csv. Only rows with adopts_misra = 1 form the gold
standard (adoption must be confirmed from the project's own documentation,
with the source in evidence_url). For each gold project, reports whether the
search retrieved it and through which channels. Prints [K] and [M].
"""
import csv
import sqlite3

DB = "safety_repos.sqlite"
GOLD = "gold_candidates.csv"

c = sqlite3.connect(DB, timeout=60)
channels = {}
for repo, signal in c.execute("SELECT DISTINCT repo, signal FROM hits WHERE term='MISRA'"):
    channels.setdefault(repo.lower(), set()).add(signal)
# Repositories may have been renamed: map current names to the searched names.
for searched, current in c.execute("SELECT full_name, current_name FROM repos WHERE current_name IS NOT NULL"):
    if searched.lower() in channels and current.lower() != searched.lower():
        channels.setdefault(current.lower(), set()).update(channels[searched.lower()])

with open(GOLD, encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
gold = [r for r in rows if r["adopts_misra"].strip() == "1"]
pending = [r for r in rows if r["adopts_misra"].strip() not in ("0", "1")]

found = 0
print(f"{'project':32} {'retrieved':9} channels")
for r in gold:
    sig = channels.get(r["repo"].strip().lower())
    found += bool(sig)
    print(f"{r['project']:32} {'yes' if sig else 'NO':9} {', '.join(sorted(sig)) if sig else ''}")

print(f"\n[K] retrieved / [M] gold-standard projects: {found} / {len(gold)}")
if pending:
    print(f"note: {len(pending)} candidates not yet verified (adopts_misra empty): "
          + ", ".join(r["project"] for r in pending))
