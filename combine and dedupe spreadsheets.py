"""Combine all .xlsx files in a directory and drop duplicate rows."""
import argparse
from pathlib import Path

import pandas as pd


def combine_and_dedupe(directory: Path, output: Path) -> None:
    frames = [
        pd.read_excel(path)
        for path in sorted(directory.glob("*.xlsx"))
        if path.name != output.name
    ]
    if not frames:
        raise SystemExit(f"No .xlsx files found in {directory}")

    combined = pd.concat(frames, ignore_index=True).drop_duplicates()
    combined.to_excel(output, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing .xlsx files")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("deduped_rows.xlsx"),
        help="Path for the combined output (default: deduped_rows.xlsx)",
    )
    args = parser.parse_args()
    combine_and_dedupe(args.directory, args.output)


if __name__ == "__main__":
    main()
