"""
sample_source.py - random sample of the dropped source-code channel
("MISRA" in C/C++ source files), to justify dropping it (Threats to Validity).

  python sample_source.py draw      # draw the sample -> source_sample.csv (~100 API requests, ~15-20 min)
  python sample_source.py summary   # compute [Y] and [Z] from source_sample.csv

Sampling: one result at a time. A shard of the source query is chosen with
probability proportional to its retrievable size (min(total, 1000)), then a
uniformly random result within that shard. Fixed seed for reproducibility.

For each sampled file:
  in_six_channels   1 if the repository was already retrieved by one of the
                    six channels (repo text, topic, tool config, CI, build, docs)
  auto_third_party  1 if the file path matches a third-party path pattern
                    (pre-label only)
  manual_third_party  fill in by hand: 1 = third-party code, 0 = project-owned.
                    'summary' uses this column when filled, else auto_third_party.
"""
import csv
import os
import random
import re
import sys

import collect_repos as cr

DB = "safety_repos.sqlite"
OUT = "source_sample.csv"
SAMPLE_SIZE = 100
SEED = 20261202
SIX_CHANNELS = ("repo_text", "repo_topic", "tool_config", "ci", "build", "doc")

# Path components that usually indicate vendored third-party code.
# Draft of the S2 pattern list: fix it before drawing the sample and report it.
THIRD_PARTY_PATTERNS = [
    r"vendor", r"vendors", r"third[_-]?party", r"3rd[_-]?party", r"external", r"extern",
    r"deps", r"contrib", r"cmsis", r"drivers?", r".*hal[_-]?driver.*", r"hal",
    r"bsp", r"libsrc", r"sdk", r".*[_-]sdk", r"middlewares?", r"freertos",
]
_TP = re.compile(r"^(" + "|".join(THIRD_PARTY_PATTERNS) + r")$", re.IGNORECASE)


def third_party_match(path):
    for part in path.split("/")[:-1]:  # directories only, not the file name
        if _TP.match(part):
            return part
    return ""


def draw(token):
    conn = cr.open_db(DB)
    shards = conn.execute(
        "SELECT s.q, s.total FROM shards s JOIN base_queries b ON s.base_id = b.id "
        "WHERE b.term = 'MISRA' AND b.signal = 'source' AND s.total > 0").fetchall()
    if not shards:
        sys.exit("No source-query shards found in the database.")
    weights = [min(t, 1000) for _, t in shards]
    print(f"sampling frame: {len(shards)} shards, {sum(weights)} retrievable results")

    six = {r[0] for r in conn.execute(
        "SELECT DISTINCT repo FROM hits WHERE term='MISRA' AND signal IN (%s)"
        % ",".join("?" * len(SIX_CHANNELS)), SIX_CHANNELS)}

    rng = random.Random(SEED)
    rows, seen = [], set()
    attempts = 0
    while len(rows) < SAMPLE_SIZE and attempts < SAMPLE_SIZE * 3:
        attempts += 1
        q, total = rng.choices(shards, weights=weights)[0]
        i = rng.randrange(min(total, 1000))
        status, data = cr.api_get("/search/code", {"q": q, "per_page": 100, "page": i // 100 + 1},
                                  "code", token)
        items = (data or {}).get("items", [])
        if not items:
            continue
        it = items[min(i % 100, len(items) - 1)]
        key = (it["repository"]["full_name"], it["path"])
        if key in seen:
            continue
        seen.add(key)
        repo, path = key
        match = third_party_match(path)
        rows.append({
            "idx": len(rows) + 1, "repo": repo, "path": path, "html_url": it.get("html_url", ""),
            "in_six_channels": int(repo in six), "auto_third_party": int(bool(match)),
            "matched_dir": match, "manual_third_party": "", "notes": "", "shard_query": q,
        })
        print(f"[{len(rows):3}/{SAMPLE_SIZE}] {repo}  {path}")

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {len(rows)} rows to {OUT}. Fill 'manual_third_party' (1/0), then run 'summary'.")


def summary():
    with open(OUT, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    n = len(rows)
    manual = [r for r in rows if r["manual_third_party"].strip() in ("0", "1")]
    if len(manual) == n:
        tp, basis = sum(int(r["manual_third_party"]) for r in rows), "manual labels"
        agree = sum(r["manual_third_party"].strip() == r["auto_third_party"] for r in rows)
        print(f"auto pre-label agrees with manual label in {agree}/{n} cases")
    else:
        tp, basis = sum(int(r["auto_third_party"]) for r in rows), \
            f"AUTO pre-labels ({len(manual)}/{n} manually labelled; finish labelling before reporting)"
        print(basis)
    six = sum(int(r["in_six_channels"]) for r in rows)
    repos = {r["repo"] for r in rows}
    six_repos = {r["repo"] for r in rows if r["in_six_channels"] == "1"}
    print(f"\nsample size n                       : {n} files from {len(repos)} repositories")
    print(f"[Y] in third-party code             : {tp}/{n} = {100 * tp / n:.0f}%  ({basis.split(' (')[0]})")
    print(f"[Z] repos already in six channels   : {len(six_repos)}/{len(repos)} = "
          f"{100 * len(six_repos) / len(repos):.0f}% of sampled repositories "
          f"({six}/{n} files)")

    # Key question: what do the repositories found ONLY by the source channel contain?
    label = "manual_third_party" if len(manual) == n else "auto_third_party"
    new_rows = [r for r in rows if r["in_six_channels"] == "0"]
    new_tp = sum(int(r[label]) for r in new_rows)
    if new_rows:
        print(f"[W] files from repos NOT in six channels that are third-party: "
              f"{new_tp}/{len(new_rows)} = {100 * new_tp / len(new_rows):.0f}%  ({label})")
        owned = [r for r in new_rows if r[label] == "0"]
        if owned:
            print("    project-owned matches in repos found only via source code:")
            for r in owned:
                print(f"      {r['repo']}  {r['path']}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("draw", "summary"):
        sys.exit(__doc__)
    if sys.argv[1] == "draw":
        draw(os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN not set"))
    else:
        summary()
