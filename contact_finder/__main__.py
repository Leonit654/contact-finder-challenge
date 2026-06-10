"""CLI: python3 -m contact_finder [--companies CSV] [--mocks JSON] [--out DIR]"""
from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run, summarize, write_csv, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Contact Finder (mocked providers)")
    parser.add_argument("--companies", default="data/companies.csv")
    parser.add_argument("--mocks", default="mocks/enrichment_responses.json")
    parser.add_argument("--suppression", default=None,
                        help="optional opt-out list, one company name per line")
    parser.add_argument("--out", default="out")
    args = parser.parse_args()

    results = run(args.companies, args.mocks, args.suppression)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(results, out_dir / "contacts.csv")
    write_jsonl(results, out_dir / "contacts.jsonl")

    print(summarize(results))
    print(f"\nwrote {out_dir / 'contacts.csv'} and {out_dir / 'contacts.jsonl'}")


if __name__ == "__main__":
    main()
