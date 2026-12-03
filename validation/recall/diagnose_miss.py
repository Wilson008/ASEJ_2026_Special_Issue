"""Why did the search miss NASA cFS and Trusted Firmware-A?
Needs GITHUB_TOKEN. Uses 8 code-search requests (~1.5 min). Usage: python diagnose_miss.py"""
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request

TOKEN = os.environ["GITHUB_TOKEN"]
CHECKS = {
    "ARM-software/arm-trusted-firmware": ['"MISRA" extension:rst', '"MISRA" extension:md',
                                          '"MISRA" extension:txt', '"cppcheck-suppress misra"'],
    "nasa/cFS": ['"MISRA" extension:md', '"MISRA" path:.github/workflows',
                 'misra path:.github', 'misra extension:qls'],
}


def search(q):
    url = "https://api.github.com/search/code?" + urllib.parse.urlencode({"q": q, "per_page": 5})
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "Authorization": "Bearer " + TOKEN,
                                               "User-Agent": "diagnose"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
        return d["total_count"], d.get("incomplete_results"), [i["path"] for i in d["items"]]
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}", None, []


print("1) Repository-restricted searches (does the API find the evidence at all?)")
for repo, queries in CHECKS.items():
    print(f"\n  {repo}")
    for q in queries:
        total, inc, paths = search(f"{q} repo:{repo}")
        print(f"    {q:35} total={total} incomplete={inc} {paths[:3]}")
        time.sleep(10)

print("\n2) Incomplete results in our MISRA documentation queries")
c = sqlite3.connect("safety_repos.sqlite", timeout=60)
for base_id, n, inc in c.execute(
        "SELECT s.base_id, COUNT(*), SUM(s.incomplete) FROM shards s JOIN base_queries b "
        "ON s.base_id=b.id WHERE b.term='MISRA' AND b.signal='doc' GROUP BY s.base_id"):
    print(f"  {base_id:30} shards={n} incomplete={inc}")
