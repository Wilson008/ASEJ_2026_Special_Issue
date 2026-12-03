# Same Bar, Same Gates? Replication scripts

Run every script from any directory; paths are resolved in `pipeline/paths.py`.
Set the token first: `$env:GITHUB_TOKEN = "ghp_..."` (PowerShell).

| Folder | Content |
|---|---|
| `pipeline/` | Formal study steps, in order: `collect_repos.py` (search, metadata, export), `progress.py`; screening, PR collection, and analysis scripts are added here |
| `validation/recall/` | Recall check against the quasi-gold standard (`gold_candidates.csv`, `recall_check.py`) and the scripts that diagnosed the misses |
| `validation/source_channel/` | Random sample of the dropped source-code channel and its manual labels (`source_sample.csv`) |
| `diagnostics/` | One-off checks whose results are reported in the paper: truncated shards, substring matches, Table 2 recount |
| `docs/` | Study design and risk notes |
| `data/raw/` | SQLite database and exported CSVs (not in git) |
| `data/snapshots/` | Frozen copies of `data/raw/` with the collection date (not in git) |
| `logs/` | Run logs and redirected console output (not in git) |

Examples:

    python pipeline/collect_repos.py meta
    python pipeline/progress.py
    python validation/recall/recall_check.py
