#!/usr/bin/env python3
"""
collect_repos.py - Stage 1 of "Same Bar, Same Gates?":
systematic GitHub search for repositories that mention MISRA or
functional-safety standards.

* Standard library only (Python 3.8+), no pip install needed.
* Resumable: all progress lives in an SQLite file. Kill it, restart it,
  it continues where it stopped.
* Version 2 (2026-12-02): code searches for MISRA only, ordered
  tool_config > ci > build > doc > source; metadata via batched GraphQL
  (adds pr_count, last_commit_at, c_cpp_share); code-search interval 9 s.
* Version 2.3 (2026-12-02): source-code channel dropped; targeted query
  for MISRA deviation annotations ("cppcheck-suppress misra") added.
* Version 2.4 (2026-12-02), one revision round after the recall check:
  CI channel extended to the whole .github directory; annotation query
  unquoted so that "cppcheck-suppress [misra-...]" matches.
* Collects only; it does NOT filter. Filtering (forks, activity, tool
  repos, tutorials, ...) is done afterwards on the exported CSV so that
  every exclusion step can be reported.

Usage
-----
  export GITHUB_TOKEN=ghp_xxx        # any token; no scopes needed (public data)
  python3 collect_repos.py plan      # print the query plan, no network
  python3 collect_repos.py all       # search -> metadata -> export
  python3 collect_repos.py search    # only the searches
  python3 collect_repos.py meta      # only repository metadata
  python3 collect_repos.py export    # only write the CSV files

Options: --db FILE (default safety_repos.sqlite), --out DIR (default .),
         --limit N (only the first N base queries; for a smoke test)

Outputs (in --out)
------------------
  repos.csv    one row per repository: matched terms, signal types,
               signal strength, metadata (stars, fork, archived, pushed_at, ...)
  hits.csv     raw hits: repo, term, location, signal, file path
  queries.csv  every executed query (base and shard) with total_count,
               incomplete flag, truncation flag and timestamp -> for the paper
"""

import argparse
import csv
import datetime as dt
import json
import logging
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"

# --------------------------------------------------------------------------
# Search space. Edit here, not in the code below.
# --------------------------------------------------------------------------

# Search term key -> query phrase.
TERMS = {
    "MISRA": '"MISRA"',
    "ISO 26262": '"ISO 26262"',
    "IEC 61508": '"IEC 61508"',
    "DO-178C": '"DO-178C"',
    "EN 50128": '"EN 50128"',
    "EN 50716": '"EN 50716"',
    "IEC 62304": '"IEC 62304"',
    "ASIL": '"ASIL"',
    "functional safety": '"functional safety"',
}

# Where to look in files (code search), and which signal type a hit counts as.
CODE_LOCATIONS = {
    "doc_md":      ("extension:md", "doc"),
    "doc_rst":     ("extension:rst", "doc"),
    "doc_adoc":    ("extension:adoc", "doc"),
    "doc_txt":     ("extension:txt", "doc"),
    "ci_gha":      ("path:.github/workflows", "ci"),
    # Added after the recall check (2026-12-02): CI-related configuration
    # outside workflows, e.g. CodeQL query suites in .github/codeql.
    "ci_github":   ("path:.github", "ci"),
    "ci_gitlab":   ("filename:.gitlab-ci.yml", "ci"),
    "ci_jenkins":  ("filename:Jenkinsfile", "ci"),
    "build_cmake": ("filename:CMakeLists.txt", "build"),
    "build_make":  ("filename:Makefile", "build"),
    "src_c":       ("language:C", "source"),
    "src_cpp":     ("language:C++", "source"),
}

# Queries that indicate an actually configured MISRA checker.
TOOL_CONFIG = {
    "cfg_cppcheck_addon": ('"addon=misra"', "MISRA"),
    "cfg_cppcheck_script": ('"misra.py"', "MISRA"),
    "cfg_misra_json": ("filename:misra.json", "MISRA"),
    "cfg_pclint_lnt": ("misra extension:lnt", "MISRA"),
    "cfg_polyspace": ("misra polyspace", "MISRA"),
}

# GitHub topics (repository search).
TOPICS = {
    "misra": "MISRA",
    "misra-c": "MISRA",
    "misra-cpp": "MISRA",
    "functional-safety": "functional safety",
    "iso26262": "ISO 26262",
    "iso-26262": "ISO 26262",
    "iec61508": "IEC 61508",
    "iec-61508": "IEC 61508",
    "do-178c": "DO-178C",
    "iec62304": "IEC 62304",
}

# Source-level evidence that a project runs MISRA checks (deviation annotations).
# Replaces the dropped source-code channel (2026-12-02).
ANNOTATION = {
    # Unquoted after the recall check: the quoted phrase misses the common form
    # "cppcheck-suppress [misra-c2012-x.y]" (bracket between the two tokens).
    "ann_cppcheck_suppress": ('cppcheck-suppress misra', "MISRA"),
}

STRONG_SIGNALS = {"tool_config", "ci", "annotation"}

# Code search only indexes files < 384 KB; size: is in bytes.
CODE_SIZE_MAX = 400_000
REPO_CREATED_MIN = dt.date(2008, 1, 1)
SEARCH_CAP = 1000  # GitHub returns at most 1000 results per query

# Minimum seconds between calls, per rate-limit bucket.
# Code search: 10 req/min (9 s keeps a margin and avoids 429 churn);
# other search: 30 req/min; core: 5000 req/h; GraphQL: 5000 points/h.
MIN_INTERVAL = {"code": 9.0, "repo": 2.2, "core": 0.75, "graphql": 1.0}

# Scope decision 2026-12-02: code searches are run for MISRA only.
# Repository/topic searches for the other terms were already run and are kept
# for an overlap analysis; they are not part of the inclusion criterion.
CODE_TERMS = {"MISRA"}
# Metadata is fetched only for repositories with a hit for these terms.
META_TERMS = {"MISRA"}

# Order of code searches: strongest and cheapest signals first, the large
# and noisy source-file searches last.
SIGNAL_ORDER = {"annotation": 0, "tool_config": 0, "ci": 1, "build": 2, "doc": 3, "source": 4}

# Channels excluded from the active plan. The source-code channel ("MISRA"
# in language:C / language:C++) was dropped on 2026-12-02 (cost and
# third-party noise); its partial shards stay in the database for sampling.
DROPPED_SIGNALS = {"source"}

GRAPHQL_BATCH = 25  # 100 caused HTTP 504 (query too heavy)

# --------------------------------------------------------------------------

log = logging.getLogger("collect")
_last_call = {}


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def api_get(path, params, bucket, token, body=None):
    """GET (or POST if body is given) with throttling and rate-limit handling.
    Returns (status, json). status is 200, 403, 404, 422 or 451."""
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "safety-repo-collector",
    }
    if token:
        headers["Authorization"] = "Bearer " + token
    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    for attempt in range(10):
        wait = MIN_INTERVAL[bucket] - (time.time() - _last_call.get(bucket, 0))
        if wait > 0:
            time.sleep(wait)
        _last_call[bucket] = time.time()
        try:
            req = urllib.request.Request(url, data=data_bytes, headers=headers)
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.load(r)
                if r.headers.get("X-RateLimit-Remaining") == "0":
                    reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
                    pause = max(reset - time.time(), 0) + 2
                    log.info("rate limit used up (%s), sleeping %.0fs", bucket, pause)
                    time.sleep(pause)
                return 200, data
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            is_rate_limit = (e.code == 429 or e.headers.get("Retry-After")
                             or e.headers.get("X-RateLimit-Remaining") == "0"
                             or "rate limit" in body.lower())
            if e.code == 403 and not is_rate_limit:
                # e.g. repository access blocked: permanent, do not retry
                log.warning("HTTP 403 (not rate limit) for %s: %s", path, body[:120])
                return 403, None
            if e.code in (403, 429):
                ra = e.headers.get("Retry-After")
                if ra:
                    pause = int(ra) + 1
                elif e.headers.get("X-RateLimit-Remaining") == "0":
                    reset = int(e.headers.get("X-RateLimit-Reset", time.time() + 60))
                    pause = max(reset - time.time(), 0) + 2
                else:  # secondary rate limit without headers
                    pause = 60 * (attempt + 1)
                log.warning("HTTP %s (%s), sleeping %ss: %s", e.code, bucket, int(pause), body)
                time.sleep(pause)
                continue
            if e.code == 401:
                sys.exit("HTTP 401: GITHUB_TOKEN missing or invalid (code search needs a token).")
            if e.code in (404, 451):
                return e.code, None
            if e.code == 422:
                log.warning("HTTP 422 for %s %s: %s", path, params, body)
                return 422, None
            if e.code >= 500 and bucket == "graphql":
                # Usually a query too heavy for GitHub's time limit: let the
                # caller split the batch instead of retrying the same request.
                log.warning("HTTP %s on GraphQL, will split batch", e.code)
                return e.code, None
            if e.code >= 500:
                log.warning("HTTP %s, retrying: %s", e.code, body[:120])
                time.sleep(15 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            log.warning("network error (%s), retrying", e)
            time.sleep(15 * (attempt + 1))
    raise RuntimeError("giving up on " + url)


# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS base_queries(
  id TEXT PRIMARY KEY, endpoint TEXT, q TEXT, term TEXT, location TEXT,
  signal TEXT, total INTEGER, incomplete INTEGER, sharded INTEGER DEFAULT 0,
  executed_at TEXT);
CREATE TABLE IF NOT EXISTS shards(
  id INTEGER PRIMARY KEY AUTOINCREMENT, base_id TEXT, q TEXT, total INTEGER,
  incomplete INTEGER, truncated INTEGER DEFAULT 0, next_page INTEGER DEFAULT 1,
  done INTEGER DEFAULT 0, executed_at TEXT, UNIQUE(base_id, q));
CREATE TABLE IF NOT EXISTS hits(
  repo TEXT, base_id TEXT, term TEXT, location TEXT, signal TEXT, path TEXT,
  UNIQUE(repo, base_id, path));
CREATE TABLE IF NOT EXISTS repos(
  full_name TEXT PRIMARY KEY, status INTEGER, stars INTEGER, forks INTEGER,
  is_fork INTEGER, parent TEXT, archived INTEGER, created_at TEXT,
  pushed_at TEXT, language TEXT, size_kb INTEGER, default_branch TEXT,
  license TEXT, topics TEXT, description TEXT, html_url TEXT, fetched_at TEXT);
"""


NEW_REPO_COLUMNS = {"current_name": "TEXT", "pr_count": "INTEGER",
                    "last_commit_at": "TEXT", "c_cpp_share": "REAL"}


def open_db(path):
    # timeout: wait for another process's write instead of failing with
    # "database is locked" (e.g. a helper script running alongside).
    conn = sqlite3.connect(path, timeout=60)
    conn.executescript(SCHEMA)
    have = {r[1] for r in conn.execute("PRAGMA table_info(repos)")}
    for col, typ in NEW_REPO_COLUMNS.items():
        if col not in have:
            conn.execute(f"ALTER TABLE repos ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def plan():
    out = []
    for tkey, tq in TERMS.items():
        for lkey, (lq, signal) in CODE_LOCATIONS.items():
            out.append(dict(id=f"code|{tkey}|{lkey}", endpoint="code",
                            q=f"{tq} {lq}", term=tkey, location=lkey, signal=signal))
        out.append(dict(id=f"repo|{tkey}|text", endpoint="repo",
                        q=f"{tq} in:name,description,readme,topics",
                        term=tkey, location="repo_text", signal="repo_text"))
    for key, (q, term) in TOOL_CONFIG.items():
        out.append(dict(id=f"code|{term}|{key}", endpoint="code", q=q,
                        term=term, location=key, signal="tool_config"))
    for key, (q, term) in ANNOTATION.items():
        out.append(dict(id=f"code|{term}|{key}", endpoint="code", q=q,
                        term=term, location=key, signal="annotation"))
    for topic, term in TOPICS.items():
        out.append(dict(id=f"repo|{term}|topic:{topic}", endpoint="repo",
                        q=f"topic:{topic}", term=term, location="topic",
                        signal="repo_topic"))
    return out


# --------------------------------------------------------------------------
# Search
# --------------------------------------------------------------------------

def search(endpoint, q, page, per_page, token):
    path = "/search/code" if endpoint == "code" else "/search/repositories"
    status, data = api_get(path, {"q": q, "per_page": per_page, "page": page},
                           endpoint, token)
    return data if status == 200 else None


def count(endpoint, q, token):
    data = search(endpoint, q, 1, 1, token)
    if data is None:
        log.info("count failed: %s", q)
        return None, None
    log.info("count %6d  %s", data["total_count"], q)
    return data["total_count"], int(bool(data.get("incomplete_results")))


def add_shard(conn, base_id, q, total, incomplete):
    conn.execute(
        "INSERT OR IGNORE INTO shards(base_id,q,total,incomplete,truncated,done,executed_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (base_id, q, total, incomplete, int(total > SEARCH_CAP), int(total == 0), now_iso()))
    conn.commit()


def split_code(conn, base, lo, hi, token):
    q = f"{base['q']} size:{lo}..{hi}"
    n, inc = count("code", q, token)
    if n is None:
        return
    if n <= SEARCH_CAP or lo >= hi:
        add_shard(conn, base["id"], q, n, inc)
        return
    mid = (lo + hi) // 2
    split_code(conn, base, lo, mid, token)
    split_code(conn, base, mid + 1, hi, token)


def split_repo(conn, base, lo, hi, token):
    q = f"{base['q']} created:{lo.isoformat()}..{hi.isoformat()}"
    n, inc = count("repo", q, token)
    if n is None:
        return
    if n <= SEARCH_CAP or lo >= hi:
        add_shard(conn, base["id"], q, n, inc)
        return
    mid = lo + (hi - lo) // 2
    split_repo(conn, base, lo, mid, token)
    split_repo(conn, base, mid + dt.timedelta(days=1), hi, token)


def shard_base(conn, base, token):
    row = conn.execute("SELECT sharded FROM base_queries WHERE id=?", (base["id"],)).fetchone()
    if row and row[0]:
        return
    total, inc = count(base["endpoint"], base["q"], token)
    conn.execute(
        "INSERT OR REPLACE INTO base_queries(id,endpoint,q,term,location,signal,total,incomplete,sharded,executed_at) "
        "VALUES (?,?,?,?,?,?,?,?,0,?)",
        (base["id"], base["endpoint"], base["q"], base["term"], base["location"],
         base["signal"], total, inc, now_iso()))
    conn.commit()
    if total is None:
        log.warning("base query failed: %s", base["q"])
    elif total <= SEARCH_CAP:
        add_shard(conn, base["id"], base["q"], total, inc)
    elif base["endpoint"] == "code":
        split_code(conn, base, 0, CODE_SIZE_MAX, token)
    else:
        split_repo(conn, base, REPO_CREATED_MIN, dt.date.today(), token)
    conn.execute("UPDATE base_queries SET sharded=1 WHERE id=?", (base["id"],))
    conn.commit()
    log.info("planned %-45s total=%s", base["id"], total)


def fetch_shards(conn, base, token):
    rows = conn.execute(
        "SELECT id,q,total,next_page FROM shards WHERE base_id=? AND done=0",
        (base["id"],)).fetchall()
    for sid, q, total, page in rows:
        last_page = (min(total, SEARCH_CAP) + 99) // 100
        while page <= last_page:
            data = search(base["endpoint"], q, page, 100, token)
            items = (data or {}).get("items", [])
            log.info("page %d/%d (%d items)  %s", page, last_page, len(items), q)
            for it in items:
                if base["endpoint"] == "code":
                    repo, path = it["repository"]["full_name"], it.get("path", "")
                else:
                    repo, path = it["full_name"], ""
                conn.execute(
                    "INSERT OR IGNORE INTO hits(repo,base_id,term,location,signal,path) VALUES (?,?,?,?,?,?)",
                    (repo, base["id"], base["term"], base["location"], base["signal"], path))
            page += 1
            conn.execute("UPDATE shards SET next_page=? WHERE id=?", (page, sid))
            conn.commit()
            if not items:
                break
        conn.execute("UPDATE shards SET done=1 WHERE id=?", (sid,))
        conn.commit()


def active_plan():
    bases = [b for b in plan()
             if (b["endpoint"] == "repo" or b["term"] in CODE_TERMS)
             and b["signal"] not in DROPPED_SIGNALS]
    # Repository searches first (cheaper bucket), then code searches ordered by
    # signal strength: tool_config, ci, build, doc, source.
    bases.sort(key=lambda b: (b["endpoint"] != "repo", SIGNAL_ORDER.get(b["signal"], 9)))
    return bases


def run_search(conn, token, limit):
    bases = active_plan()
    if limit:
        bases = bases[:limit]
    for i, base in enumerate(bases, 1):
        log.info("[%d/%d] %s", i, len(bases), base["id"])
        shard_base(conn, base, token)
        fetch_shards(conn, base, token)
    n = conn.execute("SELECT COUNT(DISTINCT repo) FROM hits").fetchone()[0]
    log.info("search finished: %d distinct repositories", n)


# --------------------------------------------------------------------------
# Metadata
# --------------------------------------------------------------------------

REPO_FIELDS = """
  nameWithOwner stargazerCount forkCount isFork isArchived createdAt pushedAt
  diskUsage description url
  parent { nameWithOwner }
  primaryLanguage { name }
  licenseInfo { spdxId }
  defaultBranchRef { name target { ... on Commit { committedDate } } }
  pullRequests { totalCount }
  languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
    totalSize edges { size node { name } } }
"""


def graphql_batch(names, token):
    """Fetch metadata for a list of 'owner/name'. Returns {full_name: node or None}.
    Returns None if the request as a whole failed."""
    parts = []
    for i, full in enumerate(names):
        owner, _, name = full.partition("/")
        parts.append(f"r{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{{REPO_FIELDS}}}")
    query = "query {\n" + "\n".join(parts) + "\n rateLimit { cost remaining resetAt } }"
    status, resp = api_get("/graphql", None, "graphql", token, body={"query": query})
    if status is not None and status >= 500:
        return "TIMEOUT"
    if status != 200 or resp is None or "data" not in resp or resp["data"] is None:
        if resp and resp.get("errors"):
            log.warning("GraphQL errors: %s", str(resp["errors"])[:300])
        return None
    rl = resp["data"].get("rateLimit") or {}
    if rl.get("remaining") is not None and rl["remaining"] < 50:
        reset = dt.datetime.fromisoformat(rl["resetAt"].replace("Z", "+00:00"))
        pause = max((reset - dt.datetime.now(dt.timezone.utc)).total_seconds(), 0) + 5
        log.info("GraphQL points nearly used up, sleeping %.0fs", pause)
        time.sleep(pause)
    return {full: resp["data"].get(f"r{i}") for i, full in enumerate(names)}


def store_node(conn, full, n):
    if n is None:  # deleted, renamed away, or inaccessible
        conn.execute("INSERT OR REPLACE INTO repos(full_name,status,fetched_at) VALUES (?,?,?)",
                     (full, 404, now_iso()))
        return
    langs = n.get("languages") or {}
    total = langs.get("totalSize") or 0
    c_cpp = sum(e["size"] for e in langs.get("edges", []) if e["node"]["name"] in ("C", "C++"))
    target = ((n.get("defaultBranchRef") or {}).get("target") or {})
    conn.execute(
        "INSERT OR REPLACE INTO repos(full_name,status,stars,forks,is_fork,parent,archived,"
        "created_at,pushed_at,language,size_kb,default_branch,license,topics,description,"
        "html_url,fetched_at,current_name,pr_count,last_commit_at,c_cpp_share) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (full, 200, n.get("stargazerCount"), n.get("forkCount"), int(bool(n.get("isFork"))),
         (n.get("parent") or {}).get("nameWithOwner"), int(bool(n.get("isArchived"))),
         n.get("createdAt"), n.get("pushedAt"), (n.get("primaryLanguage") or {}).get("name"),
         n.get("diskUsage"), (n.get("defaultBranchRef") or {}).get("name"),
         (n.get("licenseInfo") or {}).get("spdxId"), None, n.get("description"), n.get("url"),
         now_iso(), n.get("nameWithOwner"), (n.get("pullRequests") or {}).get("totalCount"),
         target.get("committedDate"), round(c_cpp / total, 4) if total else None))


def fetch_names(conn, names, token):
    """Fetch a batch; on failure split it in halves (bad names, timeouts)."""
    result = graphql_batch(names, token)
    if result == "TIMEOUT":
        if len(names) == 1:
            # Give up on this repository for now; status 504 rows are retried
            # on the next 'meta' run.
            conn.execute("INSERT OR REPLACE INTO repos(full_name,status,fetched_at) VALUES (?,?,?)",
                         (names[0], 504, now_iso()))
            conn.commit()
            return
        mid = len(names) // 2
        fetch_names(conn, names[:mid], token)
        fetch_names(conn, names[mid:], token)
        return
    if result is not None:
        for full, n in result.items():
            store_node(conn, full, n)
        conn.commit()
        return
    if len(names) == 1:
        # A missing repository comes back as data=null for its alias, not as a
        # failed request. A single-repository request that fails as a whole means
        # the query itself is broken: stop instead of silently marking repos.
        sys.exit(f"GraphQL request failed even for a single repository ({names[0]}); "
                 "see the warning above. Nothing was marked; fix and rerun 'meta'.")
    mid = len(names) // 2
    fetch_names(conn, names[:mid], token)
    fetch_names(conn, names[mid:], token)


def run_meta(conn, token):
    terms = sorted(META_TERMS)
    todo = [r[0] for r in conn.execute(
        "SELECT DISTINCT repo FROM hits WHERE term IN (%s) "
        "AND repo NOT IN (SELECT full_name FROM repos WHERE status != 504)"
        % ",".join("?" * len(terms)), terms)]
    log.info("metadata (GraphQL) for %d repositories", len(todo))
    for i in range(0, len(todo), GRAPHQL_BATCH):
        fetch_names(conn, todo[i:i + GRAPHQL_BATCH], token)
        log.info("metadata %d/%d", min(i + GRAPHQL_BATCH, len(todo)), len(todo))


# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------

def run_export(conn, out):
    os.makedirs(out, exist_ok=True)

    with open(os.path.join(out, "hits.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["repo", "base_id", "term", "location", "signal", "path"])
        w.writerows(conn.execute("SELECT repo,base_id,term,location,signal,path FROM hits ORDER BY repo"))

    with open(os.path.join(out, "queries.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["level", "base_id", "query", "total_count", "incomplete", "truncated", "executed_at"])
        for r in conn.execute("SELECT id,q,total,incomplete,executed_at FROM base_queries ORDER BY id"):
            w.writerow(["base", r[0], r[1], r[2], r[3], "", r[4]])
        for r in conn.execute("SELECT base_id,q,total,incomplete,truncated,executed_at FROM shards ORDER BY base_id,id"):
            w.writerow(["shard", r[0], r[1], r[2], r[3], r[4], r[5]])

    agg = {}
    for repo, term, signal, location in conn.execute("SELECT repo,term,signal,location FROM hits"):
        a = agg.setdefault(repo, {"terms": set(), "signals": set(), "locations": set(), "n": 0})
        a["terms"].add(term)
        a["signals"].add(signal)
        a["locations"].add(location)
        a["n"] += 1
    meta_cols = ["status", "current_name", "stars", "forks", "is_fork", "parent", "archived",
                 "created_at", "pushed_at", "last_commit_at", "pr_count", "language",
                 "c_cpp_share", "size_kb", "default_branch", "license", "description",
                 "html_url"]
    meta = {r[0]: r[1:] for r in conn.execute(
        "SELECT full_name," + ",".join(meta_cols) + " FROM repos")}

    with open(os.path.join(out, "repos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["repo", "signal_strength", "signals", "terms", "locations", "n_hits"] + meta_cols)
        for repo in sorted(agg):
            a = agg[repo]
            strength = "strong" if a["signals"] & STRONG_SIGNALS else "weak"
            w.writerow([repo, strength, ";".join(sorted(a["signals"])), ";".join(sorted(a["terms"])),
                        ";".join(sorted(a["locations"])), a["n"]]
                       + list(meta.get(repo, [None] * len(meta_cols))))
    log.info("exported %d repositories to %s", len(agg), out)


# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=["plan", "search", "meta", "export", "all"])
    ap.add_argument("--db", default="safety_repos.sqlite")
    ap.add_argument("--out", default=".")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler("collect_repos.log", encoding="utf-8")])

    if args.phase == "plan":
        bases = active_plan()
        for b in bases:
            print(f"{b['endpoint']:5} {b['signal']:12} {b['q']}")
        print(f"\n{len(bases)} base queries "
              f"({sum(b['endpoint'] == 'code' for b in bases)} code, "
              f"{sum(b['endpoint'] == 'repo' for b in bases)} repository)")
        return

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token and args.phase in ("search", "meta", "all"):
        log.warning("GITHUB_TOKEN not set: code search will fail, other limits are tiny.")
    conn = open_db(args.db)
    if args.phase in ("search", "all"):
        run_search(conn, token, args.limit)
    if args.phase in ("meta", "all"):
        run_meta(conn, token)
    if args.phase in ("export", "all"):
        run_export(conn, args.out)


if __name__ == "__main__":
    main()
