"""Show sample files from the truncated shards. Usage: python peek_truncated.py
Needs GITHUB_TOKEN. Uses 4 code-search requests."""
import json
import os
import time
import urllib.parse
import urllib.request

QUERIES = [
    '"MISRA" extension:txt size:106..106',
    '"MISRA" extension:txt size:52331..52331',
    '"MISRA" extension:txt size:104..104',
    '"MISRA" extension:txt size:277015..277015',
]
headers = {"Accept": "application/vnd.github+json",
           "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
           "User-Agent": "peek"}

for q in QUERIES:
    url = "https://api.github.com/search/code?" + urllib.parse.urlencode({"q": q, "per_page": 5})
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        data = json.load(r)
    print(f"\n{q}   (total {data['total_count']})")
    for it in data["items"]:
        print(f"  {it['repository']['full_name']:45} {it['path']}")
    time.sleep(10)
