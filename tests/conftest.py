import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "job-search" / "triage"), str(ROOT / "job-search" / "tools"), str(ROOT / "scripts")]
