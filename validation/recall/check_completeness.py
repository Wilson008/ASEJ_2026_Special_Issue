"""(1) Did we retrieve all results of each MISRA code query?
(2) Which deviation-annotation query matches Trusted Firmware-A?
Needs GITHUB_TOKEN for part 2 (4 requests). Usage: python check_completeness.py"""
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request

c = sqlite3.connect("safety_repos.sqlite", timeout=60)

print("1) Expected vs retrieved hits per MISRA code query")
print(f"  {'base query':32} {'expected':>9} {'retrieved':>9} {'ratio':>6} {'unfinished shards':>18}")
for base_id, in c.execute("SELECT id FROM base_queries WHERE term='MISRA' AND endpoint='code' "
                          "AND signal != 'source' ORDER BY id"):
    expected = c.execute("SELECT COALESCE(SUM(MIN(total, 1000)), 0) FROM shards WHERE base_id=?",
                         (base_id,)).fetchone()[0]
    retrieved = c.execute("SELECT COUNT(*) FROM hits WHERE base_id=?", (base_id,)).fetchone()[0]
    unfinished = c.execute("SELECT COUNT(*) FROM shards WHERE base_id=? AND done=0",
                           (base_id,)).fetchone()[0]
    ratio = f"{retrieved / expected:.2f}" if expected else "-"
    print(f"  {base_id:32} {expected:>9} {retrieved:>9} {ratio:>6} {unfinished:>18}")
print("  (retrieved counts distinct (repo, path) pairs, so duplicates across pages lower it slightly)")

print("\n2) Annotation query variants on Trusted Firmware-A")
token = os.environ.get("GITHUB_TOKEN")
if not token:
    print("  GITHUB_TOKEN not set, skipped")
else:
    for q in ['"cppcheck-suppress misra"', 'cppcheck-suppress misra',
              '"misra-c2012"', 'cppcheck-suppress misra-c2012']:
        full = f"{q} repo:ARM-software/arm-trusted-firmware"
        url = "https://api.github.com/search/code?" + urllib.parse.urlencode({"q": full, "per_page": 3})
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "Authorization": "Bearer " + token,
                                                   "User-Agent": "check"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
            print(f"  {q:35} total={d['total_count']} {[i['path'] for i in d['items']]}")
        except urllib.error.HTTPError as e:
            print(f"  {q:35} HTTP {e.code}")
        time.sleep(10)
