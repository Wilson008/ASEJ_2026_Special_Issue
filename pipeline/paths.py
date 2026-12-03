"""Central file locations. Every script resolves its paths through this module,
so scripts can be run from any working directory."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"            # SQLite database and exported CSVs
DB = RAW / "safety_repos.sqlite"
LOGS = ROOT / "logs"
COLLECT_LOG = LOGS / "collect_repos.log"
