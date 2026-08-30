#!/usr/bin/env python3
"""
Bronze layer ingestion script for Nasjonale prøver (national test) raw scores.

These CSV files are ANONYMOUS individual-student scores (gender + item scores).
They contain NO school identifier, so they CANNOT be linked to schools or areas.
They are kept for research / national-level analysis only.

Data page: https://www.udir.no/om-udir/data/data-fra-nasjonale-prover/

URL pattern:
  https://www.udir.no/contentassets/1124267533de49849bc04b658bc44207/np-{fag}-{trinn}_{aar}.csv
"""

import os
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://www.udir.no/contentassets/1124267533de49849bc04b658bc44207"

# fag -> trinn -> years available
# engelsk not held on 9. trinn
FILES = {
    "regning": {"5": [2022, 2023, 2024, 2025], "8": [2022, 2023, 2024, 2025], "9": [2022, 2023, 2024, 2025]},
    "lesing": {"5": [2022, 2023, 2024, 2025], "8": [2022, 2023, 2024, 2025], "9": [2022, 2023, 2024, 2025]},
    "engelsk": {"5": [2022, 2023, 2024, 2025], "8": [2022, 2023, 2024, 2025]},
}

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_NP = REPO_ROOT / "bronze" / "nasjonale_prover"


def fetch(url: str, timeout: int = 120):
    req = Request(url, headers={"User-Agent": "OsloSchools-bronze/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def main():
    os.makedirs(BRONZE_NP, exist_ok=True)
    for fag, trinn_map in FILES.items():
        for trinn, years in trinn_map.items():
            for aar in years:
                # Note: 2022-2024 use "5-trinn", 2025 uses "5.-trinn" (with dot)
                if aar == 2025:
                    fname = f"np-{fag}-{trinn}.-trinn_{aar}.csv"
                else:
                    fname = f"np-{fag}-{trinn}-trinn-{aar}.csv"
                url = f"{BASE}/{fname}"
                out_file = BRONZE_NP / fname
                # INCREMENTAL: skip files already downloaded (static historical data)
                if out_file.exists() and out_file.stat().st_size > 0:
                    print(f"SKIP (already present): {fname}")
                    continue
                print(f"Fetching {fname}")
                try:
                    data = fetch(url)
                    with open(out_file, "wb") as f:
                        f.write(data)
                    print(f"  saved {len(data)} bytes")
                except Exception as e:
                    print(f"  ERROR/SKIP: {e}")
                time.sleep(0.3)

    print("Nasjonale prøver bronze ingestion complete.")


if __name__ == "__main__":
    main()
